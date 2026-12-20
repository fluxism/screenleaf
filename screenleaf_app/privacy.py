"""Source rules for filtered capture and local full-display history."""

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import cv2
import numpy as np
from PIL import ImageDraw

from .store import binary

BANNED = re.compile(
    r"keepass|bitwarden|1password|kwallet|password manager|authentication required|polkit|remmina|krdc|anydesk|teamviewer|rustdesk|private browsing|incognito|inprivate|pinentry|screen locker|sign.in request|notification",
    re.I,
)
BROWSER = re.compile(
    "firefox|chrom|brave|vivaldi|opera|librewolf|zen-browser|msedge|falkon", re.I
)
SECRET = re.compile(
    r"(?:\b(?:password|passphrase|private key|otp|one.time (?:password|code)|verification code|recovery phrase|seed phrase|access token|api.?key|bearer)\b|(?:sk-|ghp_|AKIA|xox[baprs]-)[\w-]{8,}|(?:\d[ -]?){13,19}|\b\d{3}-\d{2}-\d{4}\b)",
    re.I,
)


def matches(value, patterns):
    return any(
        p.strip().casefold() in value.casefold()
        for p in re.split(r"[,\n]", patterns)
        if p.strip()
    )


def safeurl(url):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return ""
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def source_limits(cfg):
    return any(cfg[k] for k in ("allow", "exclude", "eventsOnly", "fullPause"))


def eligible(context, cfg, browsers=(), *, whole_display=False):
    # A missing window list must never defeat a user or administrator rule.
    unrestricted = whole_display and not source_limits(cfg)
    if not context or time.time() - context.get("ts", 0) > 2:
        if unrestricted:
            return dict(app="Screen", tags="local-only")
        raise ValueError("Unverified workspace")
    if context.get("unsafe") and not unrestricted:
        raise ValueError("Unverified workspace")
    active = None
    local = bool(context.get("unsafe"))
    events_only = False
    viewer = False
    for w in context.get("windows", []):
        if w.get("hidden") and not context.get("window_stream"):
            continue
        # A project directory named "screenleaf" in a terminal is not the viewer.
        if (
            w["app"].casefold() in ("screenleaf", "org.screenleaf.desktop")
            or w["title"] == "Screenleaf"
        ):
            viewer = True
            if not whole_display:
                continue
            local = True
        label = w["app"] + " " + w["title"]
        if not w["app"] or BANNED.search(label) or SECRET.search(label):
            if not whole_display or (not w["app"] and not unrestricted):
                raise ValueError("Sensitive window")
            local = True
        if cfg["fullPause"] and w.get("full"):
            raise ValueError("Fullscreen")
        url = ""
        if BROWSER.search(w["app"]):
            candidates = [
                b
                for b in browsers
                if b.get("title")
                and (
                    w["title"] == b["title"]
                    or w["title"].startswith(b["title"] + " — ")
                    or w["title"].startswith(b["title"] + " - ")
                )
                and time.time() - b["ts"] < 2
            ]
            if len(candidates) != 1 or not (url := safeurl(candidates[0]["url"])):
                if (
                    not whole_display
                    or cfg["allow"]
                    or cfg["exclude"]
                    or cfg["eventsOnly"]
                ):
                    raise ValueError("Unverified browser")
                local = True
        # Apply source rules to the verified address even if we omit it
        # from the stored metadata.
        label += " " + url
        if SECRET.search(url):
            if not whole_display:
                raise ValueError("Sensitive window")
            local = True
            url = ""
        if matches(label, cfg["exclude"]) or (
            cfg["allow"] and not matches(label, cfg["allow"])
        ):
            raise ValueError("Source rules")
        local |= matches(label, cfg["localOnly"])
        events_only |= matches(label, cfg["eventsOnly"])
        if w["active"]:
            active = dict(
                app=w["app"],
                title=w["title"],
                url=url,
                desktop=context.get("desktop", ""),
                activity=context.get("activity", ""),
                project=w["app"],
                action=context.get("action", ""),
            )
    if viewer and not whole_display:
        raise ValueError("Screenleaf visible")
    if not active:
        if unrestricted:
            return dict(app="Screen", tags="local-only")
        raise ValueError("No eligible focus")
    active["tags"] = " ".join(
        x for x, on in [("local-only", local), ("activity-only", events_only)] if on
    )
    return active


