"""Hybrid retrieval and deterministic analysis. No network access."""

import difflib
import os
import re
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import ImageOps
from rapidfuzz.fuzz import partial_ratio
from rapidfuzz.fuzz import ratio as similarity
from rapidfuzz.process import extractOne

from .store import FIELDS, index_text

MODELS = Path(os.getenv("SCREENLEAF_MODELS", Path.home() / ".local/share/screenleaf/models"))


def models_ready():
    return all(
        (MODELS / p).is_file()
        for p in ["text.json", "text.onnx", "vision.onnx", "clip.onnx", "clip.json"]
    )


@lru_cache(maxsize=3)
def model(kind):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    engine = ort.InferenceSession(
        str(MODELS / (kind + ".onnx")), options, providers=["CPUExecutionProvider"]
    )
    tok = None
    if kind != "vision":
        tok = Tokenizer.from_file(str(MODELS / (kind + ".json")))
        tok.enable_truncation(max_length=77 if kind == "clip" else 256)
        tok.no_padding()
    return engine, tok


def unit(v):
    return v / max(np.linalg.norm(v), 1e-8)


def encode(kind, value):
    eng, tok = model(kind)
    if tok:
        ids = np.array([tok.encode(value).ids], dtype=np.int64)
        feed = dict(input_ids=ids)
        if kind == "text":
            feed.update(
                attention_mask=np.ones_like(ids), token_type_ids=np.zeros_like(ids)
            )
    else:
        pixels = (
            np.asarray(ImageOps.pad(value.convert("RGB"), (224, 224)), dtype=np.float32)
            / 255
        )
        norm = (pixels - [0.48145466, 0.4578275, 0.40821073]) / [
            0.26862954,
            0.26130258,
            0.27577711,
        ]
        feed = dict(pixel_values=norm.transpose(2, 0, 1)[None].astype("float32"))
    emb = eng.run(None, feed)[0][0]
    return unit(emb.mean(0) if emb.ndim == 2 else emb)


def embed(db, id):
    r = db.one(id, ",grid")
    vis = encode("vision", db.image(id)) if r["grid"] else np.zeros(512)
    data = (
        np.concatenate((encode("text", index_text(r)), vis)).astype("float16").tobytes()
    )
    db.edit(id, vectors=data)


def midnight(d):
    return datetime.combine(d, datetime.min.time()).timestamp()


def parse(q):
    today = date.today()
    start = 0
    stop = time.time() + 1
    filters = {}

    def take(m):
        nonlocal start, stop
        k, v = m[1], m[2].strip('"')
        if k == "after":
            start = midnight(date.fromisoformat(v))
        elif k == "before":
            stop = midnight(date.fromisoformat(v))
        elif k == "last":
            match = re.fullmatch(r"(\d+)([hdw])", v)
            if match:
                start = (
                    time.time()
                    - int(match[1]) * {"h": 3600, "d": 86400, "w": 604800}[match[2]]
                )
            elif v == "week":
                return " last week "
            else:
                raise ValueError("Try last:2w or last:24h")
        else:
            filters[{"site": "url", "has": "tags", "color": "tags"}.get(k, k)] = v
        return " "

    q = re.sub(
        r'\b(app|site|has|color|project|monitor|desktop|activity|before|after|last):("[^"]*"|\S+)',
        take,
        q.lower(),
    )
    m = re.search(
        r"\b(today|yesterday|last week|this week|last month|(?:last )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d{4}-\d{2}-\d{2})\b",
        q,
    )
    if m:
        day = m[0]
        span = 1
        if day in ("today", "yesterday"):
            d = today - timedelta(days=day == "yesterday")
        elif "week" in day:
            d = today - timedelta(days=today.weekday() + 7 * (day == "last week"))
            span = 7
        elif day == "last month":
            e = today.replace(day=1)
            d = (e - timedelta(days=1)).replace(day=1)
            span = (e - d).days
        elif day.endswith("day"):
            n = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(
                day.split()[-1][:3]
            )
            d = today - timedelta(
                days=(today.weekday() - n) % 7 or (7 if day.startswith("last ") else 0)
            )
        else:
            d = date.fromisoformat(day)
        start = max(start, midnight(d))
        stop = min(stop, midnight(d + timedelta(days=span)))
        q = q.replace(day, " ")
    if re.search(r"\bqr\b", q):
        filters["tags"] = "qr"
    return q.strip(), start, stop, filters


