import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from screenleaf_app.intelligence import answer, call, prepare
from screenleaf_app.privacy import eligible, inspect, safeurl
from screenleaf_app.search import (
    compare,
    embed,
    models_ready,
    parse,
    recover,
    search,
    workflows,
)
from screenleaf_app.service import Service
from screenleaf_app.store import DEFAULT, Store, vault_key


@pytest.fixture
def db(tmp_path):
    archive = Store(tmp_path / "history.db", "example archive", True)
    yield archive
    archive.close()


def test_storage(db, tmp_path):
    frame = Image.new("RGB", (520, 400), "red")
    id, added = db.add(dict(text="invented-marker", monitor="1"), frame)
    assert added and db.add(dict(text="invented-marker", monitor="1"), frame) == (
        id,
        False,
    )
    frame.putpixel((1, 1), (28, 22, 172))
    i, _ = db.add(dict(text="new content"), frame)
    assert db.rows("select sum(refs) total from tiles")[0]["total"] == 12
    assert db.rows("select count(*) n from tiles")[0]["n"] < 12
    assert b"invented-marker" not in db.path.read_bytes()
    db.remove([id])
    assert not search(db, "invented-marker")
    assert db.image(i).tobytes() == frame.tobytes()
    db.configure({"exclude": "secret rule"})
    db.export(tmp_path / "test.screenleaf")
    with pytest.raises(ValueError):
        Store(tmp_path / "test.screenleaf", "wrong archive")
    new = Store(tmp_path / "test.screenleaf", "example archive")
    assert not new.settings["exclude"] and new.image(i).tobytes() == frame.tobytes()
    new.close()
    db.remove([i])
    assert not db.rows("select * from tiles")


def test_delete_selection(db):
    service = Service(lambda *_: None)
    service.db = db
    service.broker.permit()
    frame = Image.new("RGB", (512, 512), "red")
    first, _ = db.add({"text": "removedalpha"}, frame)
    second, _ = db.add({"text": "removedbeta"}, frame)
    survivor, _ = db.add({"text": "survivor"}, frame)
    db.store_semantic(first, "example", b"vector")
    db.store_semantic(survivor, "example", b"keep")

    request = {"ids": [first, second, first, 999]}
    assert service.perform("delete", request) == 2
    assert service.perform("delete", request) == 0
    assert service.broker.grant is None
    assert service.status()["total"] == 1
    for table in ("moments", "words", "tris", "semantic"):
        assert db.rows(f"select rowid as n from {table}") == [{"n": survivor}]
    assert db.rows("select refs from tiles") == [{"refs": 4}]
    assert db.image(survivor).tobytes() == frame.tobytes()
    assert not search(db, "removedalpha", semantic=False)
    assert db.remove([survivor]) == 1
    assert not db.rows("select * from tiles")


@pytest.mark.parametrize("minutes", [60, 1440])
def test_delete_recent_overlaps_across_displays(db, minutes, monkeypatch):
    service = Service(lambda *_: None)
    service.db = db
    now = 1_800_000_000
    monkeypatch.setattr(time, "time", lambda: now)
    boundary = now - minutes * 60
    older, _ = db.add({"ts": boundary - 1, "app": "Keep"})
    db.add({"ts": boundary - 10, "monitor": "2", "app": "Extended"})
    _, added = db.add({"ts": boundary, "monitor": "2", "app": "Extended"})
    assert not added
    db.add({"ts": boundary, "app": "At boundary"})
    db.add({"ts": now, "app": "Latest"})
    future, _ = db.add({"ts": now + 1, "app": "Later"})
    assert service.perform("delete", {"minutes": minutes}) == 3
    assert db.rows("select id from moments order by id") == [
        {"id": older},
        {"id": future},
    ]
    assert service.perform("delete", {"minutes": minutes}) == 0


