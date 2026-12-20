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

from .diagnostics import failure, log
from .privacy import eligible, inspect, matches, source_limits
from .store import capture_all

PORTAL = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
CAST = "org.freedesktop.portal.ScreenCast"
IFACE = "org.screenleaf.Context"


def token():
    return "r" + uuid.uuid4().hex


def private_bus(**kwargs):
    bus = dbus.SessionBus(private=True, **kwargs)
    # Qt can dispatch the queued Disconnected signal after capture teardown.
    # libdbus would otherwise call _exit(1), even for our own close().
    bus.set_exit_on_disconnect(False)
    return bus


def locked():
    try:
        bus = private_bus()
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
        self.whole_display = not once and capture_all(self.cfg)
        self.continuous = self.whole_display and not source_limits(self.cfg)
        self.restore_key = "restoreDisplays" if self.whole_display else "restore"
        self.qrkey = qrkey
        self.alive = True
        self.context = {}
        self.pipes = []
        self.session = None
        self.loop = None
        self.thread = None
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
        self.last_browser_report = 0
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
            if msg in (
                "Recording",
                "Activity only",
                "Waiting for first frame",
                "Waiting for eligible screen",
                "Waiting for activity",
                "Idle",
                "Permission cancelled",
                "Permission revoked",
                "Locked",
            ):
                log.debug("capture state=%s", msg)
            self.state = msg
            self.notify("state", msg)
            if not self.once and msg in (
                "Unverified workspace",
                "Unverified browser",
                "Screenleaf visible",
                "Sensitive window",
                "Sensitive text",
                "Source rules",
                "Fullscreen",
                "Idle",
            ):
                self.db.audit("skipped:" + msg)

    def stop(self, *, wait=False):
        with self.guard:
            self.alive = False
            self.qrkey = None
            self.context = {}
            self.browsers.clear()
            self.last_event = None
        if self.loop:
            self.loop.quit()
        # A GStreamer callback may still enter Python until run() has set
        # the pipelines to NULL. Only external callers can wait for that.
        if wait and self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                log.warning("capture thread still running after 5s")

    def fail(self, msg):
        self.report(msg)
        self.stop()

    def disconnected(self, bus):
        if self.alive:
            log.error("session bus disconnected during capture")
            self.fail("Session bus disconnected")

    def start(self):
        log.info("capture starting display=%s once=%s", self.whole_display, self.once)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        try:
            Gst.init(None)
            self.loop = GLib.MainLoop()
            self.bus = private_bus(mainloop=dbus.mainloop.glib.DBusGMainLoop())
            self.bus.call_on_disconnection(self.disconnected)
            self.kwin_owner = self.bus.get_name_owner("org.kde.KWin")
            self.receiver = Context(self)
            if self.cfg["atspi"] and self.cfg["events"] and not self.once:
                self.helper = subprocess.Popen(
                    [sys.executable, "-m", "screenleaf_app.activity"]
                )
            scripting = dbus.Interface(
                self.bus.get_object("org.kde.KWin", "/Scripting"),
                "org.kde.kwin.Scripting",
            )
            self.script = "screenleaf-context"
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
                self.report("Waiting for activity")
            threading.Thread(target=self.work, daemon=True).start()
            self.timer = GLib.timeout_add(400, self.tick)
            if self.alive:
                self.loop.run()
        except Exception as e:
            failure("capture setup", e)
            self.report(
                "Capture unavailable · " + type(e).__name__ + " " + str(e)[:160]
            )
        finally:
            log.info("capture teardown streams=%d", len(self.pipes))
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
            except Exception as exc:
                failure("portal close", exc)
            try:
                scripting.unloadScript(self.script)
            except Exception as exc:
                failure("KWin script unload", exc)
            if self.bus:
                self.bus.close()
            self.context = {}
            self.browsers.clear()
            self.last_event = None
            self.qrkey = None
            while not self.queue.empty():
                self.queue.get_nowait()
            self.notify("stopped", self.state)
            log.info("capture stopped")

    def request(self, method, args, opts, callback):
        log.debug("portal request %s", method)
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
                failure("portal response", e)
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
        # ScreenCast source bits: monitor (1), window (2), or either (3).
        types = 2 if self.cfg["level"] == 0 else 3
        opts = dict(
            types=dbus.UInt32(1 if self.whole_display else types),
            multiple=dbus.Boolean(not self.once and self.cfg["level"] != 0),
            cursor_mode=dbus.UInt32(1),
        )
        if self.cfg["restore"] and not self.once:
            opts["persist_mode"] = dbus.UInt32(2)
            if saved := self.db.get(self.restore_key):
                opts["restore_token"] = saved
        self.request(
            "SelectSources",
            [self.session],
            opts,
            lambda _: self.request("Start", [self.session, ""], {}, self.open),
        )

    def open(self, data):
        log.info("portal streams=%d", len(data["streams"]))
        if not data["streams"]:
            raise ValueError("No capture source selected")
        if self.whole_display and any(
            int(props.get("source_type", 1)) != 1 for _, props in data["streams"]
        ):
            raise ValueError("Select entire displays for Capture all")
        if self.cfg["level"] == 0 and (
            len(data["streams"]) != 1
            or int(data["streams"][0][1].get("source_type", 0)) != 2
        ):
            raise ValueError("High privacy requires a single window")
        self.window_stream = (
            any(
                int(props.get("source_type", 2)) == 2 for node, props in data["streams"]
            )
            and not self.whole_display
        )
        if not self.once and self.cfg["restore"]:
            self.db.put(self.restore_key, str(data.get("restore_token", "")))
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
        self.report(
            "Waiting for first frame"
            if self.whole_display
            else "Waiting for eligible screen"
        )

    def meta(self, context=None):
        return eligible(
            dict(
                self.context if context is None else context,
                window_stream=self.window_stream,
            ),
            self.cfg,
            [i for rows in list(self.browsers.values()) for i in rows],
            whole_display=self.whole_display,
        )

    def tick(self):
        if not self.alive:
            return False
        if locked():
            self.fail("Locked")
            return False
        if (self.cfg["screens"] or self.once) and not self.pipes:
            # Keep the KDE permission prompt distinct from a privacy veto.
            return True
        for p in self.pipes:
            msg = p.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg:
                if msg.type == Gst.MessageType.EOS:
                    log.warning("GStreamer end of stream")
                else:
                    log.error(
                        "GStreamer stream failure code=%d", msg.parse_error()[0].code
                    )
                self.fail(
                    "Stream ended"
                    if msg.type == Gst.MessageType.EOS
                    else str(msg.parse_error()[0])[:160]
                )
                return False
        try:
            meta = self.meta()
            finger = json.dumps(self.context.get("windows", []))
            if finger != self.lastctx or not self.valid_since:
                # Display pixels remain eligible during focus and title changes.
                # Filtered streams must settle before accepting another frame.
                if not self.continuous:
                    self.valid_since = time.time()
                    self.stamps = {}
                    self.generation += 1
                elif not self.valid_since:
                    self.valid_since = time.time()
                if not self.lastctx and not self.continuous:
                    self.report(
                        "Waiting for eligible screen"
                        if self.pipes
                        else "Waiting for activity"
                    )
                self.lastctx = finger
                self.lastactivity = time.time()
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
            if (
                not self.whole_display
                and self.pipes
                and time.time() - self.lastactivity > self.cfg["idle"]
            ):
                self.report("Idle")
        except ValueError as e:
            self.valid_since = 0
            self.lastctx = ""
            self.last_event = None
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
        if mon in self.pending or (
            not self.continuous
            and (not self.valid_since or now - self.valid_since < 0.55)
        ):
            return Gst.FlowReturn.OK
        if now - self.stamps.get(mon, 0) < self.cfg["interval"]:
            return Gst.FlowReturn.OK
        try:
            context = self.context
            generation = self.generation
            meta = self.meta(context)
            if "activity-only" in meta["tags"]:
                return Gst.FlowReturn.OK
            if self.lastctx != json.dumps(context.get("windows", [])):
                if not self.continuous:
                    return Gst.FlowReturn.OK
                meta["tags"] = "local-only"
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
                    window
                    for window in context.get("windows", [])
                    if intersects(window)
                ]
                if not any(win["active"] for win in windows):
                    meta.update(
                        app="Screen " + mon, title="", project="", url="", action=""
                    )
                    if len(windows) == 1:
                        other = dict(context, windows=[dict(windows[0], active=True)])
                        info = self.meta(other)
                        if "activity-only" in info["tags"]:
                            return Gst.FlowReturn.OK
                        info["tags"] = meta["tags"] or info["tags"]
                        meta = info
            if not self.cfg["events"]:
                meta = {"app": "Screen", "tags": meta["tags"]}
            self.pending.add(mon)
            self.queue.put_nowait((mon, dict(meta, ts=now), pixels(sample), generation))
        except (ValueError, queue.Full):
            self.pending.discard(mon)
        except Exception as exc:
            failure("stream conversion", exc)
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
                source = (
                    meta.get("title"),
                    meta.get("app"),
                    meta.get("url"),
                    meta.get("tags"),
                    generation,
                )
                if im and self.cache.get(mon, (None,))[0] == fp and not self.once:
                    _, id, last, app = self.cache[mon]
                    if app == source and time.time() - last < max(
                        45, self.cfg["interval"] * 2
                    ):
                        if (
                            self.whole_display
                            or time.time() - self.lastactivity < self.cfg["idle"]
                        ):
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
                        im,
                        self.cfg,
                        self.ocr_cache.setdefault(mon, {}),
                        whole_display=self.whole_display,
                    )
                    values["tags"] = (
                        values["tags"] + " " + meta.get("tags", "")
                    ).strip()
                    meta.update(values)
                    if (
                        not matches(meta["app"], self.cfg["qrTrust"])
                        or len(self.context.get("windows", [])) != 1
                        or not self.window_stream
                    ):
                        protected = None
                with self.guard:
                    if not self.alive:
                        break
                    if locked():
                        self.fail("Locked")
                        break
                    if generation != self.generation:
                        continue
                    if time.time() - self.context.get("ts", 0) > 2:
                        if not self.continuous:
                            continue
                        meta["tags"] = "local-only " + meta["tags"]
                    if self.once:
                        self.notify("now", (im, meta, boxes))
                        self.stop()
                        break
                    if time.time() - self.lastcheck > 60:
                        self.db.prune()
                        self.lastcheck = time.time()
                    id, new = self.db.add(meta, im, boxes, protected, self.qrkey)
                    self.cache[mon] = (fp, id, time.time(), source)
                if im or not self.cfg["screens"] or "activity-only" in meta["tags"]:
                    self.report("Recording" if im else "Activity only")
                if new:
                    self.notify("indexed", id)
            except ValueError as e:
                self.report(str(e))
            except Exception as e:
                failure("capture indexing", e)
                self.fail("Indexing stopped · " + type(e).__name__)
            finally:
                self.pending.discard(mon)
