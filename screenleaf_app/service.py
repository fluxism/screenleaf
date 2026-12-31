"""Desktop application operations shared by the native shell and integration tests."""

import base64
import io
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops

from . import startup
from .broker import Broker
from .capture import Capture, locked
from .diagnostics import failure, log
from .intelligence import (
    answer,
    b64,
    caption,
    deep,
    index_semantic,
    prepare,
    savekey,
    test_connection,
)
from .privacy import safeurl
from .search import (
    brief,
    compare,
    embed,
    midnight,
    models_ready,
    parse,
    recover,
    search,
    workflows,
)
from .store import DEFAULT, ROOT, Store, binary, capture_all, thumbnail, vault_key


def uri(data, fmt="webp"):
    return f"data:image/{fmt};base64," + b64(data)


def image_data(s):
    im = Image.open(io.BytesIO(base64.b64decode(s.split(",")[-1])))
    if im.width * im.height > 40_000_000:
        raise ValueError("Image too large")
    return im.convert("RGB")


def require_pass(db, p):
    if not secrets.compare_digest(p.encode().hex(), db.key):
        raise ValueError("Incorrect archive passphrase")


def destination(path):
    p = Path(path).expanduser()
    if not p.is_absolute():
        raise ValueError("Use an absolute path")
    return p


def policy():
    path = Path("/etc/screenleaf/policy.json")
    return json.loads(path.read_text()) if path.exists() else {}


def enforce(cfg):
    rules = policy()
    if rules.get("disableCloud"):
        cfg["level"] = min(1, int(cfg["level"]))
    if rules.get("disableImages"):
        cfg["screens"] = False
    if rules.get("exclude"):
        cfg["exclude"] = ", ".join(
            dict.fromkeys([cfg["exclude"], rules["exclude"]])
        ).strip(", ")
    return cfg


def project_name(s):
    return re.sub(r"[^a-z0-9-]+", "-", s.lower()).strip("-")[:46] or "workflow"