def test_ocr(db, tmp_path):
    import qrcode

    im = Image.new("RGB", (1050, 500), "white")
    ImageDraw.Draw(im).text(
        (50, 45),
        "WhatsApp backup code",
        font=ImageFont.truetype("DejaVuSans.ttf", 38),
        fill="black",
    )
    im.paste(qrcode.make("not-a-real-credential").convert("RGB"), (100, 150))
    clean, r, b, p = inspect(im, DEFAULT | dict(qrTrust="WhatsApp"))
    assert (
        "WhatsApp" in r["text"]
        and "qr" in r["tags"]
        and b
        and p
        and im.tobytes() != clean.tobytes()
    )
    key = vault_key("different password", db.salt)
    i, _ = db.add(r, clean, b, p, key)
    assert db.image(i, key).tobytes() == im.tobytes()
    assert db.image(i).tobytes() == clean.tobytes()
    with pytest.raises(Exception):
        db.image(i, b"x" * 32)
    db.export(tmp_path / "vault.screenleaf")
    backup = Store(tmp_path / "vault.screenleaf", "example archive")
    assert not backup.one(i, ",qr")["qr"]
    backup.close()
    assert "Local results" in prepare_cloud(db, i)


def prepare_cloud(db, i):
    db.configure({"level": 4})
    return answer(db, prepare(db, "read the screen", [i], True))


def test_screening():
    im = Image.new("RGB", (900, 300), "white")
    ImageDraw.Draw(im).text(
        (30, 30),
        "Password: unsafe",
        font=ImageFont.truetype("DejaVuSans.ttf", 44),
        fill="black",
    )
    with pytest.raises(ValueError):
        inspect(im, DEFAULT)
    assert not inspect(im, DEFAULT | dict(zones="0,0,100,100"))[1]["text"]
    w = dict(app="Firefox", active=True, title="Document — Firefox")
    c = dict(ts=time.time(), windows=[w])
    b = dict(title="Document", url="https://example.org/a?q=token#more", ts=time.time())
    with pytest.raises(ValueError):
        eligible(c, DEFAULT)
    assert eligible(c, DEFAULT, [b])["url"] == "https://example.org/a"
    with pytest.raises(ValueError):
        eligible(c, DEFAULT | dict(exclude="example.org"), [b])
    c["windows"].append(dict(w, app="KeePassXC", active=False))
    with pytest.raises(ValueError):
        eligible(c, DEFAULT, [b])
    assert not safeurl("file:///etc/passwd")
    assert not safeurl("https://username:pass@example.com")


def test_browser_visibility_and_viewer_order():
    viewer = dict(app="org.screenleaf.Desktop", title="Screenleaf", active=True)
    browser = dict(app="google-chrome", title="Example - Google Chrome", active=False)
    editor = dict(app="Kate", title="Example document", active=True)
    context = dict(ts=time.time(), windows=[viewer, browser])
    with pytest.raises(ValueError, match="Unverified browser"):
        eligible(context, DEFAULT)
    browser["hidden"] = True
    with pytest.raises(ValueError, match="Screenleaf visible"):
        eligible(context, DEFAULT)
    context["windows"] = [editor, browser]
    assert eligible(context, DEFAULT)["app"] == "Kate"
    with pytest.raises(ValueError, match="Unverified browser"):
        eligible(dict(context, window_stream=True), DEFAULT)


def test_full_display_default_and_viewer_identity(db):
    from screenleaf_app.capture import Capture
    from screenleaf_app.intelligence import allowed

    cap = Capture(db, lambda *_: None)
    assert cap.whole_display and cap.continuous
    with pytest.raises(ValueError, match="entire displays"):
        cap.open(dict(streams=[(1, dict(source_type=2))]))
    terminal = dict(app="org.kde.kwi", title="~/screenleaf — Kwi", active=True)
    cap.context = dict(ts=time.time(), windows=[terminal])
    assert eligible(cap.context, DEFAULT)["app"] == "org.kde.kwi"
    assert cap.meta()["tags"] == ""
    for app, title in [
        ("org.screenleaf.Desktop", "Screenleaf"),
        ("google-chrome", "New Tab"),
        ("KeepassXC", "Unlock"),
        ("Kate", "Password"),
    ]:
        cap.context["windows"] = [terminal, dict(app=app, title=title, active=False)]
        meta = cap.meta()
        assert meta["app"] == "org.kde.kwi" and not allowed(meta, DEFAULT)
        with pytest.raises(ValueError):
            eligible(cap.context, DEFAULT)
    for ctx in [{}, dict(ts=time.time(), windows=[]), dict(cap.context, unsafe=True)]:
        assert not allowed(cap.meta(ctx), DEFAULT)
    assert not Capture(db, print, once=True).whole_display
    db.configure(dict(level=0))
    assert not Capture(db, print).whole_display


