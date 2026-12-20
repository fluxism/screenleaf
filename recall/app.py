"""Qt tray, local-only WebEngine renderer and a narrow async UI bridge."""

import concurrent.futures
import fcntl
import json
import os
import resource
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPen
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QSystemTrayIcon

from .broker import request, socket_path
from .capture import locked
from .privacy import safeurl
from .service import Service, image_data

UI = Path(__file__).with_name("ui")
DESKTOP_ID = "org.recall3.Desktop"


def recording_icon(logo):
    """Keep the app recognizable even when the tray is only 16 pixels high."""
    result = QIcon()
    for size in (16, 22, 24, 32, 48, 64):
        image = logo.pixmap(QSize(size, size), 1.0)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(size / 64, size / 64)
            painter.setPen(QPen(QColor("#161522"), 4))
            painter.setBrush(QColor("#ff465f"))
            painter.drawEllipse(33, 33, 29, 29)
        result.addPixmap(image)
    return result


class Local(QWebEnginePage):
    def acceptNavigationRequest(self, url, *args):
        return url.toLocalFile() == str(UI / "index.html")

    def javaScriptConsoleMessage(self, level, msg, line, source):
        if "--demo" in sys.argv:
            print("renderer", line, msg, file=sys.stderr)


class Bridge(QObject):
    result = Signal(str, str)
    event = Signal(str, str)
    native = Signal(str, object)

    def __init__(self, parent, demo):
        super().__init__(parent)
        self.pool = concurrent.futures.ThreadPoolExecutor(5)
        self.service = Service(self.send, demo)

    def send(self, k, data):
        self.native.emit(k, data)

    @Slot(str, str, str)
    def call(self, id, op, raw):
        a = json.loads(raw)
        if op in ("copy", "copyImage", "open", "hide", "quit", "editImage", "mail"):
            self.native.emit(op, a)
            self.result.emit(id, "{}")
            return

        def task():
            try:
                out = dict(data=self.service.perform(op, a))
            except Exception as e:
                out = dict(error=str(e)[:220] or type(e).__name__)
            self.result.emit(id, json.dumps(out))

        self.pool.submit(task)


