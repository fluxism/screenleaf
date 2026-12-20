"""Repeatable synthetic comparison. No live screen data or cloud API calls."""

import hashlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import ImageChops, ImageDraw

from screenleaf_app.demo import render, samples
from screenleaf_app.search import embed, models_ready, search
from screenleaf_app.store import Store, binary


def frames(kind):
    im = render(samples[7])
    for i in range(32):
        frame = im.copy()
        if kind == "scroll":
            frame = ImageChops.offset(frame, 0, i * 23)
        else:
            ImageDraw.Draw(frame).text(
                (620, 390), f"probe {i:03d} iteration    ", fill="black", font_size=22
            )
        yield frame


def trial(kind):
    data = list(frames(kind))
    print(kind, "32 frames, 1120x650")
    for t in (128, 256, 512, 1120):
        now = time.perf_counter()
        seen = {}
        for im in data:
            for x in range(0, im.width, t):
                for y in range(0, im.height, t):
                    a = im.crop((x, y, min(x + t, im.width), min(y + t, im.height)))
                    k = hashlib.blake2b(a.tobytes()).digest()
                    if k not in seen:
                        seen[k] = len(binary(a, lossless=True, method=2))
        print(
            t,
            round(sum(seen.values()) / 1024),
            "KiB",
            round((time.perf_counter() - now) * 1000),
            "ms",
        )
    if subprocess.call(["which", "ffmpeg"], stdout=subprocess.DEVNULL) == 0:
        start = time.perf_counter()
        v = subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-s",
                "1120x650",
                "-pix_fmt",
                "rgb24",
                "-i",
                "-",
                "-c:v",
                "libx264rgb",
                "-crf",
                "0",
                "-g",
                "8",
                "-preset",
                "veryfast",
                "-f",
                "h264",
                "-",
            ],
            input=b"".join(im.tobytes() for im in data),
        )
        print(
            "H264 RGB lossless GOP8",
            round(len(v) / 1024),
            "KiB",
            round((time.perf_counter() - start) * 1000),
            "ms",
        )


def retrieval(db, held=False):
    apps = "Helios Gemini Nova Orbit Lunar Comet Solar Pulse Omega Radar".split()
    objects = "publishing cookbook keyboards recording contracts scheduling browser backups weather tracking".split()
    if held:
        apps = "Atlantic Voyager Quasar Kestrel Cosmic Juniper Redwood Meridian River Lighthouse".split()
        objects = "invoices documents spreadsheets projects proposals repositories dashboards vacations packages deliveries".split()
    queries = []
    for i in range(100):
        a, b = apps[i % 10], objects[i // 10]
        line = f"{a} quarterly planning for {b} review"
        text = (
            line.replace(b, b[:2] + "l" + b[3:] if held else b[:4] + "0" + b[5:])
            if i % 3 == 0
            else line
        )
        id, _ = db.add(
            dict(text=text, app="Kate", title="Notes", ts=time.time() - i * 90),
            render(samples[i % len(samples)]),
        )
        queries.append((id, f"{a} {b}"))
        if models_ready():
            embed(db, id)
    for semantic in (False, True):
        times = []
        hits = 0
        for id, q in queries:
            t = time.perf_counter()
            top = search(db, q, 5, semantic)
            times.append((time.perf_counter() - t) * 1000)
            hits += id in [r["id"] for r in top]
        print(
            "hybrid" if semantic else "lexical",
            hits,
            "/100 top 5",
            round(sorted(times)[94], 2),
            "ms p95",
        )
    times = []
    for id, _ in queries:
        t = time.perf_counter()
        db.image(id)
        times.append((time.perf_counter() - t) * 1000)
    print("reconstruct", round(sorted(times)[94], 2), "ms p95")


if __name__ == "__main__":
    for kind in ["edit", "scroll"]:
        trial(kind)
    for held in (False, True):
        print("Alternate names and typo positions" if held else "Development corpus")
        with tempfile.TemporaryDirectory() as t:
            retrieval(Store(Path(t) / "test.db", "synthetic test", True), held)