def test_display_rules_take_priority(db):
    from screenleaf_app.capture import Capture

    editor = dict(app="Kate", title="Budget", active=True, full=True)
    ctx = dict(ts=time.time(), windows=[editor])
    for rule in [dict(exclude="budget"), dict(allow="Browser"), dict(fullPause=True)]:
        db.configure(DEFAULT | rule)
        cap = Capture(db, print)
        assert cap.whole_display and not cap.continuous
        with pytest.raises(ValueError):
            cap.meta(ctx)
        with pytest.raises(ValueError):
            cap.meta({})
    db.configure(DEFAULT | dict(eventsOnly="Kate", localOnly="budget"))
    assert Capture(db, print).meta(ctx)["tags"] == "local-only activity-only"
    db.configure(DEFAULT | dict(exclude="example.org"))
    cap = Capture(db, print)
    ctx["windows"] = [dict(editor, app="google-chrome")]
    with pytest.raises(ValueError, match="Unverified browser"):
        cap.meta(ctx)
    cap.browsers["one"] = [
        dict(title="Budget", url="https://example.org/", ts=time.time())
    ]
    with pytest.raises(ValueError, match="Source rules"):
        cap.meta(ctx)


def test_capture_all_ocr_stays_local(db, monkeypatch):
    from screenleaf_app.intelligence import allowed

    lines = [
        [[5, 10, 100, 15, "Password: example", 99]],
        [[5, 30, 50, 15, "Notes", 99]],
    ]
    monkeypatch.setattr("screenleaf_app.privacy.blocks", lambda *_: lines)
    im = Image.new("RGB", (300, 200), "white")
    result, meta, boxes, _ = inspect(
        im, DEFAULT | dict(zones="0,0,100,4"), whole_display=True
    )
    assert result.size == im.size and result.getpixel((1, 1)) != (255, 255, 255)
    assert meta["text"] == "Notes" and boxes == lines[1]
    assert not allowed(meta, DEFAULT)
    with pytest.raises(ValueError, match="Sensitive text"):
        inspect(im, DEFAULT)


def test_unexpected_session_bus_loss_stops_capture(db):
    from screenleaf_app import capture

    cap = capture.Capture(db, lambda *_: None)
    cap.disconnected(None)
    assert not cap.alive and cap.state == "Session bus disconnected"

    cap = capture.Capture(db, lambda *_: None)
    cap.stop()
    prior = cap.state
    cap.disconnected(None)
    assert cap.state == prior


def test_display_keeps_pending_frames_and_extends_idle_time(db, monkeypatch):
    from unittest.mock import Mock

    from screenleaf_app import capture

    monkeypatch.setattr(capture, "locked", lambda: False)
    monkeypatch.setattr(capture, "pixels", lambda _: Image.new("RGB", (80, 60)))
    monkeypatch.setattr("screenleaf_app.privacy.blocks", lambda *_: [])
    cap = capture.Capture(db, lambda *_: None)
    pipe = Mock()
    pipe.get_bus.return_value.pop_filtered.return_value = None
    cap.pipes = [pipe]
    cap.context = dict(
        ts=time.time(),
        windows=[dict(app="org.kde.kwi", title="screenleaf", active=True, hidden=False)],
    )
    cap.tick()
    cap.receive(Mock(), "1")
    cap.context["windows"][0]["title"] = "Different title"
    cap.tick()
    assert cap.queue.queue[0][-1] == cap.generation

    # Run the worker synchronously for two identical frames separated by
    # simulated idle time, then end the loop without a real portal.
    frame = cap.queue.get_nowait()
    later = dict(frame[1], ts=frame[1]["ts"] + 5)
    frames = iter([frame, ("1", later, frame[2], frame[3])])

    def get_frame(timeout):
        cap.lastactivity = time.time() - cap.cfg["idle"] - 1
        item = next(frames, None)
        if not item:
            cap.alive = False
            raise capture.queue.Empty
        return item

    monkeypatch.setattr(cap.queue, "get", get_frame)
    cap.work()
    assert db.rows("select end from moments") == [{"end": later["ts"]}]


