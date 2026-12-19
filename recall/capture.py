"""XDG portal and KDE context. No direct compositor screen-grab fallback."""

import hashlib
import json
import queue
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import dbus
import dbus.mainloop.glib
import dbus.service
import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst
from PIL import Image

from .privacy import eligible, inspect, matches

PORTAL = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
CAST = "org.freedesktop.portal.ScreenCast"
IFACE = "org.recall3.Context"


def token():
    return "r" + uuid.uuid4().hex


def locked():
    try:
        bus = dbus.SessionBus(private=True)
        try:
            return bool(
                bus.call_blocking(
                    "org.freedesktop.ScreenSaver",
                    "/ScreenSaver",
                    "org.freedesktop.ScreenSaver",
                    "GetActive",
                    "",
                    (),
                    timeout=2,
                )
            )
        finally:
            bus.close()
    except Exception:
        return True


class Context(dbus.service.Object):
    def __init__(self, cap):
        self.cap = cap
        self.name = dbus.service.BusName(IFACE, bus=cap.bus, do_not_queue=True)
        super().__init__(self.name, "/Context")

    @dbus.service.method(
        IFACE,
        in_signature="s",
        out_signature="b",
        async_callbacks=("reply", "error"),
        sender_keyword="sender",
    )
    def Report(self, data, reply, error, sender=None):
        if sender != self.cap.kwin_owner:
            return reply(False)
        ctx = json.loads(data)
        if self.cap.alive:
            ctx["ts"] = time.time()
            self.cap.context = ctx
        GLib.timeout_add(350, lambda: reply(self.cap.alive))


