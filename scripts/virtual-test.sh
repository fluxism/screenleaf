#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'sleep .4; rm -rf "$tmp" || true' EXIT
export HOME="$tmp" XDG_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache"
unset DISPLAY WAYLAND_DISPLAY SESSION_MANAGER
dbus-run-session -- bash -eu <<'EOS'
kwin_wayland --virtual --no-lockscreen --no-global-shortcuts --no-kactivities --socket screenleaf-test >"$HOME/log" 2>&1 &
kwin=$!
trap 'kill $kwin || true; tail -10 "$HOME/log"' EXIT
export WAYLAND_DISPLAY=screenleaf-test
dbus-update-activation-environment WAYLAND_DISPLAY XDG_RUNTIME_DIR
sleep 1
.venv/bin/python - <<'PY'
from screenleaf_app import capture
from screenleaf_app.store import *
import subprocess
capture.locked=lambda:False
store=Store(Path.home()/'a.db','synthetic demo',True)
store.configure({'screens':False})
cap=capture.Capture(store,print)
cap.start()
p=subprocess.Popen(['.venv/bin/python','-c',"from PySide6.QtWidgets import *;a=QApplication([]);w=QLabel('Synthetic');w.setWindowTitle('Synthetic test');w.show();a.exec()"])
time.sleep(3)
print(cap.context,cap.state,store.rows('select app,title from moments'))
cap.stop();p.terminate()
assert store.rows('select app from moments') and not cap.context
PY
EOS
