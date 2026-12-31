<p align="center">
  <img src="screenleaf_app/ui/mark.svg" width="72" height="72" alt="">
</p>

<h1 align="center">Screenleaf</h1>

<p align="center">
  <strong>Search your desktop history on KDE Plasma.</strong><br>
  Version 0.2.2 · Linux x86_64 · KDE Plasma 6 on Wayland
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

Screenleaf runs on **KDE Plasma 6 on Wayland**. Recording uses KWin, the KDE screen sharing portal, PipeWire and a session manager such as WirePlumber. Use a Plasma session even if your distribution also ships GNOME. Other desktop environments and X11 sessions are unsupported for recording.

For updates through your package manager, [enable the signed APT or DNF repository](docs/guide.md#package-repositories). For a one-time install, download one package from the [latest release](https://github.com/fluxism/screenleaf/releases/latest) into an empty directory with `SHA256SUMS`, `SHA256SUMS.asc` and [screenleaf-release.asc](https://github.com/fluxism/screenleaf/releases/latest/download/screenleaf-release.asc).

**Verify before installing.** The Screenleaf release key fingerprint is `387C 7011 57D5 EE72 7F00  B3B6 001D AD75 BB8D 61C6`. Compare it with a copy you trust. Run this block with GnuPG installed. It checks the key, verifies the signed list and checks the package against that list.

```bash
(
  set -e
  expected=387C701157D5EE727F00B3B6001DAD75BB8D61C6
  actual=$(gpg --show-keys --with-colons screenleaf-release.asc | awk -F: '$1=="fpr" {print $10}')
  test "$actual" = "$expected" || { echo "Unexpected signing key"; exit 1; }
  gpg --dearmor --output screenleaf-release.gpg screenleaf-release.asc
  gpgv --keyring "$PWD/screenleaf-release.gpg" SHA256SUMS.asc SHA256SUMS
  sha256sum --check --strict --ignore-missing SHA256SUMS
)
```

Continue only if verification succeeds and **your exact filename** reports **OK**. Each package also has a detached `.sig` for [individual verification](docs/guide.md#individual-downloads). The RPM includes an embedded signature starting with 0.2.2.

| Linux distribution | Download | Install from the download directory |
|---|---|---|
| Debian 13 / Kubuntu 26.04 | `.deb` | `sudo apt install ./screenleaf_*_amd64.deb` |
| Fedora KDE 44 | `.rpm` | `sudo dnf install ./screenleaf-*.x86_64.rpm` |
| Arch Linux and derivatives | `.pkg.tar.zst` | `sudo pacman -U ./screenleaf-*-x86_64.pkg.tar.zst` |
| Other Plasma 6 systems | `.tar.gz` | [Install dependencies and run from source](docs/guide.md#install-from-source) |

After installing a native package, run these commands **as your normal user**. Setup checks downloaded Python dependencies against pinned SHA-256 hashes and adds Screenleaf to the Plasma launcher.

```bash
screenleaf-setup --desktop
screenleaf --demo
```

The demo opens 12 sample moments in a temporary archive and never records your desktop.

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

1. Close the demo window and launch **Screenleaf** from Plasma or run `screenleaf` without flags. Choose a profile and create an archive passphrase. **There is no recovery key.**
2. Start with **Local intelligence** for on-device search and 30 days of history. Choose **High privacy** to limit capture to one filtered window.
3. Click **Start** and select the displays or window in KDE. Open the tray menu to pause, lock the archive or forget the last ten minutes.

For automatic recording, open **Settings → Startup**, enable **Start Screenleaf at Plasma login** and choose **Unlock with the desktop wallet and record**. Enable **Request reusable KDE permission** under Collection, then save and start recording once to select your displays. Screenleaf saves your archive passphrase in KWallet and uses your current profile on launch, including any automatic uploads. [See startup options and troubleshooting](docs/guide.md#automatic-recording).

![Screenleaf first-run setup with Local intelligence selected on the five-level privacy slider](docs/setup.webp)

**Cloud AI is optional.** Cloud assist and Cloud vision let you review each question before sending it. **All in** can upload sampled screenshots automatically. Use **Settings → Intelligence → Test connection** to check your provider key without sending history.

[Compare all five profiles](docs/guide.md#privacy-slider) · [Set up a browser](docs/guide.md#browser-and-activity-integration) · [Configure AI](docs/guide.md#cloud-ai) · [Exclusions and backups](docs/guide.md#storage-and-threat-model)

## Connect an agent

Screenleaf includes a read-only Model Context Protocol (MCP) server. An agent can search past screens, compare two moments and cite what it found. It cannot watch your live desktop, type, click or start recording.

With the Codex CLI installed, run `screenleaf-setup --agents` (or `./setup.sh --agents` from source) and restart your client. Open **Agents** in an unlocked archive to grant access. Registration alone grants nothing.

![MCP access controls with a 24-hour history window, a 15-minute lifetime and screenshot previews disabled](docs/agents.webp)

The first client to query claims the grant. **History window** sets how far back it can look. **Access lifetime** sets how long it can keep reading. Set the history window to **0** for all prior history, or the lifetime to **0** for access without a time limit. New recordings stay outside the grant.

A client can forward results to its own provider, even when Screenleaf runs locally. Revoke access in **Agents** or lock the archive to end the grant.

[All 11 tools and setup for other clients](docs/guide.md#mcp-and-skill) · [Codex skill](skills/screenleaf-history/SKILL.md)

## Help and development

This is an early release. Sampling can miss brief changes, and the privacy filters have no independent security review. Read the [known limitations](docs/guide.md#limitations) before recording confidential work.

If the app exits unexpectedly, open **Settings → Archive → Open debug logs** after restarting. Review [what the logs contain](docs/guide.md#diagnosing-a-crash) before sharing any excerpts. Use sample data in bug reports.

[User guide](docs/guide.md) · [Architecture and tests](docs/development.md) · [Contributing](docs/development.md#license-and-contributions) · [GPL-3.0-or-later](LICENSE)
