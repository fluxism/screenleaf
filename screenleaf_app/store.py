"""An encrypted archive. One transaction owns the moment, its search index and pixels."""

import hashlib
import io
import json
import os
import shutil
import threading
import time
from collections import Counter
from datetime import datetime
from functools import wraps
from pathlib import Path

import sqlcipher3 as sql
from nacl.pwhash import argon2id
from nacl.secret import SecretBox
from nacl.utils import random
from PIL import Image

ROOT = Path(os.getenv("SCREENLEAF_HOME", Path.home() / ".local/share/screenleaf"))
TILE = 256
DEFAULT = dict(
    level=1,
    days=30,
    gib=60,
    interval=4,
    exclude="",
    allow="",
    zones="",
    localOnly="",
    eventsOnly="",
    qrTrust="",
    qrDays=7,
    model="gpt-6.3-astra",
    vision="gpt-5.4-mini",
    endpoint="https://api.openai.com/v1",
    localModel="",
    localVision="",
    atspi=False,
    cloudEmbed=False,
    cloudVision=True,
    daily=60,
    visionGap=120,
    autoExport="",
    language="eng",
    screens=True,
    captureAll=True,
    events=True,
    restore=False,
    costs="0,0",
    idle=300,
    fullPause=False,
    showHome=True,
)


def capture_all(cfg):
    return cfg["captureAll"] and cfg["screens"] and cfg["level"] != 0


def binary(im, fmt="WEBP", **opts):
    f = io.BytesIO()
    im.save(f, fmt, **opts)
    return f.getvalue()


def thumbnail(im, size):
    a = im.copy()
    a.thumbnail(size)
    return binary(a, quality=76)


def vault_key(passphrase, salt):
    return argon2id.kdf(
        32,
        passphrase.encode(),
        salt,
        opslimit=argon2id.OPSLIMIT_INTERACTIVE,
        memlimit=argon2id.MEMLIMIT_INTERACTIVE,
    )


def serialized(fn):
    @wraps(fn)
    def inner(self, *a, **k):
        with self.lock:
            return fn(self, *a, **k)

    return inner


SCHEMA = """
create table if not exists config(k text primary key,v text);
create table if not exists moments(
 id integer primary key autoincrement, ts real, end real, app text, title text, url text,
 monitor text, desktop text, activity text, project text, text text, note text, visual text,
 tags text, boxes text, thumb blob, grid text, fingerprint text, qr blob, vectors blob, action text);
create index if not exists chronological on moments(ts);
create index if not exists device on moments(monitor,ts);
create virtual table if not exists words using fts5(body);
create virtual table if not exists tris using fts5(body,tokenize='trigram');
create table if not exists tiles(hash blob primary key, data blob, refs integer) without rowid;
create table if not exists semantic(id integer primary key,model text,vec blob);
create table if not exists audit(ts real,kind text,amount integer,input integer default 0,output integer default 0);
"""
FIELDS = "id,ts,end,app,title,url,monitor,desktop,activity,project,text,note,visual,tags,action"


def index_text(row):
    return "\n".join(
        str(row.get(k) or "")
        for k in "app title url project text note visual tags action".split()
    )


