"""Local desktop diagnostics. Never log request payloads, error text or frame data."""

import faulthandler
import logging
import os
import sys
import threading
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .store import ROOT

DIRECTORY = ROOT / "logs"
LIMIT = 1024 * 1024
log = logging.getLogger("screenleaf.desktop")
log.propagate = False
log.addHandler(logging.NullHandler())


def failure(stage, exc):
    # Exception messages, source lines and local variables may contain archive data.
    frames = " > ".join(
        f"{Path(frame.f_code.co_filename).name}:{line}:{frame.f_code.co_name}"
        for frame, line in traceback.walk_tb(exc.__traceback__)
    )
    log.error("%s failed: %s | %s", stage, type(exc).__name__, frames)


def _hooks():
    main, worker, unraisable = sys.excepthook, threading.excepthook, sys.unraisablehook

    def uncaught(kind, exc, tb):
        failure("uncaught", exc)
        main(kind, exc, tb)

    def thread_error(args):
        failure("worker", args.exc_value)
        worker(args)

    def callback_error(args):
        if args.exc_value is not None:
            failure("callback", args.exc_value)
        unraisable(args)

    sys.excepthook = uncaught
    threading.excepthook = thread_error
    sys.unraisablehook = callback_error


def _private(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW, 0o600)


class DebugLog(RotatingFileHandler):
    def _open(self):
        return open(self.baseFilename, "a", encoding="utf-8", opener=_private)


def start(demo=False):
    """Called once by the desktop process. Logging must not prevent startup."""
    prefix = "demo-" if demo else ""
    try:
        DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
        handler = DebugLog(
            DIRECTORY / f"{prefix}debug.log", maxBytes=LIMIT, backupCount=2
        )
    except OSError:
        print("Screenleaf cannot open its debug log.", file=sys.stderr)
        return
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(process)d/%(thread)d %(levelname)s %(message)s"
        )
    )
    log.addHandler(handler)
    log.setLevel(logging.DEBUG)
    _hooks()
    log.info("desktop starting python=%s", sys.version.split()[0])
    # faulthandler keeps the file descriptor. Only rotate between launches.
    path = DIRECTORY / f"{prefix}crash.log"
    try:
        if path.exists() and path.stat().st_size >= LIMIT:
            path.replace(path.with_suffix(".log.1"))
        # Keep the signal-safe descriptor open for the process lifetime.
        global _crash_stream
        _crash_stream = open(path, "ab", buffering=0, opener=_private)
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        _crash_stream.write(f"\nSession {stamp} pid={os.getpid()}\n".encode())
        options = {"c_stack": False} if sys.version_info >= (3, 14) else {}
        faulthandler.enable(file=_crash_stream, all_threads=True, **options)
    except (OSError, RuntimeError) as exc:
        failure("fatal signal logging", exc)