def pixels(sample):
    st = sample.get_caps().get_structure(0)
    w, h = st.get_value("width"), st.get_value("height")
    buf = sample.get_buffer()
    raw = buf.extract_dup(0, buf.get_size())
    return Image.frombytes("RGB", (w, h), raw, "raw", "RGB", len(raw) // h, 1)


class Capture:
    def __init__(self, db, notify, once=False, qrkey=None):
        self.db = db
        self.cfg = db.settings
        self.notify = notify
        self.once = once
        self.qrkey = qrkey
        self.alive = True
        self.context = {}
        self.pipes = []
        self.session = None
        self.loop = None
        self.bus = None
        self.queue = queue.Queue(maxsize=4)
        self.pending = set()
        self.cache = {}
        self.ocr_cache = {}
        self.lastcloud = 0
        self.lastcheck = 0
        self.last_event = None
        self.state = "Requesting permission"
        self.guard = threading.RLock()
        self.browsers = {}
        self.lastactivity = time.time()
        self.lastctx = ""
        self.valid_since = 0
        self.window_stream = False
        self.stamps = {}
        self.bounds = {}
        self.helper = None
        self.event = None
        self.last_event_at = 0
        self.generation = 0

    def report(self, msg):
        if msg != self.state:
            self.state = msg
            self.notify("state", msg)
            if not self.once and msg in (
                "Unverified workspace",
                "Unverified browser",
                "Sensitive window",
                "Sensitive text",
                "Source rules",
                "Fullscreen",
                "Idle",
            ):
                self.db.audit("skipped:" + msg)

    def stop(self):
        with self.guard:
            self.alive = False
            self.qrkey = None
            self.context = {}
            self.browsers.clear()
            self.last_event = None
        if self.loop:
            self.loop.quit()

    def fail(self, msg):
        self.report(msg)
        self.stop()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            Gst.init(None)
            self.loop = GLib.MainLoop()
            self.bus = dbus.SessionBus(
                private=True, mainloop=dbus.mainloop.glib.DBusGMainLoop()
            )
            self.kwin_owner = self.bus.get_name_owner("org.kde.KWin")
            self.receiver = Context(self)
            if self.cfg["atspi"] and self.cfg["events"] and not self.once:
                self.helper = subprocess.Popen(
                    [sys.executable, "-m", "recall.activity"]
                )
            scripting = dbus.Interface(
                self.bus.get_object("org.kde.KWin", "/Scripting"),
                "org.kde.kwin.Scripting",
            )
            self.script = "recall3-context"
            if scripting.isScriptLoaded(self.script):
                scripting.unloadScript(self.script)
            idx = scripting.loadScript(
                str(Path(__file__).with_name("context.js")), self.script, signature="ss"
            )
            if idx < 0:
                raise RuntimeError("KWin script failed")
            self.bus.get_object("org.kde.KWin", f"/Scripting/Script{idx}").run(
                dbus_interface="org.kde.kwin.Script"
            )
            if self.cfg["screens"] or self.once:
                self.portal = dbus.Interface(self.bus.get_object(PORTAL, ROOT), CAST)
            if self.cfg["screens"] or self.once:
                self.request(
                    "CreateSession", [], dict(session_handle_token=token()), self.select
                )
            else:
                self.report("Activity only")
            threading.Thread(target=self.work, daemon=True).start()
            self.timer = GLib.timeout_add(400, self.tick)
            if self.alive:
                self.loop.run()
        except Exception as e:
            self.report(
                "Capture unavailable · " + type(e).__name__ + " " + str(e)[:160]
            )
        finally:
            self.alive = False
            self.ocr_cache.clear()
            if self.helper:
                self.helper.terminate()
                self.helper.wait(timeout=3)
            for p in self.pipes:
                p.set_state(Gst.State.NULL)
            try:
                if self.session:
                    self.bus.get_object(PORTAL, self.session).Close(
                        dbus_interface="org.freedesktop.portal.Session"
                    )
            except Exception:
                pass
            try:
                scripting.unloadScript(self.script)
            except Exception:
                pass
            if self.bus:
                self.bus.close()
            self.context = {}
            self.browsers.clear()
            self.last_event = None
            self.qrkey = None
            while not self.queue.empty():
                self.queue.get_nowait()
            self.notify("stopped", self.state)

    def request(self, method, args, opts, callback):
        t = token()
        opts["handle_token"] = t
        path = (
            ROOT
            + "/request/"
            + self.bus.get_unique_name()[1:].replace(".", "_")
            + "/"
            + t
        )

        def done(code, data):
            match.remove()
            if not self.alive:
                return
            if code:
                return self.fail("Permission cancelled")
            try:
                callback(data)
            except Exception as e:
                self.fail("Portal failed · " + str(e)[:140])

        match = self.bus.add_signal_receiver(
            done,
            "Response",
            "org.freedesktop.portal.Request",
            bus_name=PORTAL,
            path=path,
        )
        getattr(self.portal, method)(*args, dbus.Dictionary(opts, signature="sv"))

    def select(self, data):
        self.session = data["session_handle"]
        self.bus.add_signal_receiver(
            lambda *args: self.fail("Permission revoked"),
            "Closed",
            "org.freedesktop.portal.Session",
            bus_name=PORTAL,
            path=self.session,
        )
        opts = dict(
            types=dbus.UInt32(2 if self.cfg["level"] == 0 else 3),
            multiple=dbus.Boolean(not self.once and self.cfg["level"] != 0),
            cursor_mode=dbus.UInt32(1),
        )
        if self.cfg["restore"] and not self.once:
            opts["persist_mode"] = dbus.UInt32(2)
            if saved := self.db.get("restore"):
                opts["restore_token"] = saved
        self.request(
            "SelectSources",
            [self.session],
            opts,
            lambda _: self.request("Start", [self.session, ""], {}, self.open),
        )

    def open(self, data):
        if self.cfg["level"] == 0 and (
            len(data["streams"]) != 1
            or int(data["streams"][0][1].get("source_type", 0)) != 2
        ):
            raise ValueError("High privacy requires a single window")
        self.window_stream = any(
            int(props.get("source_type", 2)) == 2 for node, props in data["streams"]
        )
        if not self.once and self.cfg["restore"]:
            self.db.put("restore", str(data.get("restore_token", "")))
        for n, (node, props) in enumerate(data["streams"]):
            if "position" in props and "size" in props:
                self.bounds[str(n + 1)] = (*props["position"], *props["size"])
            fd = self.portal.OpenPipeWireRemote(
                self.session, dbus.Dictionary({}, signature="sv")
            ).take()
            pipe = Gst.parse_launch(
                f"pipewiresrc fd={fd} path={int(node)} keepalive-time=1500 always-copy=true do-timestamp=true ! video/x-raw,max-framerate=2/1 ! queue leaky=downstream max-size-buffers=1 ! videoconvert ! video/x-raw,format=RGB ! appsink name=out emit-signals=true max-buffers=1 drop=true sync=false"
            )
            pipe.get_by_name("out").connect("new-sample", self.receive, str(n + 1))
            self.pipes.append(pipe)
            pipe.set_state(Gst.State.PLAYING)
        self.report("Waiting for eligible screen")

    def meta(self):
        return eligible(
            dict(self.context, window_stream=self.window_stream),
            self.cfg,
            [i for rows in list(self.browsers.values()) for i in rows],
        )

    def tick(self):
        if not self.alive:
            return False
        if locked():
            self.fail("Locked")
            return False
        for p in self.pipes:
            msg = p.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg:
                self.fail(
                    "Stream ended"
                    if msg.type == Gst.MessageType.EOS
                    else str(msg.parse_error()[0])[:160]
                )
                return False
        try:
            meta = self.meta()
            finger = json.dumps(self.context["windows"])
            if finger != self.lastctx:
                self.lastctx = finger
                self.valid_since = time.time()
                self.lastactivity = time.time()
                self.stamps = {}
                self.generation += 1
            action = self.event
            self.event = None
            if (
                self.cfg["events"]
                and not self.once
                and (meta != self.last_event or action)
                and time.time() - self.valid_since > 0.5
            ):
                self.last_event = meta
                if (
                    not self.cfg["screens"]
                    or "activity-only" in meta["tags"]
                    or (action and time.time() - self.last_event_at > 2)
                ):
                    self.last_event_at = time.time()
                    self.queue.put_nowait(
                        (
                            "Activity",
                            dict(
                                meta, action=action or "Focused window", ts=time.time()
                            ),
                            None,
                            self.generation,
                        )
                    )
            if self.pipes and time.time() - self.lastactivity > self.cfg["idle"]:
                self.report("Idle")
        except ValueError as e:
            self.valid_since = 0
            self.lastctx = ""
            self.generation += 1
            self.report(str(e))
        except queue.Full:
            pass
        return True

    def receive(self, sink, mon):
        sample = sink.emit("pull-sample")
        if not sample or not self.alive:
            return Gst.FlowReturn.OK
        now = time.time()
        if not self.valid_since or now - self.valid_since < 0.55 or mon in self.pending:
            return Gst.FlowReturn.OK
        if now - self.stamps.get(mon, 0) < self.cfg["interval"]:
            return Gst.FlowReturn.OK
        try:
            meta = self.meta()
            if "activity-only" in meta["tags"]:
                return Gst.FlowReturn.OK
            if self.lastctx != json.dumps(self.context["windows"]):
                return Gst.FlowReturn.OK
            self.stamps[mon] = now
            if mon in self.bounds:
                x, y, w, h = self.bounds[mon]

                def intersects(window):
                    a, b, width, height = window["rect"]
                    return (
                        not window.get("hidden")
                        and a < x + w
                        and a + width > x
                        and b < y + h
                        and b + height > y
                    )

                windows = [
                    window for window in self.context["windows"] if intersects(window)
                ]
                if not any(win["active"] for win in windows):
                    meta.update(
                        app="Screen " + mon, title="", project="", url="", action=""
                    )
                    if len(windows) == 1:
                        other = dict(
                            self.context, windows=[dict(windows[0], active=True)]
                        )
                        info = eligible(
                            other,
                            self.cfg,
                            [
                                i
                                for batch in list(self.browsers.values())
                                for i in batch
                            ],
                        )
                        info["tags"] = meta["tags"]
                        meta = info
            if not self.cfg["events"]:
                meta = {"app": "Screen", "tags": meta["tags"]}
            self.pending.add(mon)
            self.queue.put_nowait(
                (mon, dict(meta, ts=now), pixels(sample), self.generation)
            )
        except (ValueError, queue.Full):
            self.pending.discard(mon)
        except Exception:
            self.fail("Stream conversion failed")
        return Gst.FlowReturn.OK

    def work(self):
        while self.alive:
            try:
                mon, meta, im, generation = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if generation != self.generation:
                    continue
                if locked():
                    self.fail("Locked")
                    break
                meta["monitor"] = mon
                fp = (
                    hashlib.blake2b(im.tobytes(), digest_size=16).digest()
                    if im
                    else None
                )
                if im and self.cache.get(mon, (None,))[0] == fp and not self.once:
                    _, id, last, app = self.cache[mon]
                    if app == (
                        meta.get("title"),
                        meta.get("app"),
                        meta.get("url"),
                        generation,
                    ) and time.time() - last < max(45, self.cfg["interval"] * 2):
                        if time.time() - self.lastactivity >= self.cfg["idle"]:
                            self.cache[mon] = (fp, id, time.time(), app)
                            continue
                        if time.time() - self.lastactivity < self.cfg["idle"]:
                            with self.guard, self.db.lock, self.db.db:
                                if self.alive and generation == self.generation:
                                    self.db.db.execute(
                                        "update moments set end=? where id=?",
                                        (meta["ts"], id),
                                    )
                            self.cache[mon] = (fp, id, time.time(), app)
                        continue
                self.lastactivity = time.time()
                boxes = []
                protected = None
                if im:
                    im, values, boxes, protected = inspect(
                        im, self.cfg, self.ocr_cache.setdefault(mon, {})
                    )
                    values["tags"] = (
                        values["tags"] + " " + meta.get("tags", "")
                    ).strip()
                    meta.update(values)
                    if (
                        not matches(meta["app"], self.cfg["qrTrust"])
                        or len(self.context["windows"]) != 1
                        or not self.window_stream
                    ):
                        protected = None
                with self.guard:
                    if not self.alive:
                        break
                    if locked():
                        self.fail("Locked")
                        break
                    if (
                        generation != self.generation
                        or time.time() - self.context.get("ts", 0) > 2
                    ):
                        continue
                    if self.once:
                        self.notify("now", (im, meta, boxes))
                        self.stop()
                        break
                    if time.time() - self.lastcheck > 60:
                        self.db.prune()
                        self.lastcheck = time.time()
                    id, new = self.db.add(meta, im, boxes, protected, self.qrkey)
                    self.cache[mon] = (
                        fp,
                        id,
                        time.time(),
                        (
                            meta.get("title"),
                            meta.get("app"),
                            meta.get("url"),
                            generation,
                        ),
                    )
                self.report("Recording" if im else "Activity only")
                if new:
                    self.notify("indexed", id)
            except ValueError as e:
                self.report(str(e))
            except Exception as e:
                self.fail("Indexing stopped · " + type(e).__name__)
            finally:
                self.pending.discard(mon)