def test_browser_capture_recovers(db, monkeypatch):
    from screenleaf_app import capture

    monkeypatch.setattr(capture, "locked", lambda: False)
    s = Service(lambda *_: None)
    s.db = db
    db.configure(dict(captureAll=False))
    s.cap = cap = capture.Capture(db, lambda *_: None)
    cap.context = dict(
        ts=time.time(),
        windows=[
            dict(app="google-chrome", title="Example - Google Chrome", active=True)
        ],
    )
    cap.tick()
    assert cap.state == "Requesting permission"
    cap.cfg = dict(cap.cfg, screens=False, events=True)
    cap.tick()
    assert cap.state == "Unverified browser" and not cap.valid_since
    assert not s.status()["browserConnected"]
    tab = dict(title="Example", url="https://example.org/page?query#fragment")
    for batch in ([dict(tab, private=True)], [tab, tab], []):
        s.command("browser", dict(client="one", windows=batch))
        cap.tick()
        assert s.status()["browserConnected"]
        assert cap.state == "Unverified browser" and cap.queue.empty()
    s.command("browser", dict(client="one", windows=[tab]))
    cap.tick()
    assert cap.state == "Waiting for activity" and cap.valid_since
    cap.valid_since -= 1
    cap.tick()
    assert cap.queue.get_nowait()[1]["url"] == "https://example.org/page"
    cap.browsers["one"][0]["ts"] -= 3
    cap.tick()
    assert cap.state == "Unverified browser" and not cap.valid_since
    s.stop()
    assert not s.status()["browserConnected"]