class Store:
    def __init__(self, path, password, create=False):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not create and not self.path.is_file():
            raise ValueError("Archive missing")
        if create and self.path.exists():
            raise ValueError("Archive already exists")
        if len(password) < 10:
            raise ValueError("Use at least 10 characters")
        self.lock = threading.RLock()
        self.db = sql.connect(str(path), check_same_thread=False)
        self.db.row_factory = sql.Row
        try:
            self.key = password.encode().hex()
            self.db.execute("pragma key='screenleaf" + self.key + "'")
            if not self.db.execute("pragma cipher_version").fetchone():
                raise RuntimeError("SQLCipher required")
            self.db.execute("pragma temp_store=memory")
            self.db.execute("pragma secure_delete=ON")
            if create:
                self.db.execute("pragma auto_vacuum=incremental")
                self.db.executescript(SCHEMA)
                self.put("salt", random(16).hex())
            self.salt = bytes.fromhex(self.get("salt"))
            self.settings = DEFAULT | self.get("settings", {})
        except Exception:
            self.db.close()
            raise ValueError("Could not unlock this archive") from None

    @serialized
    def close(self):
        self.db.close()
        self.key = ""

    @serialized
    def get(self, k, d=None):
        r = self.db.execute("select v from config where k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else d

    @serialized
    def put(self, k, v):
        with self.db:
            self.db.execute(
                "insert or replace into config values(?,?)", (k, json.dumps(v))
            )

    @serialized
    def configure(self, values):
        cfg = self.settings | {k: v for k, v in values.items() if k in DEFAULT}
        for k, low, hi in [
            ("days", 1, 3650),
            ("gib", 1, 10000),
            ("interval", 1, 600),
            ("level", 0, 4),
            ("daily", 0, 10000),
            ("qrDays", 1, 365),
            ("visionGap", 15, 86400),
            ("idle", 10, 86400),
        ]:
            cfg[k] = max(low, min(hi, int(cfg[k])))
        if cfg["level"] == 0:
            cfg.update(events=False, atspi=False, restore=False)
        if cfg["level"] < 4:
            cfg["cloudEmbed"] = False
        self.put("settings", cfg)
        self.settings = cfg

    @serialized
    def rows(self, q, args=()):
        return [dict(r) for r in self.db.execute(q, args)]

    @serialized
    def one(self, id, extra=""):
        r = self.rows(f"select {FIELDS}{extra} from moments where id=?", (int(id),))
        if not r:
            raise ValueError("Moment no longer available")
        return r[0]

    def _index(self, id):
        body = index_text(self.one(id))
        for table in ("words", "tris"):
            self.db.execute(f"delete from {table} where rowid=?", (id,))
            self.db.execute(f"insert into {table}(rowid,body) values(?,?)", (id, body))

    @serialized
    def store_semantic(self, id, model, vec):
        with self.db:
            self.one(id)
            self.db.execute(
                "insert or replace into semantic values(?,?,?)", (id, model, vec)
            )

    @serialized
    def edit(self, id, **values):
        with self.db:
            for k, v in values.items():
                if k not in ("project", "note", "visual", "vectors", "text"):
                    raise ValueError(k)
                self.db.execute(f"update moments set {k}=? where id=?", (v, id))
            if set(values) - {"vectors"}:
                self.db.execute("delete from semantic where id=?", (id,))
                self.db.execute("update moments set vectors=null where id=?", (id,))
                self._index(id)

    def _tiles(self, im, day):
        grid = [im.width, im.height, TILE]
        for y in range(0, im.height, TILE):
            for x in range(0, im.width, TILE):
                tile = im.crop(
                    (x, y, min(im.width, x + TILE), min(im.height, y + TILE))
                )
                h = hashlib.blake2b(
                    day + str(tile.size).encode() + tile.tobytes(),
                    key=self.salt,
                    digest_size=16,
                ).digest()
                if not self.db.execute(
                    "update tiles set refs=refs+1 where hash=?", (h,)
                ).rowcount:
                    self.db.execute(
                        "insert into tiles values(?,?,1)",
                        (h, binary(tile, lossless=True, method=2)),
                    )
                grid.append(h.hex())
        return json.dumps(grid)

    @serialized
    def add(self, meta, im=None, boxes=None, protected=None, qrkey=None):
        ts = meta.get("ts", time.time())
        mon = meta.get("monitor", "1")
        keys = "app title url desktop activity project text note visual tags action".split()
        values = [str(meta.get(k, "")) for k in keys]
        if im is not None:
            im = im.convert("RGB")
        fp = hashlib.blake2b(
            (im.tobytes() if im else b"") + json.dumps(values).encode(), digest_size=16
        ).hexdigest()
        day = datetime.fromtimestamp(ts).date().isoformat().encode()
        with self.db:
            last = self.db.execute(
                "select id,end,fingerprint from moments where monitor=? order by ts desc limit 1",
                (mon,),
            ).fetchone()
            if (
                last
                and last[2] == fp
                and 0 <= ts - last[1] <= max(45, self.settings["interval"] * 2)
            ):
                self.db.execute("update moments set end=? where id=?", (ts, last[0]))
                return last[0], False
            grid = self._tiles(im, day) if im else ""
            blob = (
                bytes(SecretBox(qrkey).encrypt(protected))
                if protected and qrkey
                else None
            )
            id = self.db.execute(
                "insert into moments(ts,end,monitor,"
                + ",".join(keys)
                + ",boxes,thumb,grid,fingerprint,qr) values("
                + ",".join(["?"] * 19)
                + ")",
                (
                    ts,
                    ts,
                    mon,
                    *values,
                    json.dumps(boxes or []),
                    thumbnail(im, (520, 310)) if im else None,
                    grid,
                    fp,
                    blob,
                ),
            ).lastrowid
            self._index(id)
        return id, True

    @serialized
    def image(self, id, qrkey=None):
        r = self.db.execute(
            "select grid,qr,ts from moments where id=?", (id,)
        ).fetchone()
        if not r or not r[0]:
            raise ValueError("Activity only")
        if qrkey:
            if not r[1] or time.time() - r[2] > 86400 * self.settings["qrDays"]:
                raise ValueError("No protected original")
            return Image.open(io.BytesIO(SecretBox(qrkey).decrypt(r[1]))).convert("RGB")
        w, h, t, *hashes = json.loads(r[0])
        im = Image.new("RGB", (w, h))
        cols = (w + t - 1) // t
        for n, hexkey in enumerate(hashes):
            data = self.db.execute(
                "select data from tiles where hash=?", (bytes.fromhex(hexkey),)
            ).fetchone()[0]
            im.paste(Image.open(io.BytesIO(data)), (n % cols * t, n // cols * t))
        return im

    @serialized
    def remove(self, ids):
        removed = 0
        with self.db:
            for i in ids:
                row = self.db.execute(
                    "select grid from moments where id=?", (i,)
                ).fetchone()
                if not row:
                    continue
                if row[0]:
                    # A grid can reuse the same tile many times. Only touch its
                    # hashes, never scan the entire archive for unused tiles.
                    for h, count in Counter(json.loads(row[0])[3:]).items():
                        key = bytes.fromhex(h)
                        if not self.db.execute(
                            "delete from tiles where hash=? and refs=?", (key, count)
                        ).rowcount:
                            self.db.execute(
                                "update tiles set refs=refs-? where hash=?", (count, key)
                            )
                self.db.execute("delete from semantic where id=?", (i,))
                for table in ("words", "tris", "moments"):
                    self.db.execute(f"delete from {table} where rowid=?", (i,))
                removed += 1
            if not removed:
                return 0
            # DELETE already removes matches. Let FTS5 merge incrementally
            # instead of rewriting both full indexes for every single delete.
            if not self.db.execute("select 1 from moments limit 1").fetchone():
                for t in ("words", "tris"):
                    self.db.execute(f"insert into {t}({t}) values('optimize')")
        self.db.execute("pragma incremental_vacuum").fetchall()
        return removed

    @serialized
    def prune(self):
        now = time.time()
        with self.db:
            self.db.execute(
                "update moments set qr=null where qr is not null and ts<?",
                (now - 86400 * self.settings["qrDays"],),
            )
            self.db.execute("delete from audit where ts<?", (now - 86400 * 30,))
        ids = self.rows(
            "select id from moments where end<?", (now - 86400 * self.settings["days"],)
        )
        if ids:
            self.remove([r["id"] for r in ids])
        while self.path.stat().st_size > self.settings["gib"] * 2**30:
            ids = self.rows("select id from moments order by ts limit 25")
            if not ids:
                break
            self.remove([r["id"] for r in ids])
        if shutil.disk_usage(self.path).free < 2**30:
            raise RuntimeError("Low disk space. Capture stopped.")

    @serialized
    def audit(self, kind, size=0, inp=0, out=0):
        with self.db:
            self.db.execute(
                "insert into audit values(?,?,?,?,?)",
                (time.time(), kind, size, inp, out),
            )

    @serialized
    def export(self, target):
        # Export a consistent encrypted snapshot, stripped of protected content and settings.
        target = Path(target)
        if target.resolve() == self.path.resolve() or target.suffix != ".screenleaf":
            raise ValueError("Choose a different .screenleaf file")
        import tempfile

        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            tmp = Path(temp) / "copy"
            shutil.copyfile(self.path, tmp)
            c = sql.connect(str(tmp))
            try:
                c.execute("pragma key='screenleaf" + self.key + "'")
                c.executescript(
                    "pragma secure_delete=on;delete from config where k!='salt';delete from audit;update moments set qr=null;vacuum;"
                )
            finally:
                c.close()
            os.replace(tmp, target)
