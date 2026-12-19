#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
app="$PWD/recall3"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
conf="${XDG_CONFIG_HOME:-$HOME/.config}"
venv="${RECALL_VENV:-$PWD/.venv}"
if [[ $PWD == /opt/recall3 ]]; then venv="$data/recall3/venv"; fi
if [[ ! -x "$venv/bin/python" ]]; then uv venv --system-site-packages --python /usr/bin/python "$venv"; fi
uv pip install --python "$venv/bin/python" -r requirements.lock --no-deps
export PYTHONNOUSERSITE=1
"$venv/bin/python" -c 'from recall.app import Window; from recall.mcp import server; import secretstorage,onnxruntime,tokenizers,vosk,qrcode'
if [[ ! -f /usr/share/tessdata/eng.traineddata ]]; then
    mkdir -p "$venv/tessdata"
    eng="$venv/tessdata/eng.traineddata"
    if [[ ! -f $eng ]]; then curl -fsSL https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata -o "$eng"; fi
    echo "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2  $eng" | sha256sum -c -
fi
for flag in "$@"; do
 case "$flag" in
 --models) ./scripts/models.sh ;;
 --desktop)
    mkdir -p "$HOME/.local/bin" "$data/applications" "$data/krunner/dbusplugins" "$data/dbus-1/services" "$conf/systemd/user"
    if [[ ! -e "$HOME/.local/bin/recall3" ]]; then ln -s "$app" "$HOME/.local/bin/recall3"; fi
    cat >"$data/applications/org.recall3.Desktop.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Recall³
Comment=Search past screens and activities
Exec="$app"
Icon=$PWD/recall/ui/mark.svg
Categories=Utility;Qt;KDE;
Actions=Pause;Forget;

[Desktop Action Pause]
Name=Pause history
Exec="$app" pause

[Desktop Action Forget]
Name=Forget 10 minutes and pause
Exec="$app" panic
DESKTOP
    cp packaging/recall3-runner.desktop "$data/krunner/dbusplugins/"
    printf '[D-BUS Service]\nName=org.recall3.Runner\nExec="%s" krunner\n' "$app" >"$data/dbus-1/services/org.recall3.Runner.service"
    cat >"$conf/systemd/user/recall3.service" <<UNIT
[Unit]
Description=Recall³ desktop history
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
ExecStart="$app"
UMask=0077
LimitCORE=0
Restart=on-failure

[Install]
WantedBy=graphical-session.target
UNIT
    ;;
 --agents)
    skills="${CODEX_HOME:-$HOME/.codex}/skills"
    mkdir -p "$skills"
    if [[ ! -e "$skills/recall-history" ]]; then ln -s "$PWD/skills/recall-history" "$skills/recall-history"; fi
    if ! codex mcp get recall3 >/dev/null 2>&1; then codex mcp add recall3 -- "$app" mcp; fi
    ;;
 *) echo 'Usage: ./setup.sh [--models] [--desktop] [--agents]' >&2; exit 2 ;;
 esac
done
echo "Ready. Run $app --demo or $app"
