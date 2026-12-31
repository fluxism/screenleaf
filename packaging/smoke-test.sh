#!/usr/bin/env bash
# Run as a login user after setup. Uses only invented moments and no capture.
set -euo pipefail
cd "$(dirname "$0")/.."
python="${SCREENLEAF_VENV:-$PWD/.venv}/bin/python"
if [[ $PWD == /opt/screenleaf ]]; then
    python="${XDG_DATA_HOME:-$HOME/.local/share}/screenleaf/venv/bin/python"
fi
export PYTHONNOUSERSITE=1
"$python" - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtGui import QImageReader
from screenleaf_app.activity import Atspi
from screenleaf_app.capture import Gst
from screenleaf_app.demo import demo
from screenleaf_app.privacy import ocr
from screenleaf_app.search import search
from screenleaf_app.store import Store

assert Atspi and b"svg" in QImageReader.supportedImageFormats()
Gst.init(None)
Gst.parse_launch("pipewiresrc keepalive-time=1500 always-copy=true ! videoconvert ! appsink")
with TemporaryDirectory() as folder:
    path = Path(folder) / "sample.db"
    db = demo(path)
    assert len(search(db, "project:Atlas app:Konsole")) == 2
    assert ocr(db.image(12), "eng")
    assert db.remove([1, 2]) == 2
    db.close()
    db = Store(path, "example archive")
    assert len(search(db)) == 10
    db.close()
print("Passed SVG, AT-SPI, GStreamer, OCR, search and encrypted archive checks")
PY