STOP = set(
    "a an about ago am and any at be before can code did do doing few find for from give had have how i in is it last look me my of on or please quote saw screen screenshot show some summarize summary tasks that the there this time to was weeks were what when where which with work worked working yesterday you project projects during list went been up".split()
)


def search(db, query="", limit=100, semantic=True, picture=None, scope=None):
    q, lo, hi, filters = parse(query)
    if scope:
        lo = max(lo, scope["since"])
        hi = min(hi, scope["until"])
    where = ["end>=?", "ts<?"]
    args = [lo, hi]
    if scope:
        where += ["ts>=?", "end<?"]
        args += [lo, hi]
        if scope.get("project"):
            where.append("project=? collate nocase")
            args.append(scope["project"])
    for key, v in filters.items():
        where.append(f"instr(lower({key}),?)>0")
        args.append(v)
    condition = " and ".join(where)
    phrase = re.search(r"""["“‘']([^"”’']+)["”’']""", q)
    tokens = list(
        dict.fromkeys(
            w for w in re.findall(r"[\w]+", q) if w not in STOP and len(w) > 1
        )
    )[:20]
    needle = phrase[1] if phrase else " ".join(tokens)
    scored = {}

    def boost(id, score, why):
        old = scored.get(id, (0, []))
        scored[id] = (old[0] + score, old[1] + [why])

    if needle and picture is None:
        terms = (
            " OR ".join('"' + w + '"' for w in tokens)
            or '"' + needle.replace('"', '""') + '"'
        )
        for table, terms_ in [
            ("words", terms),
            (
                "tris",
                " OR ".join(
                    '"' + w + '"'
                    for w in sorted(set(re.findall("[a-z0-9]{3}", needle)))[:24]
                ),
            ),
        ]:
            if not terms_:
                continue
            rows = db.rows(
                f"select id,body from {table} join moments on id={table}.rowid where {table} match ? and {condition} order by rank limit 600",
                [terms_, *args],
            )
            for i, r in enumerate(rows):
                body = " ".join(r["body"].lower().split())
                ratio = (
                    partial_ratio(needle, body[:12000]) / 100
                    if len(needle) < 160
                    else 0
                )
                cover = sum(w in body for w in tokens) / max(1, len(tokens))
                # Match each clue separately. OCR errors often occur in one word
                # while the remaining clues appear several lines away.
                pieces = re.findall(r"[\w]+", body[:12000])

                def clue(w):
                    if w in pieces:
                        return 1.0
                    if len(w) < 4:
                        return 0.0
                    best = extractOne(w, pieces, scorer=similarity, score_cutoff=72)
                    return (best[1] / 100) ** 2 if best else 0.0

                fuzzy = sum(clue(w) for w in tokens) / max(1, len(tokens))
                if not cover and ratio < 0.65 and fuzzy < 0.5:
                    continue
                if r["id"] not in scored:
                    exact = needle in body
                    boost(
                        r["id"],
                        (2 if exact else 0)
                        + cover
                        + ratio * 0.5
                        + fuzzy * 3
                        + 0.1 / (1 + i),
                        "Exact phrase"
                        if exact
                        else ("Fuzzy text" if fuzzy > cover + 0.05 else "Text"),
                    )
    if semantic and (needle or picture is not None) and models_ready():
        vecs = db.rows(
            "select id,vectors from moments where vectors is not null and " + condition,
            args,
        )
        if vecs:
            visual = (
                encode("vision", picture) if picture is not None else encode("clip", q)
            )
            text = encode("text", q) if picture is None else None
            mat = (
                np.frombuffer(b"".join(r["vectors"] for r in vecs), dtype=np.float16)
                .reshape(-1, 896)
                .astype("float32")
            )
            vs = mat[:, 384:] @ visual
            ts = mat[:, :384] @ text if text is not None else np.zeros(len(mat))
            for j in np.argsort(-np.maximum(vs, ts))[: max(limit, 40)]:
                if vs[j] > (0.24 if picture is None else 0.3):
                    boost(vecs[j]["id"], float(vs[j]) * 1.8, "Visual")
                if ts[j] > 0.24:
                    boost(vecs[j]["id"], float(ts[j]) * 1.7, "Related")
    if not scored and (not needle or "tags" in filters) and picture is None:
        rows = db.rows(
            f"select {FIELDS} from moments where {condition} order by ts desc limit ?",
            args + [limit],
        )
        for r in rows:
            r["why"] = "Timeline"
        return rows
    results = []
    for id in sorted(scored, key=lambda k: -scored[k][0])[:limit]:
        try:
            r = db.one(id)
        except ValueError:
            continue
        r["why"] = " · ".join(scored[id][1])
        r["score"] = round(scored[id][0], 3)
        results.append(r)
    return results