def ocr(im, lang):
    cmd = [
        "tesseract",
        "stdin",
        "stdout",
        "-l",
        lang,
        "--psm",
        "11",
        "-c",
        "tessedit_create_tsv=1",
    ]
    if lang == "eng" and (Path(sys.prefix) / "tessdata/eng.traineddata").is_file():
        cmd += ["--tessdata-dir", str(Path(sys.prefix) / "tessdata")]
    p = subprocess.run(
        cmd,
        input=binary(im, "PPM"),
        capture_output=True,
        timeout=35,
        env={**os.environ, "OMP_THREAD_LIMIT": "2"},
    )
    if p.returncode or not p.stdout.startswith(b"level"):
        raise RuntimeError("OCR failed. Check language data.")
    lines = {}
    for line in p.stdout.decode(errors="replace").splitlines()[1:]:
        parts = line.split("\t", 11)
        if len(parts) != 12 or parts[0] != "5" or not parts[11].strip():
            continue
        x, y, w, h = map(int, parts[6:10])
        lines.setdefault(tuple(parts[1:5]), []).append(
            [x, y, w, h, parts[11], int(float(parts[10]))]
        )
    return list(lines.values())


def blocks(im, lang, cache):
    # Use overlapping bands on tall/large displays. A line belongs to the
    # band containing its centre. Retain only the last clean hashes per output.
    if cache is None or im.height < 1350:
        return ocr(im, lang)
    import hashlib

    updated = {}
    output = []
    for y in range(0, im.height, 900):
        top = max(0, y - 96)
        band = im.crop((0, top, im.width, min(y + 996, im.height)))
        key = hashlib.blake2b(band.tobytes(), digest_size=16).digest()
        lines = cache[key] if key in cache else ocr(band, lang)
        updated[key] = lines
        for words in lines:
            if y <= top + words[0][1] + words[0][3] / 2 < y + 900:
                output.append(
                    [
                        [x, t + top, w, h, text, score]
                        for x, t, w, h, text, score in words
                    ]
                )
    return output, updated


def inspect(im, cfg, cache=None, *, whole_display=False):
    im = im.convert("RGB")
    draw = ImageDraw.Draw(im)
    tags = []
    boxes = []
    text = []
    for line in cfg["zones"].splitlines():
        if not line.strip():
            continue
        x, y, w, h = map(float, line.split(","))
        if min(x, y, w, h) < 0 or x + w > 100 or y + h > 100:
            raise ValueError("Zone requires x,y,width,height in percent")
        draw.rectangle(
            (
                x * im.width / 100,
                y * im.height / 100,
                (x + w) * im.width / 100,
                (y + h) * im.height / 100,
            ),
            fill="#101018",
        )
        tags.append("masked")
    # Never request decoded content from the detector.
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    detector = cv2.QRCodeDetector()
    found, points = detector.detectMulti(gray)
    if not found:
        found, points = detector.detect(gray)
    qr = []
    if found:
        tags.append("qr")
        for points_ in points:
            x, y, w, h = cv2.boundingRect(points_)
            qr.append((x - 12, y - 12, x + w + 12, y + h + 12))
    screened = im.copy()
    for rect in qr:
        ImageDraw.Draw(screened).rectangle(rect, fill="#14141a")
    sensitive = False
    output = blocks(screened, cfg["language"], cache)
    updated = {}
    if isinstance(output, tuple):
        output, updated = output
    for words in output:
        line = " ".join(w[4] for w in words)
        if SECRET.search(line):
            sensitive = True
            continue
        boxes.extend(words)
        text.append(line)
    if sensitive:
        # A value can be several lines away from its label. Keep the entire
        # frame away from providers, even when the matched OCR line is omitted.
        if not whole_display:
            raise ValueError("Sensitive text")
        tags.append("local-only")
    if cache is not None:
        cache.clear()
        if not sensitive:
            cache.update(updated)
    original = binary(im, lossless=True) if qr and cfg["qrTrust"] else None
    hue = cv2.cvtColor(np.asarray(screened.resize((80, 60))), cv2.COLOR_RGB2HSV)
    for name, l, h in [
        ("red", 0, 10),
        ("orange", 11, 20),
        ("yellow", 21, 35),
        ("green", 36, 80),
        ("blue", 81, 124),
        ("purple", 125, 155),
        ("pink", 156, 179),
    ]:
        if (
            (hue[:, :, 0] >= l)
            & (hue[:, :, 0] <= h)
            & (hue[:, :, 1] > 90)
            & (hue[:, :, 2] > 90)
        ).mean() > 0.045:
            tags.append(name)
    if gray.mean() < 100:
        tags.append("dark")
    return (
        screened,
        dict(text="\n".join(text), tags=" ".join(set(tags))),
        boxes,
        original,
    )
