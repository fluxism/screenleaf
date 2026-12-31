#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
app="$PWD/screenleaf"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
conf="${XDG_CONFIG_HOME:-$HOME/.config}"
venv="${SCREENLEAF_VENV:-$PWD/.venv}"
if [[ $PWD == /opt/screenleaf ]]; then venv="$data/screenleaf/venv"; fi
export PYTHONNOUSERSITE=1
if command -v uv >/dev/null; then
    if [[ ! -x "$venv/bin/python" ]]; then
        uv venv --system-site-packages --python /usr/bin/python3 "$venv"
    fi
    installer=(uv pip install --python "$venv/bin/python")
else
    # Debian and Ubuntu ship venv and pip via python3-venv. Keep their system
    # interpreter so the environment can see Qt, D-Bus and GStreamer bindings.
    if [[ ! -x "$venv/bin/python" ]] || ! "$venv/bin/python" -m pip --version >/dev/null 2>&1; then
        /usr/bin/python3 -m venv --system-site-packages "$venv"
    fi
    installer=("$venv/bin/python" -m pip install)
fi
# srt ships as source. Pin its build tools too and prevent unverified
# dependency downloads into a separate build environment.
"${installer[@]}" --require-hashes --no-deps --only-binary=:all: -r requirements-build.lock
"${installer[@]}" --require-hashes --no-deps --no-build-isolation -r requirements.lock
"$venv/bin/python" -c 'from screenleaf_app.app import Window; from screenleaf_app.mcp import server; import secretstorage,onnxruntime,tokenizers,vosk,qrcode'
if ! grep -qx eng < <(tesseract --list-langs 2>/dev/null); then
    mkdir -p "$venv/tessdata"
    eng="$venv/tessdata/eng.traineddata"
    if [[ ! -f $eng ]]; then curl -fsSL https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata -o "$eng"; fi
    echo "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2  $eng" | sha256sum -c -
fi
for flag in "$@"; do
 case "$flag" in
 --models) ./scripts/models.sh ;;
 --desktop|--service)
    mkdir -p "$HOME/.local/bin" "$data/applications" "$data/krunner/dbusplugins" "$data/dbus-1/services" "$conf/systemd/user" "$data/icons/hicolor/scalable/apps"
    install -m644 screenleaf_app/ui/mark.svg "$data/icons/hicolor/scalable/apps/org.screenleaf.Desktop.svg"
    if [[ ! -e "$HOME/.local/bin/screenleaf" ]]; then ln -s "$app" "$HOME/.local/bin/screenleaf"; fi
    cat >"$data/applications/org.screenleaf.Desktop.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Screenleaf
GenericName=Searchable Desktop History
Keywords=Screenleaf;Screen Leaf;History;Screenshots;OCR;Timeline;
Comment=Search past screens and activities
Exec="$app"
Icon=org.screenleaf.Desktop
Terminal=false
Categories=Utility;Qt;KDE;
Actions=Pause;Forget;

[Desktop Action Pause]
Name=Pause history
Exec="$app" pause

[Desktop Action Forget]
Name=Forget 10 minutes and pause
Exec="$app" panic
DESKTOP
    cp packaging/screenleaf-runner.desktop "$data/krunner/dbusplugins/"
    printf '[D-BUS Service]\nName=org.screenleaf.Runner\nExec="%s" krunner\n' "$app" >"$data/dbus-1/services/org.screenleaf.Runner.service"
    cat >"$conf/systemd/user/screenleaf.service" <<UNIT
[Unit]
Description=Screenleaf desktop history
PartOf=graphical-session.target
After=graphical-session-pre.target plasma-plasmashell.service

[Service]
Type=simple
ExecStart="$app" --background
UMask=0077
LimitCORE=0
Restart=on-failure

[Install]
WantedBy=graphical-session.target
UNIT
    if command -v kbuildsycoca6 >/dev/null; then
        # A terminal or build tool may force C.UTF-8. Plasma uses a separate
        # application cache for the login language inherited through LANG.
        env -u LC_ALL kbuildsycoca6 --noincremental
    fi
    if [[ "$flag" == --service ]]; then
        systemctl --user daemon-reload
        systemctl --user enable --now screenleaf.service
    fi
    ;;
 --agents)
    skills="${CODEX_HOME:-$HOME/.codex}/skills"
    mkdir -p "$skills"
    if [[ ! -e "$skills/screenleaf-history" ]]; then ln -s "$PWD/skills/screenleaf-history" "$skills/screenleaf-history"; fi
    if ! codex mcp get screenleaf >/dev/null 2>&1; then codex mcp add screenleaf -- "$app" mcp; fi
    ;;
 *) echo 'Usage: ./setup.sh [--models] [--desktop | --service] [--agents]' >&2; exit 2 ;;
 esac
done
echo "Ready. Run $app --demo or $app"