def test_browser_setup(db, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    s = Service(lambda *_: None)
    s.db = db
    extension = Path(s.perform("browserHost", dict(browser="chrome")))
    assert (extension / "manifest.json").is_file()
    host = (
        tmp_path / "config/google-chrome/NativeMessagingHosts/org.screenleaf.browser.json"
    )
    doc = json.loads(host.read_text())
    assert Path(doc["path"]).is_file()
    assert len(doc["allowed_origins"]) == 1
    origin = doc["allowed_origins"][0]
    assert origin.startswith("chrome-extension://") and origin.endswith("/")
    assert len(origin.split("/")[-2]) == 32
    with pytest.raises(ValueError):
        s.perform("browserHost", dict(browser="../other"))


def test_search(db):
    db.add(
        dict(
            text="this point has to\nbe reached",
            app="Kate",
            project="Books",
            ts=time.time() - 20 * 86400,
        )
    )
    db.add(dict(text="other page", app="Firefox"))
    assert (
        search(db, 'app:Kate "this point has to be reached"')[0]["why"]
        == "Exact phrase"
    )
    assert search(db, "point reachad")[0]["project"] == "Books"
    assert len(search(db, "last:2w")) == 1
    assert not search(db, "app:Kate last:2w")
    assert parse("Tuesday")[1] < parse("Tuesday")[2]
    db.configure({"days": 3})
    db.prune()
    assert not search(db, "project:Books")


def test_transform(db):
    rows = [
        dict(app=a, text=t, ts=i, end=i, title=t, id=i, action="")
        for i, (a, t) in enumerate(
            zip("abcabc", ["one\ntwo", "two\nthree", "3", "4", "5", "6"])
        )
    ]
    assert workflows(rows)[0]["count"] == 2
    assert recover(rows[:2]) == "one\ntwo\nthree"
    assert "+three" in compare(*rows[:2])


def test_inference(db, monkeypatch):
    id, _ = db.add(dict(text="test task"), Image.new("RGB", (360, 260), "orange"))
    assert "test task" in answer(db, prepare(db, "today"))
    if models_ready():
        embed(db, id)
        assert search(db, picture=db.image(id))[0]["id"] == id
    db.configure(dict(level=2))
    with pytest.raises(ValueError):
        call(db, "hi", confirmed=False)
    with pytest.raises(ValueError):
        call(db, "hi", ["image"], confirmed=True)
    monkeypatch.setattr(
        "screenleaf_app.intelligence.call", lambda *a, **kw: "Hallucination [#7777]"
    )
    assert "withheld" in answer(db, prepare(db, "today"))
    db.configure({"localOnly": "task"})
    assert prepare(db, "today")["level"] == -1


def test_connection_uses_only_the_selected_key_and_endpoint(db, monkeypatch):
    from screenleaf_app import intelligence, service

    s = Service(lambda *_: None)
    s.db = db
    db.configure(dict(daily=3))
    saved = db.settings.copy()
    calls = []
    monkeypatch.setenv("OPENAI_API_KEY", "environment-example")
    monkeypatch.setattr(
        intelligence,
        "provider_request",
        lambda request, timeout: calls.append(request) or {"connected": True},
    )
    assert "Connected" in s.perform("testConnection", {"key": " entered-example "})
    assert calls == [
        dict(check=True, endpoint=DEFAULT["endpoint"], key="entered-example")
    ]
    s.perform("testConnection", {"key": ""})
    assert calls[-1]["key"] == "environment-example"
    assert db.settings == saved and not s.broker.grant
    with pytest.raises(ValueError, match="HTTPS"):
        s.perform("testConnection", {"endpoint": "http://example.org/v1"})
    monkeypatch.setattr(service, "policy", lambda: {"disableCloud": True})
    with pytest.raises(ValueError, match="administrator"):
        s.perform("testConnection", {})
    monkeypatch.setattr(service, "policy", lambda: {})
    assert len(calls) == 2
    endpoint = "https://example.org/v1"
    monkeypatch.setattr(intelligence, "key", lambda cfg: "saved-for-" + cfg["endpoint"])
    s.perform("testConnection", {"endpoint": endpoint + "/"})
    assert calls[-1] == dict(check=True, endpoint=endpoint, key="saved-for-" + endpoint)
    with pytest.raises(ValueError, match="Daily request limit"):
        s.perform("testConnection", {})
    assert len(calls) == 3
    assert db.rows("select distinct kind from audit") == [{"kind": "sent:connection"}]


def test_model_list_probe(monkeypatch):
    import io
    import urllib.error
    from unittest.mock import Mock
    from screenleaf_app import provider

    client = Mock()
    monkeypatch.setattr(provider.urllib.request, "build_opener", lambda *args: client)
    probe = dict(check=True, endpoint=DEFAULT["endpoint"], key="example-only")
    client.open.return_value = io.BytesIO(b'{"data":[{"id":"example"}]}')
    assert provider.run(probe) == {"connected": True}
    request = client.open.call_args.args[0]
    assert request.full_url == "https://api.openai.com/v1/models"
    assert request.get_method() == "GET" and request.data is None
    assert request.get_header("Authorization") == "Bearer example-only"
    client.open.return_value = io.BytesIO(b'{"error":"example-only"}')
    assert "Expected a model list" in provider.run(probe)["error"]
    client.open.side_effect = urllib.error.HTTPError(
        request.full_url, 401, "example-only", {}, None
    )
    message = provider.run(probe)["error"]
    assert "401" in message and "example-only" not in message
    client.open.side_effect = TimeoutError()
    assert "timed out" in provider.run(probe)["error"]


def test_revocation(db):
    s = Service(lambda *a: None)
    s.db = db
    i, _ = db.add(dict(app="Kate", project="One", text="old", ts=time.time() - 4000))
    j, _ = db.add(dict(app="Kate", project="Two", text="wrong"))
    k, _ = db.add(dict(app="Kate", project="One", text="right"))
    b = s.broker
    req = dict(session="first", op="search")
    with pytest.raises(ValueError):
        b.handle(req)
    b.permit("One", 1, 1)
    assert [x["id"] for x in b.handle(req)] == [k]
    for arg in [
        dict(op="moment", id=i),
        dict(op="moment", id=j),
        dict(op="image", id=k),
        dict(session="other"),
    ]:
        with pytest.raises(ValueError):
            b.handle(req | arg)
    s.panic()
    assert not b.grant and [x["id"] for x in search(db)] == [i]


def test_grant_limits_are_independent(db, monkeypatch):
    from unittest.mock import Mock

    now = time.time()
    clock = Mock()
    clock.time.return_value = now
    monkeypatch.setattr("screenleaf_app.broker.time", clock)
    s = Service(lambda *_: None)
    s.db = db
    b = s.broker
    old, _ = db.add(dict(project="One", ts=now - 400 * 86400))
    recent, _ = db.add(dict(project="One", ts=now - 120))
    other, _ = db.add(dict(project="Two", ts=now - 60))
    later, _ = db.add(dict(project="One", ts=now + 0.1))
    req = dict(session="first", op="search")

    b.permit("One", hours=0, minutes=1)
    assert [r["id"] for r in b.handle(req)] == [recent, old]
    assert b.handle(req | dict(op="moment", id=old))["id"] == old
    assert [r["id"] for r in b.handle(req | dict(query="last:1h"))] == [recent]
    clock.time.return_value = now + 60
    with pytest.raises(ValueError):
        b.handle(req)

    clock.time.return_value = now
    b.permit("One", hours=1, minutes=0)
    clock.time.return_value = now + 400 * 86400
    assert [r["id"] for r in b.handle(req)] == [recent]
    with pytest.raises(ValueError, match="Outside grant"):
        b.handle(req | dict(op="moment", id=old))

    clock.time.return_value = now
    s.perform(
        "grant", dict(project="One", hours=0, minutes=0, password="example archive")
    )
    assert s.status()["grant"] == 0 and s.status()["grantAllHistory"]
    assert [r["id"] for r in b.handle(req)] == [recent, old]
    for arg in [
        dict(op="moment", id=other),
        dict(op="moment", id=later),
        dict(op="image", id=recent),
        dict(session="second"),
    ]:
        with pytest.raises(ValueError):
            b.handle(req | arg)
    s.perform("revoke", {})
    assert s.status()["grant"] is None
    with pytest.raises(ValueError):
        b.handle(req)


def test_invalid_grant_limits_do_not_open_access():
    b = Service(lambda *_: None).broker
    for value in ("", None, False, -1, float("nan"), float("inf")):
        for key in ("hours", "minutes"):
            with pytest.raises(ValueError):
                b.permit(**{key: value})
    assert b.grant is None


def test_mcp_stdio(tmp_path, monkeypatch, db):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    s = Service(lambda *a: None)
    s.db = db
    db.add(dict(app="Kate", text="testing abc"), Image.new("RGB", (65, 70), "orange"))
    old, _ = db.add(dict(app="Kate", text="archived", ts=time.time() - 400 * 86400))
    b = s.broker
    b.start()

    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "screenleaf_app.mcp"],
            env={"XDG_RUNTIME_DIR": str(tmp_path)},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as c:
                await c.initialize()
                tools = (await c.list_tools()).tools
                assert len(tools) == 11 and all(
                    t.annotations.readOnlyHint for t in tools
                )
                assert (await c.call_tool("search_history", {"query": "abc"})).isError
                b.permit(images=True)
                result = await c.call_tool("search_history", {"query": "abc"})
                assert not result.isError and "testing abc" in result.content[0].text
                result = await c.call_tool("get_screenshot", {"id": 1})
                assert not result.isError and result.content[0].type == "image"
                assert (await c.call_tool("get_moment", {"id": old})).isError
                b.permit(hours=0, minutes=0)
                result = await c.call_tool("get_moment", {"id": old})
                assert not result.isError and "archived" in result.content[0].text
                s.perform("revoke", {})
                assert (await c.call_tool("get_moment", {"id": 1})).isError

    try:
        asyncio.run(run())
    finally:
        b.server.shutdown()
        b.server.server_close()