class Service:
    def __init__(self, emit, demo=False):
        self.emit = emit
        self.demo = demo
        self.demo_only = demo
        self.db = None
        self.path = ROOT / "history.db"
        self.startup_mode = (
            "off" if demo or not self.path.is_file() else startup.mode(self.path)
        )
        self.startup_pending = self.startup_mode != "off"
        self.wallet_attempted = False
        self.resume_on_unlock = False
        self.cap = None
        self.guard = threading.RLock()
        self.broker = Broker(self)
        self.tmp = None
        self.now = None
        self.packs = {}
        self.resume = 0
        self.lastbackup = 0
        self.lastcloud = 0
        self.state = "Paused"
        self.jobs = queue.Queue(100)
        self.epoch = 0
        self.last_error = ""
        self.qrkey = None
        if demo:
            self.sample()
        threading.Thread(target=self.jobs_loop, daemon=True).start()

    def sample(self):
        from .demo import demo

        self.tmp = tempfile.TemporaryDirectory()
        self.db = demo(Path(self.tmp.name) / "sample.db")
        self.demo = True

    def jobs_loop(self):
        while True:
            db, epoch, id, captured = self.jobs.get()
            try:
                if db != self.db or epoch != self.epoch:
                    continue
                cfg = db.settings
                if models_ready():
                    embed(db, id)
                if (
                    captured
                    and cfg["level"] == 4
                    and self.cap
                    and self.cap.alive
                    and time.time() - self.lastcloud > cfg["visionGap"]
                ):
                    if epoch != self.epoch or db != self.db:
                        continue
                    self.lastcloud = time.time()
                    if cfg["cloudVision"] and db.one(id, ",grid")["grid"]:
                        caption(db, id)
                    if cfg["cloudEmbed"] and epoch == self.epoch:
                        index_semantic(db, id)
                if (
                    cfg["autoExport"]
                    and time.time() - self.lastbackup > 3600
                    and self.db == db
                ):
                    db.export(cfg["autoExport"])
                    self.lastbackup = time.time()
            except Exception as e:
                failure("background indexing", e)
                self.last_error = str(e)[:140]
            finally:
                self.jobs.task_done()

    def enqueue(self, id, captured=False):
        try:
            self.jobs.put_nowait((self.db, self.epoch, id, captured))
        except queue.Full:
            log.warning("index queue full")
            self.last_error = "Index queue busy. Rebuild vectors from Settings."

    def status(self):
        d = self.db
        cap = self.cap
        grant = self.broker.grant
        info = dict(
            exists=self.path.exists(),
            demo=self.demo,
            unlocked=bool(d),
            startAtLogin=startup.login_enabled() if d and not self.demo else None,
            startupMode=self.startup_mode,
            startupPending=self.startup_pending,
            capturing=bool(cap and cap.alive),
            captureAll=capture_all(d.settings) if d else False,
            windowStream=bool(cap and cap.window_stream),
            browserConnected=bool(
                cap and cap.alive and time.time() - cap.last_browser_report < 2
            ),
            state=self.state,
            modelReady=models_ready(),
            config=d.settings if d else DEFAULT,
            backlog=self.jobs.qsize(),
            error=self.last_error,
            grant=grant and grant["expires"],
            grantAllHistory=bool(grant and grant["since"] == 0),
            resume=self.resume,
            envKey=bool(os.getenv("OPENAI_API_KEY")),
        )
        if d:
            info.update(
                d.rows(
                    "select count(*) total,min(ts) oldest,max(end) newest,count(vectors) [indexed] from moments"
                )[0]
            )
            info["size"] = d.path.stat().st_size
            info["usage"] = d.rows(
                "select kind,count(*) n,sum(amount) bytes,sum(input) i,sum(output) o from audit where ts>=? group by kind",
                [midnight(date.today())],
            )
        return info

    def command(self, op, p):
        if op == "browser":
            cap = self.cap
            if cap and cap.alive:
                now = time.time()
                cap.browsers[str(p["client"])[:50]] = [
                    dict(title=w["title"][:500], url=safeurl(w["url"]), ts=now)
                    for w in p["windows"][:30]
                    if not w.get("private")
                ]
                cap.last_browser_report = now
        elif op == "event":
            if (
                self.cap
                and self.cap.alive
                and self.cap.cfg["events"]
                and p.get("action")
                in (
                    "Button activated",
                    "Selection changed",
                    "Saved document",
                    "Tab changed",
                )
            ):
                self.cap.event = p["action"]
        elif op == "panic":
            self.panic()
        elif op == "pause":
            self.stop()
        else:
            self.emit("show", p.get("query", "")[:300])

    def stop(self):
        with self.guard:
            self.startup_pending = self.resume_on_unlock = False
            self.resume = 0
            self.epoch += 1
            self.packs.clear()
            if self.cap:
                cap = self.cap
                self.cap = None
                cap.stop(wait=True)
            self.state = "Paused"
            self.qrkey = None
            self.emit("refresh", None)

    def panic(self):
        self.stop()
        self.now = None
        self.packs.clear()
        self.broker.grant = None
        if self.db:
            self.db.remove(
                [
                    r["id"]
                    for r in self.db.rows(
                        "select id from moments where end>=?", [time.time() - 600]
                    )
                ]
            )
        self.emit("clear", None)

    def lock(self, *, session=False):
        with self.guard:
            log.info("locking archive")
            # The capture thread can detect the screen lock before the tray.
            cap = self.cap
            resume = bool(
                session
                and self.startup_mode == "wallet"
                and cap
                and not cap.once
                and (cap.alive or cap.state == "Locked")
            )
            self.stop()
            self.resume_on_unlock = resume
            self.now = None
            self.packs.clear()
            self.broker.grant = None
            db = self.db
            self.db = None
            self.last_error = ""
            if db:
                db.close()
            if self.tmp:
                self.tmp.cleanup()
                self.tmp = None
            self.demo = False
            self.emit("locked", None)

    def session_unlocked(self):
        with self.guard:
            if not self.resume_on_unlock or self.db:
                return False
            self.resume_on_unlock = False
            self.wallet_attempted = False
            self.startup_pending = True
            return True

    def start(self, once=False, passphrase=""):
        if not self.db or self.demo:
            raise ValueError("Create or unlock your personal archive first")
        if self.cap and self.cap.alive:
            raise ValueError("Pause the current capture first")
        if policy().get("disableCapture") or (once and policy().get("disableImages")):
            raise ValueError("Capture restricted by administrator")
        if locked():
            raise ValueError("Session is locked or lock status unavailable")
        if not once and not (self.db.settings["screens"] or self.db.settings["events"]):
            raise ValueError("Enable screens or activity")
        if (
            not once
            and not capture_all(self.db.settings)
            and self.db.settings["qrTrust"]
        ):
            if len(passphrase) < 10 or passphrase.encode().hex() == self.db.key:
                raise ValueError("Choose a separate vault passphrase of 10+ characters")
            from nacl.secret import SecretBox

            self.qrkey = vault_key(passphrase, self.db.salt)
            check = self.db.get("vault")
            if check:
                SecretBox(self.qrkey).decrypt(bytes.fromhex(check))
            else:
                self.db.put("vault", bytes(SecretBox(self.qrkey).encrypt(b"OK")).hex())
        self.db.prune()

        def notice(kind, data):
            if cap is not self.cap:
                return
            if kind == "indexed":
                self.enqueue(data, captured=True)
            elif kind == "now":
                self.now = data
                self.emit("now", None)
            elif kind == "state":
                self.state = data
            elif kind == "stopped" and self.state != "Paused":
                self.qrkey = None
                self.state = "Stopped · " + data
            self.emit("refresh", None)

        self.cap = cap = Capture(self.db, notice, once, self.qrkey)
        self.state = "Waiting for KDE"
        cap.start()

    def rows(self, q="", limit=120, picture=None, semantic=True):
        rows = search(self.db, q, limit, semantic, picture)
        for r in rows:
            extra = self.db.one(r["id"], ",thumb")
            r["thumb"] = uri(extra["thumb"]) if extra["thumb"] else ""
            r["text"] = r["text"][:350]
            r["note"] = r["note"][:250]
            r["visual"] = r["visual"][:300]
        return rows

    def bootstrap(self):
        # Renderer reloads after manual Lock must never reopen the archive.
        with self.guard:
            if (
                not self.startup_pending
                or self.startup_mode != "wallet"
                or self.wallet_attempted
            ):
                return self.status()
            self.wallet_attempted = True
        # Plasma's lock service and wallet may start just after the tray app.
        # This runs in the bridge worker, never on the Qt event thread.
        for delay in (0, 0.5, 1.5, 3):
            if delay:
                time.sleep(delay)
            if not self.startup_pending:
                break
            try:
                if locked():
                    continue
                password = startup.load_password(self.path)
            except Exception as exc:
                failure("startup wallet", exc)
                continue
            if not password:
                continue
            try:
                with self.guard:
                    if self.startup_pending:
                        return self.perform("unlock", {"password": password})
            except Exception as exc:
                failure("startup unlock", exc)
            break
        return self.status()

    def start_after_unlock(self):
        cfg = self.db.settings
        if cfg["qrTrust"] and not capture_all(cfg):
            return dict(self.status(), needsVault=True)
        try:
            self.start()
        except Exception as exc:
            failure("startup capture", exc)
            return dict(self.status(), startupError=str(exc)[:220])
        return dict(self.status(), startedAutomatically=True)

    def perform(self, op, a):
        if op == "status":
            return self.bootstrap() if a.get("startup") else self.status()
        if op == "unlock":
            with self.guard:
                if self.db:
                    raise ValueError("Archive already open")
                if a.get("demo"):
                    self.resume_on_unlock = False
                    self.startup_pending = False
                    self.sample()
                else:
                    if locked():
                        raise ValueError("Unlock your Plasma session first")
                    create = a.get("create", False)
                    if self.demo_only:
                        raise ValueError("Restart without --demo")
                    candidate = Store(self.path, a["password"], create)
                    try:
                        candidate.configure(
                            enforce(
                                candidate.settings | (a["config"] if create else {})
                            )
                        )
                        candidate.prune()
                    except Exception:
                        candidate.close()
                        raise
                    self.db = candidate
                    self.resume_on_unlock = False
                    if self.startup_pending:
                        self.startup_pending = False
                        if not create and not a.get("skipRecording"):
                            return self.start_after_unlock()
                return self.status()
        if op == "restore":
            if self.demo_only:
                raise ValueError("Restart without --demo")
            if self.db or self.path.exists():
                raise ValueError("Restore requires an empty profile")
            src = destination(a["path"])
            temp = Store(src, a["password"])
            temp.close()
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with src.open("rb") as f, self.path.open("xb") as out:
                shutil.copyfileobj(f, out)
            return True
        db = self.db
        if not db:
            raise ValueError("Locked")
        if op == "lock":
            return self.lock()
        if op == "policy":
            return policy()
        if op == "testConnection":
            if self.demo:
                raise ValueError("Exit the demo to test a provider connection.")
            if policy().get("disableCloud"):
                raise ValueError("Cloud requests are disabled by your administrator.")
            return test_connection(
                db, a.get("endpoint", db.settings["endpoint"]), a.get("key", "")
            )
        if op == "browserHost":
            browser = a["browser"]
            if self.demo or browser not in ("chrome", "chromium", "brave", "firefox"):
                raise ValueError("Choose a supported browser in your personal archive")
            root = Path(__file__).resolve().parents[1]
            subprocess.run(
                [root / "scripts/browser-host.py", browser],
                check=True,
                capture_output=True,
                timeout=10,
            )
            extension = "firefox/manifest.json" if browser == "firefox" else "chromium"
            return str(root / "browser" / extension)
        if op == "start":
            return self.start(a.get("once", False), a.get("passphrase", ""))
        if op == "stop":
            self.stop()
            if a.get("minutes"):
                self.resume = time.time() + int(a["minutes"]) * 60
            return
        if op == "panic":
            return self.panic()
        if op == "config":
            if not self.demo:
                require_pass(db, a["password"])
            self.stop()
            self.broker.grant = None
            self.packs.clear()
            cfg = enforce(db.settings | a["config"])
            if a.get("key") and not self.demo:
                savekey(cfg, a["key"])
            if cfg.get("autoExport"):
                target = destination(cfg["autoExport"])
                if target.suffix != ".screenleaf":
                    raise ValueError("Use a .screenleaf destination")
                cfg["autoExport"] = str(target)
            db.configure(cfg)
            if (
                not self.demo
                and "startupMode" in a
                and a["startupMode"] != self.startup_mode
            ):
                startup.configure(self.path, a["startupMode"], a["password"])
                self.startup_mode = a["startupMode"]
            if not self.demo and "startAtLogin" in a:
                startup.set_login(a["startAtLogin"])
            db.prune()
            return self.status()
        if op == "deep":
            ids = deep(db, a["q"])
            return [db.one(id) for id in ids]
        if op == "session":
            r = db.one(a["id"])
            related = db.rows(
                "select id,ts,end from moments where app=? and ts<=? order by ts desc",
                (r["app"], r["ts"]),
            )
            ids = []
            cutoff = r["ts"]
            for other in related:
                if cutoff - other["end"] > 600:
                    break
                ids.append(other["id"])
                cutoff = other["ts"]
            return ids
        if op == "list":
            pic = image_data(a["picture"]) if a.get("picture") else None
            return self.rows(
                a.get("q", ""), a.get("limit", 120), pic, a.get("semantic", True)
            )
        if op == "detail":
            id = a["id"]
            if id == 0:
                im, r, boxes = self.now
                return dict(r, id=0, image=uri(binary(im, "PNG"), "png"), boxes=boxes)
            r = db.one(id, ",boxes,grid,qr is not null protected")
            r["boxes"] = json.loads(r["boxes"])
            r["image"] = ""
            if r.pop("grid"):
                qrkey = vault_key(a["password"], db.salt) if a.get("password") else None
                im = db.image(id, qrkey)
                r["image"] = uri(binary(im, "PNG"), "png")
            return r
        if op == "dismiss":
            self.now = None
            return
        if op == "edit":
            db.edit(a["id"], project=a["project"][:200], note=a["note"][:20000])
            self.enqueue(a["id"])
            return
        if op == "timeline":
            start, end = a["start"], a["end"]
            return db.rows(
                "select monitor,cast((ts-?)*84/(? - ?) as int) slot,count(*) n,max(id) id,max(ts) ts from moments where ts>=? and ts<? group by monitor,slot",
                [start, end, start, start, end],
            )
        if op == "preview":
            r = db.one(a["id"], ",thumb")
            return dict(
                thumb=uri(r["thumb"]) if r["thumb"] else "", app=r["app"], ts=r["ts"]
            )
        if op == "delete":
            self.stop()
            self.broker.grant = None
            self.packs.clear()
            if a.get("all"):
                if not self.demo:
                    require_pass(db, a["password"])
                ids = [r["id"] for r in db.rows("select id from moments")]
            elif a.get("minutes"):
                now = time.time()
                ids = [
                    r["id"]
                    for r in db.rows(
                        "select id from moments where ts<=? and end>=?",
                        [now, now - 60 * a["minutes"]],
                    )
                ]
            elif a.get("field") in ("app", "url", "project"):
                ids = [
                    r["id"]
                    for r in db.rows(
                        "select id from moments where " + a["field"] + "=?",
                        [a["value"]],
                    )
                ]
            elif a.get("range"):
                _, start, end, _ = parse(a["range"])
                ids = [
                    r["id"]
                    for r in db.rows(
                        "select id from moments where ts<? and end>=?", [end, start]
                    )
                ]
            else:
                ids = a["ids"]
            return db.remove(ids)
        if op == "export":
            db.export(destination(a["path"]))
            return
        if op == "grant":
            if policy().get("disableAgents"):
                raise ValueError("Agent access restricted by administrator")
            if not self.demo:
                require_pass(db, a.pop("password"))
            self.broker.permit(**a)
            return
        if op == "revoke":
            self.broker.grant = None
            return
        if op == "reindex":
            if not models_ready():
                raise ValueError("Run scripts/models.sh first")
            for r in db.rows("select id from moments where vectors is null"):
                if self.db != db:
                    break
                embed(db, r["id"])
            return
        if op == "prepare":
            epoch = self.epoch
            pack = prepare(db, a["q"], a.get("ids"), a.get("images"))
            if self.db is not db or self.epoch != epoch:
                raise ValueError("Review expired")
            self.packs.clear()
            token = secrets.token_hex(16)
            self.packs[token] = pack
            return dict(token=token, **pack)
        if op == "answer":
            pack = self.packs.pop(a["token"])
            for id in pack["ids"]:
                db.one(id)
            result = answer(db, pack)
            for id in pack["ids"]:
                db.one(id)
            return result
        if op == "insights":
            rows = search(db, a.get("q", ""), 1500)
            return dict(
                summary=brief(rows),
                workflows=workflows(rows),
                projects=sorted(set(r["project"] for r in rows if r["project"])),
                apps=sorted(set(r["app"] for r in rows)),
                count=len(rows),
            )
        if op == "recover":
            return recover([db.one(i) for i in a["ids"]])
        if op == "diff":
            x, y = map(db.one, a["ids"])
            diff = compare(x, y)
            image = ""
            if db.one(x["id"], ",grid")["grid"] and db.one(y["id"], ",grid")["grid"]:
                im = db.image(y["id"])
                prev = db.image(x["id"]).resize(im.size)
                mask = (
                    ImageChops.difference(im, prev)
                    .convert("L")
                    .point(lambda v: 255 if v > 10 else 0)
                )
                image = uri(
                    thumbnail(
                        Image.composite(im, Image.new("RGB", im.size, "#171827"), mask),
                        (1550, 1000),
                    )
                )
            return dict(text=diff, image=image)
        if op == "near":
            row = db.one(a["id"])
            return db.rows(
                "select id,title,app,ts from moments where monitor=? and ts between ? and ? order by ts limit 100",
                [row["monitor"], row["ts"] - 600, row["ts"] + 900],
            )
        if op == "voice":
            from .voice import listen

            return listen()
        if op == "speak":
            subprocess.Popen(
                ["espeak-ng", "--stdin"], stdin=subprocess.PIPE
            ).communicate(a["text"][:4000].encode())
            return
        if op == "save":
            path = destination(a["path"])
            if path.suffix not in (".md", ".txt", ".png", ".ics"):
                raise ValueError("Use .md, .txt, .png or .ics")
            with path.open("xb") as f:
                if path.suffix == ".png":
                    image_data(a["data"]).save(f, "PNG")
                else:
                    f.write(a["data"].encode())
            return str(path)
        raise ValueError("Unknown operation")
