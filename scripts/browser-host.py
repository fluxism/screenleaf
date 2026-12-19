#!/usr/bin/env python3
"""Install the native bridge for a browser extension after explicit selection."""

import argparse
import json
import pathlib
import re

p = argparse.ArgumentParser()
p.add_argument("browser", choices=["firefox", "chrome", "chromium", "brave"])
p.add_argument("id", nargs="?")
a = p.parse_args()
home = pathlib.Path.home()
doc = dict(
    name="org.recall3.browser",
    description="Local Recall³ filter",
    path=str(pathlib.Path(__file__).resolve().parents[1] / "recall3"),
    type="stdio",
)
if a.browser == "firefox":
    folder = home / ".mozilla/native-messaging-hosts"
    doc["allowed_extensions"] = ["recall3@local.invalid"]
else:
    if not re.fullmatch("[a-p]{32}", a.id or ""):
        p.error("Provide the ID assigned by chrome://extensions")
    folder = (
        home
        / ".config"
        / dict(
            chrome="google-chrome",
            chromium="chromium",
            brave="BraveSoftware/Brave-Browser",
        )[a.browser]
        / "NativeMessagingHosts"
    )
    doc["allowed_origins"] = ["chrome-extension://" + a.id + "/"]
folder.mkdir(parents=True, exist_ok=True)
target = folder / "org.recall3.browser.json"
doc["path"] = str(
    pathlib.Path(__file__).resolve().parents[1] / "scripts" / "native-browser"
)
target.write_text(json.dumps(doc, indent=2))
print(target)
