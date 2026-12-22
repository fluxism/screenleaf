<p align="center">
  <img src="screenleaf_app/ui/mark.svg" width="72" height="72" alt="">
</p>

<h1 align="center">Screenleaf</h1>

<p align="center">
  <strong>Search your desktop history on KDE Plasma.</strong><br>
  Version 0.1.2 · Plasma 6 on Wayland · Arch Linux and CachyOS
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#try-the-demo">Try the demo</a> ·
  <a href="#record-your-desktop">Recording and privacy</a> ·
  <a href="#connect-an-agent">MCP</a> ·
  <a href="docs/guide.md">User guide</a>
</p>

Remember the error message but forgot which terminal showed it? Screenleaf periodically saves screenshots, reads the text on them and indexes it in an encrypted local archive. Search by phrase, app, project or date, then open the original screen.

![Screenleaf Home showing six hours of activity and recent screens from Firefox, Penpot and Kate](docs/home.webp)

*Screenshots use the demo and its fictional data. Recording, text recognition and search work without a cloud account.*

## Install

Start on a Plasma 6 Wayland desktop with PipeWire and WirePlumber running. Install the dependencies, then run setup as your regular user.

```bash
sudo pacman -S --needed git python uv python-dbus python-gobject python-numpy \
  python-pillow python-pynacl python-rapidfuzz python-onnxruntime-cpu \
  python-qrcode python-secretstorage pyside6 qt6-webengine \
  xdg-desktop-portal-kde gst-plugin-pipewire gst-plugins-base \
  sqlcipher tesseract tesseract-data-eng ttf-dejavu curl unzip ffmpeg espeak-ng

git clone https://github.com/fluxism/screenleaf.git
cd screenleaf
./setup.sh --desktop
./screenleaf --demo
```

Setup adds Screenleaf to the Plasma launcher. Keep the checkout in place. The demo opens 12 sample moments in a temporary archive and never records your desktop.

[Package installation and optional models](docs/guide.md#install) · [Start in the tray at login](docs/guide.md#plasma-controls) · [Upgrading and removal](docs/guide.md#maintenance-and-removal)

## Try the demo

### Trace a failed build

Press **Ctrl+K** and enter `project:Atlas app:Konsole`. The two results show a refused connection at 10:14 and a passing test run at 10:28. Select both and choose **Compare** to see which text and pixels changed.

![Atlas terminal results showing the passing tests on the left and the earlier connection error on the right](docs/search.webp)

Open **Ask AI**, choose **What was I working on Tuesday?** and click **Ask locally**. The local summary also finds the configuration edit between the two runs. Click a numbered reference to check the original screen. This example works without a language model.

### Find a page you closed

Search for `"North Coast"` and open the travel notes. The inspector puts the screenshot beside its recognized text. Copy a phrase, drag to crop an image, add a note or reopen the saved address. The demo uses placeholder web addresses.

![The North Coast travel notes in the inspector, with recognized text and project controls alongside the screenshot](docs/inspect.webp)

[More search examples](docs/guide.md#search) · [Recover a draft or revisit a project](docs/guide.md#from-a-screen-to-an-action)

## Record your desktop

> [!IMPORTANT]
> **Capture all is on by default.** It can save private windows, password prompts and the Screenleaf viewer, even while you’re idle. Detection can miss sensitive content. Pause before handling secrets, or turn off **Settings → Collection → Capture all** for filtered capture.

1. Close the demo window and launch **Screenleaf** from Plasma or run `./screenleaf` without flags. Choose a profile and create an archive passphrase. **There is no recovery key.**
2. Start with **Local intelligence** for on-device search and 30 days of history. Choose **High privacy** to limit capture to one filtered window.
3. Click **Start** and select the displays or window in KDE. Open the tray menu to pause, lock the archive or forget the last ten minutes.

For automatic recording, open **Settings → Startup**, enable **Start Screenleaf at Plasma login** and choose **Unlock with the desktop wallet and record**. Enable **Request reusable KDE permission** under Collection, then save and start recording once to select your displays. Screenleaf saves your archive passphrase in KWallet and uses your current profile on launch, including any automatic uploads. [See startup options and troubleshooting](docs/guide.md#automatic-recording).

![Screenleaf first-run setup with Local intelligence selected on the five-level privacy slider](docs/setup.webp)

**Cloud AI is optional.** Cloud assist and Cloud vision let you review each question before sending it. **All in** can upload sampled screenshots automatically. Use **Settings → Intelligence → Test connection** to check your provider key without sending history.

[Compare all five profiles](docs/guide.md#privacy-slider) · [Set up a browser](docs/guide.md#browser-and-activity-integration) · [Configure AI](docs/guide.md#cloud-ai) · [Exclusions and backups](docs/guide.md#storage-and-threat-model)

## Connect an agent

Screenleaf includes a read-only Model Context Protocol (MCP) server. An agent can search past screens, compare two moments and cite what it found. It cannot watch your live desktop, type, click or start recording.

With the Codex CLI installed, run `./setup.sh --agents` and restart your client. Open **Agents** in an unlocked archive to grant access. Registration alone grants nothing.

![MCP access controls with a 24-hour history window, a 15-minute lifetime and screenshot previews disabled](docs/agents.webp)

The first client to query claims the grant. **History window** sets how far back it can look. **Access lifetime** sets how long it can keep reading. Set the history window to **0** for all prior history, or the lifetime to **0** for access without a time limit. New recordings stay outside the grant.

A client can forward results to its own provider, even when Screenleaf runs locally. Revoke access in **Agents** or lock the archive to end the grant.

[All 11 tools and setup for other clients](docs/guide.md#mcp-and-skill) · [Codex skill](skills/screenleaf-history/SKILL.md)

## Help and development

This is an early release. Sampling can miss brief changes, and the privacy filters have no independent security review. Read the [known limitations](docs/guide.md#limitations) before recording confidential work.

If the app exits unexpectedly, open **Settings → Archive → Open debug logs** after restarting. Review [what the logs contain](docs/guide.md#diagnosing-a-crash) before sharing any excerpts. Use sample data in bug reports.

[User guide](docs/guide.md) · [Architecture and tests](docs/development.md) · [Contributing](docs/development.md#license-and-contributions) · [GPL-3.0-or-later](LICENSE)
