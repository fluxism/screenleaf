#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'sleep .4; rm -rf "$tmp" || true' EXIT
export HOME="$tmp" XDG_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache"
unset DISPLAY WAYLAND_DISPLAY SESSION_MANAGER
dbus-run-session -- bash -eu <<'EOS'
export AT_SPI_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"
registry=/usr/lib/at-spi2-registryd
if [[ ! -x "$registry" ]]; then registry=/usr/libexec/at-spi2-registryd; fi
"$registry" >"$HOME/atlog" 2>&1 &
export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1
export PIPEWIRE_RUNTIME_DIR="$HOME"
pipewire >"$HOME/pwlog" 2>&1 &
pw=$!
wireplumber >"$HOME/wplog" 2>&1 &
wp=$!
kwin_wayland --virtual --output-count 2 --no-lockscreen --no-global-shortcuts --no-kactivities --socket screenleaf-test >"$HOME/log" 2>&1 &
kwin=$!
trap 'kill $kwin $pw $wp || true; tail -10 "$HOME/log"' EXIT
export WAYLAND_DISPLAY=screenleaf-test
dbus-update-activation-environment AT_SPI_BUS_ADDRESS WAYLAND_DISPLAY XDG_RUNTIME_DIR QT_LINUX_ACCESSIBILITY_ALWAYS_ON PIPEWIRE_RUNTIME_DIR
sleep 1
.venv/bin/python - <<'PY'
from screenleaf_app import capture, service
from screenleaf_app.store import *
import subprocess
assert os.environ["WAYLAND_DISPLAY"]=="screenleaf-test" and os.environ["HOME"].startswith("/tmp/")
capture.locked=lambda:False
store=Store(Path.home()/'a.db','synthetic demo',True)
store.configure({'screens':True,'interval':2,'captureAll':bool(os.getenv("MULTI"))})
cap=capture.Capture(store,print)
initial=cap.open
def showprops(data):
 print("portal data",data["streams"]);initial(data)
cap.open=showprops
cap.start()
p=subprocess.Popen(['.venv/bin/python','-c',"from PySide6.QtWidgets import *;a=QApplication([]);w=QLabel('Synthetic');w.setStyleSheet('font-size: 36px;');w.resize(700,400);t=__import__('PySide6.QtCore',fromlist=['QTimer']).QTimer();t.timeout.connect(lambda:w.setText('Synthetic test %d'%__import__('time').time()));t.start(500);w.setWindowTitle('Synthetic test');w.show();a.exec()"])
time.sleep(4)
import gi
gi.require_version("Atspi","2.0")
from gi.repository import Atspi
targets={}
def check(node,l=0):
 if l>8:return
 try:
  if node.get_name() in ("Synthetic test","Share","Virtual-0","Virtual-1") and node.get_role_name() in ("check box","button"):targets[node.get_name()]=node
  for i in range(node.get_child_count()):check(node.get_child_at_index(i),l+1)
 except Exception as e:print(str(e)[:60])
check(Atspi.get_desktop(0))
for n in (["Virtual-0","Virtual-1","Share"] if os.getenv("MULTI") else ["Synthetic test","Share"]):
 a=targets[n].get_action_iface()
 print(n,[a.get_action_name(i) for i in range(a.get_n_actions())])
 a.do_action(0)
 time.sleep(.45)
time.sleep(6)
print(cap.context,cap.state,store.rows('select app,title,text from moments'))
# Saving settings stops capture, then Qt keeps dispatching GLib events.
# A private bus disconnect must not call _exit(1) during that dispatch.
s=service.Service(lambda *_:None)
s.db=store
s.cap=cap
s.perform("config",dict(password="synthetic demo",config=dict(days=14)))
ctx=capture.GLib.MainContext.default()
for _ in range(50):
 ctx.iteration(False)
 time.sleep(.01)
p.terminate()
assert s.status()["config"]["days"]==14 and not s.status()["capturing"]
assert not cap.thread.is_alive()
assert store.rows("select app from moments where text like '%Synthetic%'") and not cap.context
PY
EOS