def stamp(r):
    return datetime.fromtimestamp(r["ts"]).strftime("%a %d %b %H:%M")


def brief(rows):
    groups = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["ts"]):
        groups[r["project"] or r["app"]].append(r)
    result = []
    for name, items in groups.items():
        intervals = []
        seen = set()
        lines = []
        for r in items:
            if intervals and r["ts"] - intervals[-1][1] < 90:
                intervals[-1][1] = max(intervals[-1][1], r["end"])
            else:
                intervals.append([r["ts"], r["end"]])
            title = (r["note"] or r["visual"] or r["title"] or r["text"])[:140]
            if title not in seen:
                lines.append(f"{stamp(r)}  {title} [#{r['id']}]")
                seen.add(title)
        minutes = int(sum(b - a for a, b in intervals) / 60)
        result.append(
            f"{name} · {len(intervals)} intervals · ~{minutes} min observed\n"
            + "\n".join(lines[:8])
        )
    return "\n\n".join(result) or "No evidence in this time range."


def compare(a, b):
    return (
        "\n".join(
            difflib.unified_diff(
                a["text"].splitlines(),
                b["text"].splitlines(),
                fromfile=stamp(a),
                tofile=stamp(b),
                lineterm="",
            )
        )
        or "No OCR change."
    )


def recover(rows):
    lines = []
    for r in sorted(rows, key=lambda r: r["ts"]):
        nxt = r["text"].splitlines()
        if not nxt:
            continue
        overlap = max(
            [
                i
                for i in range(1, min(len(lines), len(nxt)) + 1)
                if lines[-i:] == nxt[:i]
            ]
            or [0]
        )
        if not overlap and lines:
            lines.append(f"[… uncertain overlap · #{r['id']} …]")
        lines.extend(nxt[overlap:])
    return "\n".join(lines)


def workflows(rows):
    visits = []
    for r in sorted(rows, key=lambda r: r["ts"]):
        if not visits or visits[-1]["app"] != r["app"]:
            visits.append(r)
    chains = defaultdict(list)
    for a, b, c in zip(visits, visits[1:], visits[2:]):
        if c["ts"] - a["end"] < 1800:
            chains[(a["app"], b["app"], c["app"])].append([a, b, c])
    return [
        {
            "name": " → ".join(k),
            "count": len(v),
            "examples": [[r["id"] for r in group] for group in v[:6]],
            "steps": [
                f"Review {r['app']} — {r['action'] or r['title']}" for r in v[-1]
            ],
        }
        for k, v in chains.items()
        if len(v) > 1
    ]
