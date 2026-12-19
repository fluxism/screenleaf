"""Headless smoke test. Tests the actual QWebChannel using only the demo profile."""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tmp = tempfile.TemporaryDirectory()
os.environ["RECALL_HOME"] = tmp.name
sys.argv.append("--demo")

from recall.app import QApplication, Window

app = QApplication(sys.argv)
w = Window(True)
w.show()


def js(cmd):
    result = []
    w.page.runJavaScript(cmd, result.append)
    while not result:
        app.processEvents()
        time.sleep(0.01)
    return result[0]


def wait(test):
    print(test, flush=True)
    for i in range(60):
        if js("Boolean(" + test + ")"):
            return
        app.processEvents()
        time.sleep(0.09)
    print(js("document.body.innerText.slice(-600)"))
    raise AssertionError(test)


def snap(name):
    if os.getenv("R3_SCREENSHOTS"):
        for _ in range(40):
            app.processEvents()
            time.sleep(.015)
        w.view.grab().save(os.path.join(os.environ["R3_SCREENSHOTS"], name + ".png"))


def click(selector):
    js(f"document.querySelector({selector!r}).click()")


wait("document.querySelectorAll('.card').length===12")
snap("home")
click(".card")
wait("document.querySelector('canvas')?.width===1120")
snap("inspect")
click("[data-act=close]")
js("filter('has:qr')")
wait("rows.length===1 && rows[0].app==='WhatsApp'")
js("filter('')")
wait("rows.length===12")
js("actions.pick(11);actions.pick(12);actions.compare()")
wait("dlg.open && dlg.innerText.includes('What changed')")
js("dismiss();actions.none()")
for name, selector in [
    ("Timeline", ".strip"),
    ("Projects", ".cards"),
    ("Insights", ".text"),
    ("Workflows", ".section"),
    ("Settings", "#level"),
    ("Privacy", "#exact"),
    ("Agents", "#scope"),
    ("Ask AI", "#question"),
]:
    click('[data-v="' + name + '"].nav')
    wait("document.querySelector(" + repr(selector) + ")")
    if name == "Settings":
        snap("settings")
js("actions.suggest('what was I working on Tuesday?');actions.send()")
wait("chat.length===1 && chat[0].a.includes('Atlas')")
snap("answer")
js("actions.lock()")
wait("document.querySelector('#level')")
snap("setup")
assert js("document.querySelector('#level').value") == "1"
print("PASS · navigation, inspector, QR filter, compare, day question, lock & setup")
w.hide()
w.page.deleteLater()
app.processEvents()