def test_profiles_and_local_only(db, monkeypatch):
    from screenleaf_app import service

    db.configure(dict(level=0, events=True, atspi=True, restore=True))
    assert not any(db.settings[k] for k in ["atspi", "restore", "events"])
    context = dict(
        ts=time.time(),
        windows=[
            dict(app="Kate", active=True, title="Public"),
            dict(app="Konsole", active=False, title="Sensitive project"),
        ],
    )
    m = eligible(context, DEFAULT | dict(localOnly="Konsole"))
    assert "local-only" in m["tags"]
    i, _ = db.add(m)
    db.configure(dict(level=4))
    assert prepare(db, "query", [i])["level"] == -1
    monkeypatch.setattr(
        service, "policy", lambda: dict(disableCloud=True, disableImages=True)
    )
    cfg = service.enforce(db.settings.copy())
    assert not cfg["screens"] and cfg["level"] == 1


def test_cloud_budget_and_deletion(db, monkeypatch):
    from screenleaf_app import intelligence

    db.configure(dict(level=4, daily=0, cloudEmbed=True))
    monkeypatch.setattr(intelligence, "key", lambda _: "dummy")
    with pytest.raises(ValueError, match="Daily request"):
        intelligence.call(db, "never send", confirmed=True)
    i, _ = db.add({"text": "synthetic public data"})
    db.store_semantic(i, "test", b"dummy")
    db.remove([i])
    assert not db.rows("select id from semantic")


def test_single_window_privacy(db):
    from screenleaf_app.capture import Capture

    db.configure(dict(level=0))
    cap = Capture(db, lambda *_: None)
    with pytest.raises(ValueError, match="single window"):
        cap.open(dict(streams=[(1, dict(source_type=1))]))
