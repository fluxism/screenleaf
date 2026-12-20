#!/usr/bin/env python3
"""Install the native bridge for a browser extension after explicit selection."""

import argparse
import hashlib
import json
import os
import pathlib
import re

p = argparse.ArgumentParser()
p.add_argument("browser", choices=["firefox", "chrome", "chromium", "brave"])
p.add_argument("id", nargs="?", help="Override the bundled unpacked extension ID")
a = p.parse_args()
home = pathlib.Path.home()
root = pathlib.Path(__file__).resolve().parents[1]
doc = dict(
    name="org.screenleaf.browser",
    description="Local Screenleaf filter",
    path=str(root / "scripts/native-browser"),
    type="stdio",
)
if a.browser == "firefox":
    folder = home / ".mozilla/native-messaging-hosts"
    doc["allowed_extensions"] = ["screenleaf@local.invalid"]
else:
    if a.id is None:
        # Chromium's GenerateIdForPath for an unpacked, keyless Linux extension.
        extension = (root / "browser/chromium").resolve(strict=True)
        digest = hashlib.sha256(os.fsencode(extension)).hexdigest()[:32]
        a.id = digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
        print(f"Load unpacked: {extension} (ID {a.id})")
    if not re.fullmatch("[a-p]{32}", a.id):
        p.error("Provide the ID assigned by chrome://extensions")
    folder = (
        pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        / dict(
            chrome="google-chrome",
            chromium="chromium",
            brave="BraveSoftware/Brave-Browser",
        )[a.browser]
        / "NativeMessagingHosts"
    )
    doc["allowed_origins"] = ["chrome-extension://" + a.id + "/"]
folder.mkdir(parents=True, exist_ok=True)
target = folder / "org.screenleaf.browser.json"
target.write_text(json.dumps(doc, indent=2))
print(target)
