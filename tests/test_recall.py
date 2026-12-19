import asyncio
import sys
import time

import pytest
from PIL import Image, ImageDraw, ImageFont

from recall.intelligence import answer, call, prepare
from recall.privacy import eligible, inspect, safeurl
from recall.search import (
    compare,
    embed,
    models_ready,
    parse,
    recover,
    search,
    workflows,
)
from recall.service import Service
from recall.store import DEFAULT, Store, vault_key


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
    db.export(tmp_path / "test.r3")
    with pytest.raises(ValueError):
        Store(tmp_path / "test.r3", "wrong archive")
    new = Store(tmp_path / "test.r3", "example archive")
    assert not new.settings["exclude"] and new.image(i).tobytes() == frame.tobytes()
    new.close()
    db.remove([i])
    assert not db.rows("select * from tiles")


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
    db.export(tmp_path / "vault.r3")
    backup = Store(tmp_path / "vault.r3", "example archive")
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
        "recall.intelligence.call", lambda *a, **kw: "Hallucination [#7777]"
    )
    assert "withheld" in answer(db, prepare(db, "today"))
    db.configure({"localOnly": "task"})
    assert prepare(db, "today")["level"] == -1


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


def test_mcp_stdio(tmp_path, monkeypatch, db):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    s = Service(lambda *a: None)
    s.db = db
    db.add(dict(app="Kate", text="testing abc"), Image.new("RGB", (65, 70), "orange"))
    b = s.broker
    b.start()

    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "recall.mcp"],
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
                b.grant = None
                assert (await c.call_tool("get_moment", {"id": 1})).isError

    try:
        asyncio.run(run())
    finally:
        b.server.shutdown()
        b.server.server_close()


def test_profiles_and_local_only(db, monkeypatch):
    from recall import service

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
    from recall import intelligence

    db.configure(dict(level=4, daily=0, cloudEmbed=True))
    monkeypatch.setattr(intelligence, "key", lambda _: "dummy")
    with pytest.raises(ValueError, match="Daily request"):
        intelligence.call(db, "never send", confirmed=True)
    i, _ = db.add({"text": "synthetic public data"})
    db.store_semantic(i, "test", b"dummy")
    db.remove([i])
    assert not db.rows("select id from semantic")


def test_single_window_privacy(db):
    from recall.capture import Capture

    db.configure(dict(level=0))
    cap = Capture(db, lambda *_: None)
    with pytest.raises(ValueError, match="single window"):
        cap.open(dict(streams=[(1, dict(source_type=1))]))