class Window(QMainWindow):
    def __init__(self, demo):
        super().__init__()
        self.setWindowTitle("Recall³")
        self.resize(1420, 920)
        self.setMinimumSize(850, 640)
        self.setWindowIcon(QIcon.fromTheme(DESKTOP_ID, QIcon(str(UI / "mark.svg"))))
        self.bridge = Bridge(self, demo)
        self.s = self.bridge.service
        self.bridge.native.connect(self.action)
        self.view = QWebEngineView(self)
        self.setCentralWidget(self.view)
        self.profile = QWebEngineProfile(self.view)
        self.page = Local(self.profile, self.view)
        self.view.setPage(self.page)
        self.page.setBackgroundColor(QColor("#0f1017"))
        for attr in (
            "LocalStorageEnabled",
            "JavascriptCanOpenWindows",
            "LocalContentCanAccessRemoteUrls",
            "AllowRunningInsecureContent",
            "PluginsEnabled",
        ):
            self.page.settings().setAttribute(
                getattr(QWebEngineSettings.WebAttribute, attr), False
            )
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("native", self.bridge)
        self.page.setWebChannel(self.channel)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        self.view.load(QUrl.fromLocalFile(str(UI / "index.html")))
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.recording_icon = recording_icon(self.windowIcon())
        self.tray_state = None
        self.menu = QMenu()
        self.status_action = self.menu.addAction("Recall³")
        self.status_action.setEnabled(False)
        self.menu.addAction("Open Recall³", self.front)
        self.menu.addSeparator()
        self.pause_action = self.menu.addAction("Pause", self.s.stop)
        self.resume_action = self.menu.addAction(
            "Resume…", lambda: self.action("resume", None)
        )
        self.forget_action = self.menu.addAction(
            "Forget 10 minutes and pause", self.s.panic
        )
        self.lock_action = self.menu.addAction("Lock archive", self.s.lock)
        self.menu.addSeparator()
        self.menu.addAction("Quit", QApplication.quit)
        self.menu.aboutToShow.connect(self.update_tray)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda reason: self.front() if reason == QSystemTrayIcon.Trigger else None
        )
        if not demo:
            self.update_tray()
            self.tray.show()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1100)
        self.check = None
        self.last_tick = time.clock_gettime(time.CLOCK_BOOTTIME)
        if not demo:
            self.s.broker.start()

    def tick(self):
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        elapsed = now - self.last_tick
        self.last_tick = now
        if self.s.db and not self.s.demo:
            if elapsed > 12:
                self.s.lock()
                return
            if self.check and self.check.done() and self.check.result():
                self.s.lock()
                self.check = None
            if self.check is None or self.check.done():
                self.check = self.bridge.pool.submit(locked)
            if self.s.resume and time.time() > self.s.resume:
                self.s.resume = 0
                try:
                    self.s.start()
                except Exception:
                    self.s.state = "Resume manually"
        self.update_tray()

    def update_tray(self):
        cap = self.s.cap
        active = bool(cap and cap.alive)
        unlocked = self.s.db is not None
        status = self.s.state if unlocked else "Locked"
        if self.s.demo:
            status = "Sample archive"
        if self.tray_state == (active, unlocked, status):
            return
        self.tray_state = (active, unlocked, status)
        label = "Recall³ · " + status
        self.status_action.setText(label)
        self.tray.setToolTip(label)
        self.tray.setIcon(self.recording_icon if active else self.windowIcon())
        self.pause_action.setEnabled(active)
        self.resume_action.setEnabled(unlocked and not active and not self.s.demo)
        self.forget_action.setEnabled(unlocked)
        self.lock_action.setEnabled(unlocked)

    def front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def action(self, k, a):
        if k == "copy":
            QApplication.clipboard().setText(a["text"])
            return
        if k == "copyImage":
            from .store import binary

            QApplication.clipboard().setImage(
                QImage.fromData(binary(image_data(a["data"]), "PNG"))
            )
            return
        if k == "editImage":
            import tempfile

            with tempfile.NamedTemporaryFile(
                dir=os.environ["XDG_RUNTIME_DIR"], suffix=".png", delete=False
            ) as f:
                image_data(a["data"]).save(f, "PNG")
            QDesktopServices.openUrl(QUrl.fromLocalFile(f.name))
            QTimer.singleShot(300000, lambda: Path(f.name).unlink(missing_ok=True))
            return
        if k == "open":
            if safeurl(a["url"]):
                QDesktopServices.openUrl(QUrl(a["url"]))
            return
        if k == "mail":
            import urllib.parse

            QDesktopServices.openUrl(
                QUrl("mailto:?body=" + urllib.parse.quote(a["text"][:2000]))
            )
            return
        if k == "quit":
            QApplication.quit()
            return
        if k == "hide":
            self.hide()
            return
        if k in ("show", "resume", "now"):
            self.front()
        if k == "locked":
            self.update_tray()
            self.view.reload()
            return
        if k == "refresh":
            self.update_tray()
        self.bridge.event.emit(k, json.dumps(a))

    def closeEvent(self, e):
        if self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore()
            self.hide()
        else:
            QApplication.quit()


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    demo = "--demo" in sys.argv
    background = "--background" in sys.argv and not demo
    if not demo:
        lock = open(str(socket_path()) + ".lock", "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not background:
                request(dict(op="show"))
            return
    app = QApplication(sys.argv)
    app.setApplicationName("recall3")
    app.setApplicationDisplayName("Recall³")
    app.setDesktopFileName(DESKTOP_ID)
    app.setWindowIcon(QIcon.fromTheme(DESKTOP_ID, QIcon(str(UI / "mark.svg"))))
    app.setQuitOnLastWindowClosed(demo)
    w = Window(demo)
    if not background:
        w.show()
    if "--preview" in sys.argv and demo:

        def save():
            w.view.grab().save(sys.argv[sys.argv.index("--preview") + 1])
            app.quit()

        QTimer.singleShot(3200, save)
    app.exec()
    if w.s.db:
        w.s.lock()
    w.bridge.pool.shutdown(False, cancel_futures=True)
    w.page.deleteLater()


if __name__ == "__main__":
    main()
