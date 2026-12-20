"""The GUI holds the only database handle. A grant binds to one MCP process."""

import json
import math
import os
import socket
import socketserver
import threading
import time
from pathlib import Path

from .intelligence import b64
from .search import brief, compare, recover, search, workflows
from .store import thumbnail


def socket_path():
    return (
        Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
        / "screenleaf.sock"
    )


def request(payload):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(30)
        s.connect(str(socket_path()))
        s.sendall(json.dumps(payload).encode() + b"\n")
        res = json.loads(s.makefile("rb").readline(8_000_000))
        if "error" in res:
            raise ValueError(res["error"])
        return res["data"]


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        try:
            out = {
                "data": self.server.broker.handle(
                    json.loads(self.rfile.readline(65536))
                )
            }
        except Exception as e:
            out = {"error": str(e) if isinstance(e, ValueError) else "Unavailable"}
        self.wfile.write(json.dumps(out).encode() + b"\n")


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def grant_limit(value):
    # Only explicit zero disables a limit. In particular, False is not a duration.
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("Enter a nonnegative number for each grant limit")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("Enter a nonnegative number for each grant limit")
    return number


def expired(grant):
    return grant["expires"] != 0 and grant["expires"] <= time.time()


class Broker:
    def __init__(self, app):
        self.app = app
        self.grant = None
        self.lock = threading.Lock()

    def start(self):
        path = socket_path()
        path.unlink(missing_ok=True)
        self.server = Server(str(path), Handler)
        os.chmod(path, 0o600)
        self.server.broker = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def permit(self, project="", hours=24, minutes=15, images=False):
        hours, minutes = grant_limit(hours), grant_limit(minutes)
        now = time.time()
        with self.lock:
            self.grant = dict(
                project=project,
                since=0 if hours == 0 else now - 3600 * min(8760, max(0.1, hours)),
                until=now,
                expires=0 if minutes == 0 else now + 60 * min(120, max(1, minutes)),
                images=bool(images),
                session=None,
            )

    def handle(self, p):
        op = p["op"]
        if op == "browser-active":
            return bool(self.app.cap and self.app.cap.alive)
        if op in ("show", "panic", "pause", "askui", "browser", "event"):
            self.app.command(op, p)
            return True
        db = self.app.db
        with self.lock:
            g = self.grant
            if not db or not g or expired(g) or not p.get("session"):
                raise ValueError("Unlock Screenleaf and grant access in Agents")
            if not g["session"]:
                g["session"] = p["session"]
            if g["session"] != p["session"]:
                raise ValueError("Grant belongs to another client")

        def check(id):
            r = db.one(id)
            if (
                r["ts"] < g["since"]
                or r["end"] >= g["until"]
                or (g["project"] and g["project"].casefold() != r["project"].casefold())
            ):
                raise ValueError("Outside grant")
            return r

        if op == "image":
            if not g["images"]:
                raise ValueError("Image access disabled")
            r = check(p["id"])
            out = b64(thumbnail(db.image(r["id"]), (1500, 1000)))
        elif op == "diff":
            out = compare(check(p["a"]), check(p["b"]))[:14000]
        elif op == "moment":
            out = check(p["id"])
        else:
            rows = search(
                db,
                p.get("query", "")[:500],
                min(600, max(1, int(p.get("limit", 20)))),
                scope=g,
            )
            if op == "brief":
                out = brief(rows)[:24000]
            elif op == "recover":
                out = recover(rows)[:16000]
            elif op == "workflows":
                out = workflows(rows)[:12]
            elif op == "search":
                out = []
                for r in rows[:40]:
                    r["text"] = r["text"][:800]
                    r["visual"] = r["visual"][:400]
                    r["note"] = r["note"][:400]
                    out.append(r)
            else:
                raise ValueError("Unknown operation")
        if self.grant is not g or self.app.db is not db or expired(g):
            raise ValueError("Access expired")
        db.audit("agent:" + op)
        return out
