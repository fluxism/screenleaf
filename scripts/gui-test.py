"""Headless smoke test. Tests the actual QWebChannel using only the demo profile."""

import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tmp = tempfile.TemporaryDirectory()
os.environ["SCREENLEAF_HOME"] = tmp.name
sys.argv.append("--demo")

from screenleaf_app.app import QApplication, Window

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
    if os.getenv("SCREENLEAF_SCREENSHOTS"):
        for _ in range(40):
            app.processEvents()
            time.sleep(.015)
        w.view.grab().save(os.path.join(os.environ["SCREENLEAF_SCREENSHOTS"], name + ".png"))


def click(selector):
    js(f"document.querySelector({selector!r}).click()")


def check_help(selector):
    assert js(f"""all({selector!r}).every(control => {{
        const tip = document.getElementById(control.getAttribute('aria-describedby'));
        return tip?.role === 'tooltip' && tip.textContent.trim().length > 0;
    }})""")


wait("document.querySelectorAll('.card').length===12")
snap("home")
# Simulate the first capture without invoking KDE or changing any browser.
js("""S = {...S, demo:false, capturing:true, total:0, indexed:0,
           state:'Unverified browser'}; rows = []; state(); draw()""")
wait("document.querySelector('#firstMoment [data-act=browserHelp]')")
assert not js("Boolean(document.querySelector('[data-act=start]'))")
snap("blocked")
click("#state [data-act=browserHelp]")
wait("dlg.open && document.querySelector('#browser').value==='chrome'")
snap("browser")
click("[data-act=close]")
js("S.browserConnected = true; S.windowStream = true; state()")
wait("document.querySelector('#firstMoment').innerText.includes('minimized')")
js("S.state = 'Screenleaf visible'; state()")
wait("document.querySelector('#firstMoment [data-act=hide]')")
js("S.state = 'Paused'; S.capturing = false; state()")
wait("document.querySelector('#firstMoment [data-act=start]')")
click("#firstMoment [data-act=start]")
wait("dlg.open && dlg.innerText.includes('Capture all displays?')")
snap("capture-all")
click("[data-act=close]")
js("refresh()")
wait("document.querySelectorAll('.card').length===12")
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
        check_help("#view input, #view textarea, #view select, #view button")
        with patch("screenleaf_app.app.QDesktopServices") as desktop:
            click("[data-act=logs]")
            desktop.openUrl.assert_called_once()
            assert desktop.openUrl.call_args.args[0].toLocalFile() == str(Path(tmp.name) / "logs")
        assert js("document.querySelector('#captureAll').checked")
        click("[data-help=captureAll]")
        wait("$('#help-captureAll').matches(':popover-open')")
        assert js("$('#captureAll').checked")
        click("[data-help=captureAll]")
        assert js("!$(':popover-open') && $('#captureAll').checked")
        js("$('[data-help=daily]').focus()")
        wait("$('#help-daily').matches(':popover-open')")
        assert js("$('#help-daily').textContent.includes('0')")
        js("$('#daily').focus()")
        assert js("!$(':popover-open')")
        js("$('main').scrollTop = 0")
        click("[data-act=testConnection]")
        wait("$('#connectionStatus').innerText.includes('Exit the demo')")
        assert js("!document.querySelector('[data-act=testConnection]').disabled")
        js("$('#apiKey').dispatchEvent(new Event('input', {bubbles: true}))")
        assert js("$('#connectionStatus').innerText === ''")
        snap("settings")
        assert js("!$('#startupMode')")
        js("S.demo = false; S.startupMode = 'wallet'; S.startAtLogin = true; settings()")
        assert js("$('#startupMode').value === 'wallet' && $('#startAtLogin').checked")
        check_help("#startupMode, #startAtLogin")
        js("S.demo = true; settings()")
    if name == "Agents":
        check_help("#view input")
        assert js("$('#hours').value === '24' && $('#minutes').value === '15'")
        # Only the temporary demo archive is open. No MCP socket is running.
        js("S.demo = false; $('#hours').value = ''; $('#minutes').value = '0'")
        click("[data-act=grant]")
        wait("$('#toast').innerText.includes('positive number')")
        assert w.s.broker.grant is None
        w.s.broker.permit(hours=0, minutes=0)
        js("$('#toast').textContent = ''; refresh()")
        wait("$('#grantStatus').innerText.includes('No expiry')")
        assert js("$('#grantStatus').innerText.includes('All prior history')")
        snap("grant")
        click("[data-act=revoke]")
        wait("$('#grantStatus').innerText.includes('Access closed')")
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
