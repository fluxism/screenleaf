"""Explicit, short, local voice search. No audio files by default."""

import json
import os
import shutil
import subprocess
import tempfile

from .search import MODELS


def transcribe(data):
    from vosk import KaldiRecognizer, Model, SetLogLevel

    SetLogLevel(-1)
    m = Model(str(MODELS / "vosk-model-small-en-us-0.15"))
    r = KaldiRecognizer(m, 16000)
    r.AcceptWaveform(data)
    return json.loads(r.FinalResult())["text"]


def listen():
    exe = shutil.which("whisper-cli")
    model = os.environ.get("SCREENLEAF_WHISPER")
    if not (exe and model) and not (MODELS / "vosk-model-small-en-us-0.15").is_dir():
        raise ValueError("Run scripts/models.sh to enable local voice recognition")
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-f",
        "pulse",
        "-i",
        "default",
        "-t",
        "6",
        "-ar",
        "16000",
        "-ac",
        "1",
    ]
    if exe and model:
        with tempfile.TemporaryDirectory(dir=os.environ["XDG_RUNTIME_DIR"]) as td:
            wav = td + "/q.wav"
            subprocess.run(cmd + [wav], check=True, timeout=12)
            return subprocess.run(
                [exe, "-m", model, "-f", wav, "-nt", "-np"],
                capture_output=True,
                text=True,
                timeout=80,
                check=True,
            ).stdout.strip()
    return transcribe(subprocess.check_output(cmd + ["-f", "s16le", "-"], timeout=12))
