# Screenleaf user guide

[Overview](../README.md) · [Install](#install) · [First run](#first-run) · [Search](#search) · [Cloud AI](#cloud-ai) · [MCP](#mcp-and-skill) · [Browsers](#browser-and-activity-integration) · [Privacy and backups](#storage-and-threat-model) · [Troubleshooting](#diagnosing-a-crash) · [Removal](#maintenance-and-removal)

## Install

Use an x86_64 Linux desktop running KDE Plasma 6 on Wayland, KWin, PipeWire, a session manager and the KDE desktop portal. The interface uses Qt WebEngine. Recording depends on KWin scripting and the KDE portal even when another desktop offers PipeWire screen sharing. Check `echo "$XDG_SESSION_TYPE"` for `wayland` and `plasmashell --version` for Plasma 6.

### Native packages

Choose the [package for your distribution](../README.md#install). The Debian, Fedora and Arch packages install under `/opt/screenleaf` and provide `screenleaf` and `screenleaf-setup` in `/usr/bin`. Run `screenleaf-setup --desktop` as your login user, then `screenleaf --demo`. The installer keeps Python packages in `$XDG_DATA_HOME/screenleaf/venv` (normally `~/.local/share/screenleaf/venv`). Quit the viewer from the tray before upgrading and rerun setup afterward.

The DEB targets Debian 13 and Ubuntu 26.04 with Plasma (including Kubuntu). Ubuntu needs the Universe repository. The RPM targets Fedora 44. RPM distributions differ in their package names. A compatible file format alone does not ensure dependencies are available. Other distributions and versions are unverified.

We checked installation, the demo, OCR, encrypted storage, search and KWin activity tracking in containers on Debian 13, Ubuntu 26.04 and Fedora 44. Fedora also passed a two-display recording test in a virtual Plasma session. On Debian and Ubuntu, the automated test could not complete the KDE sharing dialog with OpenGL active. Screen recording on those two systems remains unverified. Before relying on it, share a display showing only sample content, hide Screenleaf, then check Home for a saved image and search for a visible word.

### Package repositories

For Debian 13, Kubuntu 26.04 or Fedora KDE 44 on x86_64, use the following steps once. First download the public key to a new directory. Check the fingerprint against a trusted copy before installing the key. Stop on any error.

```bash
curl -fLO https://raw.githubusercontent.com/fluxism/screenleaf/packages/screenleaf-release.asc
echo 'd807b925886ead696e8a4fdba2207aff00283404fc51d752a63e09ba1dfef791  screenleaf-release.asc' | sha256sum -c -
gpg --show-keys --fingerprint screenleaf-release.asc
```

**Screenleaf Release Signing** · `387C 7011 57D5 EE72 7F00  B3B6 001D AD75 BB8D 61C6`

#### Debian and Kubuntu

```bash
sudo install -Dm644 screenleaf-release.asc /etc/apt/keyrings/screenleaf.asc
echo 'deb [arch=amd64 signed-by=/etc/apt/keyrings/screenleaf.asc] https://raw.githubusercontent.com/fluxism/screenleaf/packages/apt stable main' | sudo tee /etc/apt/sources.list.d/screenleaf.list
sudo apt update
sudo apt install screenleaf
```

APT verifies the signed repository metadata using the key specified for this source. To stop receiving updates, remove `/etc/apt/sources.list.d/screenleaf.list` and `/etc/apt/keyrings/screenleaf.asc`, then run `sudo apt update`.

#### Fedora KDE

```bash
sudo install -Dm644 screenleaf-release.asc /etc/pki/rpm-gpg/screenleaf.asc
sudo tee /etc/yum.repos.d/screenleaf.repo >/dev/null <<'REPO'
[screenleaf]
name=Screenleaf
baseurl=https://raw.githubusercontent.com/fluxism/screenleaf/packages/rpm
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=file:///etc/pki/rpm-gpg/screenleaf.asc
includepkgs=screenleaf
REPO
sudo dnf install screenleaf
```

DNF may ask for the key twice, once for repository metadata and once for RPMs. Check both fingerprints before accepting. To stop receiving updates, remove `/etc/yum.repos.d/screenleaf.repo`. RPM may retain the imported key.

After installation or a package upgrade, run `screenleaf-setup --desktop` as your login user to refresh the Python environment. Regular system updates will pick up new packages.

### Individual downloads

For manual installation, follow the [signed checksum instructions](../README.md#install). With the verified keyring from those steps, you can also check a package and its matching `.sig` directly. For example, run the following from the download directory.

```bash
file=screenleaf-0.2.2.tar.gz
gpgv --keyring "$PWD/screenleaf-release.gpg" "$file.sig" "$file"
```

For Arch, keep the optional `.sig` in a separate verification directory if you have not configured the Screenleaf key in pacman's own keyring. Use the signed checksum procedure before running `pacman -U`. For a local DEB, verify the download before running `apt install ./file.deb`. GitHub's automatically generated source snapshots are separate from the signed `screenleaf-0.2.2.tar.gz` asset.

### Install from source

The `.tar.gz` is a source archive. Keep the extracted directory in place because shortcuts and integrations reference it. Use the matching dependencies below, or install equivalent packages on another Linux distribution. The target is system Python 3.13 or 3.14 with matching PySide6 including WebEngine and WebChannel, D-Bus, PyGObject and GStreamer bindings. Binary Python wheels also require a compatible glibc system.

<details>
<summary>Debian 13 or Ubuntu 26.04</summary>

```bash
sudo apt install ca-certificates curl unzip python3-venv python3-dbus python3-gi \
  python3-gst-1.0 gir1.2-atspi-2.0 python3-numpy python3-pil python3-nacl \
  python3-rapidfuzz python3-onnxruntime python3-qrcode python3-secretstorage \
  python3-pyside6.qtwebenginewidgets python3-pyside6.qtwebchannel qt6-wayland qt6-svg-plugins \
  kwin-wayland kwin-common pipewire xdg-desktop-portal xdg-desktop-portal-kde gstreamer1.0-pipewire gstreamer1.0-plugins-base \
  tesseract-ocr tesseract-ocr-eng fonts-dejavu-core
```

</details>

<details>
<summary>Fedora KDE 44</summary>

```bash
sudo dnf install ca-certificates curl unzip python3 uv gobject-introspection python3-dbus python3-gobject \
  python3-gstreamer1 at-spi2-core python3-numpy python3-pillow python3-pynacl \
  python3-rapidfuzz python3-onnxruntime python3-qrcode python3-secretstorage \
  python3-pyside6 qt6-qtwebengine qt6-qtwayland libglvnd-gles kwin pipewire xdg-desktop-portal xdg-desktop-portal-kde \
  pipewire-gstreamer gstreamer1-plugins-base tesseract tesseract-langpack-eng dejavu-sans-fonts
```

</details>

<details>
<summary>Arch Linux and derivatives</summary>

```bash
sudo pacman -S --needed python uv python-dbus python-gobject python-numpy \
  python-pillow python-pynacl python-rapidfuzz python-onnxruntime-cpu \
  python-qrcode python-secretstorage pyside6 qt6-webengine qt6-svg at-spi2-core \
  xdg-desktop-portal-kde gst-plugin-pipewire gst-plugins-base \
  sqlcipher tesseract tesseract-data-eng ttf-dejavu curl unzip ffmpeg espeak-ng
```

</details>

Download and [verify the archive](../README.md#install), then run the following as your normal user. For a Git checkout, start with the last two commands from the repository root.

```bash
tar -xzf screenleaf-0.2.2.tar.gz
cd screenleaf-0.2.2
./setup.sh --desktop
./screenleaf --demo
```

### Setup options

Setup requires network access. It creates a virtual environment with access to system packages using uv or Python's venv and pip. It checks downloaded Python packages and build tools against the lockfile hashes, checks imports and downloads a checksum-verified English OCR model if needed. No capture permission is requested at install time. Use `screenleaf-setup` for native packages or `./setup.sh` in the source directory. Optional voice input uses FFmpeg and speech output uses espeak-ng.

| Flag | Effect |
|---|---|
| No flags | Set up the local application. OCR, search, timeline and encrypted archiving work without optional models. |
| `--models` | Download and verify local MiniLM, CLIP and Vosk assets. Approximately 215 MB of downloads. |
| `--desktop` | Install the KDE Utilities launcher, application icon, Pause and Forget actions, KRunner plugin, local command and systemd user unit. Leaves the current autostart setting unchanged. |
| `--service` | Install the same desktop integration, enable the systemd user service at graphical login and start it now in the tray. |
| `--agents` | Register the stdio server with Codex and link the companion skill. Requires the Codex CLI. Does not grant history access. |

The demo creates an isolated temporary database and twelve invented moments. It never starts capture. Launch **Screenleaf** from Plasma or run `screenleaf` without flags to create your archive.

## First run

![Setup and privacy slider](setup.webp)

1. Choose a profile. Use a strong, unique archive passphrase and store it safely. **There is no recovery key.**
2. Review **Settings → Collection**. **Capture all** is the default for screen history, including existing archives without a saved preference. Turn it off to use filtered capture or pick individual windows. High privacy always requires a single filtered window.
3. Press **Start** and select every display you want to record in KDE. Screenleaf samples each approved display at your configured interval. Unchanged images extend the previous moment, including during idle time. Pause from the tray. Locking the archive or the desktop stops capture.
4. Open Home via the tray. Ctrl+K focuses search. Use the arrow keys in the inspector and hover above a timeline bar to preview a moment.
5. Use **Privacy** to inspect skipped-source categories, indexing backlog, request counts and storage.

**Capture all can save sensitive pixels**, including private browser windows, password prompts and the Screenleaf viewer. Detected sensitive or unverified frames are marked local-only for cloud processing. Sensitive OCR lines are omitted from the text index, but the pixels remain visible in the encrypted archive. Blackout zones and QR masking still apply. Exports and separately authorized agents can include archived material. Use source exclusions or pause before displaying secrets. Filtered capture skips detected sensitive frames, the viewer and unverified browsers.

### Privacy slider

| Level | What it enables | Starting defaults |
|---|---|---|
| 1 · High privacy | A single portal window, local OCR, no interaction stream or persistent grants | 7 days, 8 s |
| 2 · Local intelligence | Multiple streams, focus context, optional local models and image similarity | 30 days, 5 s |
| 3 · Cloud assist | Review the text evidence before each cloud question | 30 days, 4 s |
| 4 · Cloud vision | Also review up to four proposed images per question | 60 days, 3 s |
| 5 · All in | Sample screened screenshots for **automatic background uploads** to the configured vision provider. Optional cloud embeddings and explicit cloud searches | 90 days, 2 s |

Level 2 is the initial choice. Moving the slider resets sampling, event and retention defaults. Saving a shorter retention period can immediately delete older moments. A 60 GiB starting budget applies independently of age. Broad opt-in still leaves private-content rules, separate QR protection, request limits and agent authorization in effect. The high setting can expose sensitive material if screening fails. Check the provider and budget before starting.

Open **Settings → Collection** and hover over a label or click its question mark for an explanation. Saving settings pauses recording and revokes agent access. Press **Start** to resume.

![Collection controls for full displays, app context, recording intervals and retention](settings.webp)

### Plasma controls

```bash
screenleaf                         # launch or bring the running viewer forward
screenleaf show 'app:Kate yesterday'
screenleaf pause
screenleaf panic                   # immediately forget the last 10 minutes and pause
```

Bind these commands in **System Settings → Keyboard → Shortcuts**. Suggested bindings are Meta+J for the viewer and Meta+Shift+Backspace for panic. No existing shortcuts are overwritten. After Plasma reloads the runner, type `screenleaf your query` into KRunner. The runner forwards the query to an already running viewer. It does not publish snippets to the shell. KRunner may keep its own query history.

Click the tray icon or open **Utilities → Screenleaf** from the application menu to show the running viewer. Press **Meta** and type `screenleaf` or `screen leaf`. To keep it on the launcher's first screen, right-click **Screenleaf** and choose **Add to Favorites**. Closing the viewer hides it. A red dot marks an active capture session. Right-click the icon for status, pause, resume, forget, lock and quit.

### Automatic recording

After installing desktop integration, enable **Settings → Startup → Start Screenleaf at Plasma login**. The tray app opens when you sign in to Plasma after boot. Choose what happens each time the app launches, including manual launches and service restarts.

| When Screenleaf opens | What happens |
|---|---|
| Stay locked (default) | Unlock the archive and press **Start** yourself. |
| Record after I unlock | Enter your passphrase and choose **Unlock and record** or **Unlock only**. |
| Unlock with the desktop wallet and record | Screenleaf retrieves the archive passphrase from the desktop Secret Service, such as KWallet, and starts recording in the tray. If the wallet is locked or unavailable, the unlock screen appears. |

Automatic recording uses your saved profile, including any **All in** uploads. With the wallet option, applications that can read the saved wallet entry can also unlock the archive. To remove the entry, switch to another startup mode and save while the wallet is available.

Enable **Settings → Collection → Request reusable KDE permission**, save and press **Start** once to grant access to your displays. KDE may ask you to approve sharing again. High privacy requires a fresh window selection. Protected QR originals still require a separate vault passphrase.

Screenleaf closes the archive when Plasma locks. Wallet mode resumes an interrupted recording after you unlock Plasma. **Pause** or **Lock archive** keeps it stopped for the current app session, even after a screen unlock. Timed pauses resume within the same unlocked session.

From the checkout, `./setup.sh --service` enables the tray app at login and starts it now. With an existing archive and desktop integration, `./screenleaf --setup-autostart` opens a local passphrase prompt to enable login startup and wallet recording without restarting an active session. Check the service with `systemctl --user is-enabled screenleaf.service`. To disable login startup, clear **Start Screenleaf at Plasma login** or run `systemctl --user disable screenleaf.service`.

## Search

| Try | Expected behavior |
|---|---|
| `"this point has to be reached"` | Prefer the original phrase across OCR line breaks, then offer approximate matches. |
| `WhatsApp backup QR last week` | Combine last calendar week, detected QR locations and surrounding words. |
| `What was I working on Tuesday?` | Group the most recent matching weekday by project. Cite supporting moments. |
| `app:konsole "connection refused" last:2w` | Find previous failures and open **Find the fix**. |
| `project:"Release QA" after:2026-12-01 before:2026-12-08` | Restrict to local calendar dates. The end date is exclusive. |
| `site:example.org monitor:2` | Match stored URL and the selected stream number, which can change between sessions. |
| `desktop:"Desktop 1" color:purple` | Combine KWin context and detected colors. |
| `has:qr` | Find detected QR screens, including those with permanently masked codes. |
| `What was I doing before my last break?` | Ask AI finds a recent gap of at least 15 minutes and samples the preceding half hour. |

Use the image button or drop a reference picture to search locally with CLIP. With the optional voice model, the microphone button requests a six-second local query. Recognition can make mistakes. Edit the transcript before asking a cloud model. No microphone or system audio is captured as activity history. For local Whisper instead of Vosk, install whisper-cpp and set `SCREENLEAF_WHISPER` to a compatible model file.

In the demo, search for `project:Atlas app:Konsole` to see two test runs.

![Two Atlas terminal results, a failed build and a later passing run](search.webp)

### From a screen to an action

![Screen inspector and evidence](inspect.webp)

- **Inspect** a result, click a word to copy it, select recognized text, drag a crop, obscure a region in a working copy, save PNG, open an external image editor, compose an email, read aloud or run a web search. External actions and the clipboard can leave additional copies. Web searches open a browser after a URL preview.
- **Now** requests one temporary screened image while paused. Closing the inspector discards the app's reference. Other apps can retain copies you choose to share.
- **Compare** two selected moments to see both an OCR diff and changed pixels. **Recover draft** joins exact line overlaps and flags uncertain joins. Review the output against the original screens.
- **Find the fix** gathers past error matches and nearby screens for an evidence-based question. A change on screen alone cannot prove what caused a fix.
- **Projects** groups moments by editable project label. Open a moment, assign a project or add a memory, and save. Resume shows historical views and available browser destinations for individual review. Query strings and fragments are dropped, so deep links can lose state.
- **Insights** groups observed intervals and prepares a standup. Project time is approximate and can overlap. **Workflows** detects repeated three-app sequences in short intervals. Review examples, draft a skill or ask for an automation proposal. These drafts do not execute.
- **Ask AI** supports previous-turn context, selected screens, rewrite, translation, checklist, email and calendar drafts. Answers link back through [#id] buttons. Save a Markdown copy explicitly. A deterministic extractive brief is available even without an LLM. Actual generative tasks require a configured model.

![The local Tuesday summary links to three moments in the Atlas project](answer.webp)

The demo stores individual snapshots with no elapsed time, so the summary estimates zero minutes of activity. The timestamps still show the order of events.

## Cloud AI

Cloud processing is opt-in. Use **Settings → Intelligence** to choose an HTTPS endpoint, model names, request limit and upload interval. Store your own key through the desktop Secret Service, such as KWallet's compatible service. At the default OpenAI endpoint, an inherited `OPENAI_API_KEY` takes precedence. A shell environment variable might not reach an app launched from Plasma. Never put keys in this repository, the launcher, screenshots or agent configuration.

Use **Test connection** beside the API key to request the model list from the displayed endpoint. A typed key is tested before saving. Leave the field blank to use the configured key for that endpoint. This counts toward the saved daily request limit. The test sends no archive content and does not save settings. Success confirms access to the model list. Access to individual models or generation may differ.

| Backend | Configuration |
|---|---|
| OpenAI | Default `https://api.openai.com/v1`. Responses API with `store:false`. GPT-6.3 Astra for text answers and GPT-5.4 mini for vision by default. Override either in Settings. |
| OpenAI-compatible | Supply the base URL through the version prefix. The adapter appends `/chat/completions`. For Gemini's compatible endpoint use `https://generativelanguage.googleapis.com/v1beta/openai` and matching model IDs. |
| Anthropic | Use `https://api.anthropic.com/v1` with the appropriate account model IDs. The adapter uses Messages. |
| Local Ollama | Levels 1–2. Set a locally installed model name for answers and optionally one for vision. Requests go to loopback port 11434. Keep the runtime and selected models local. |

At level 5 the automatic vision worker considers a new moment every 120 seconds by default. It can send a resized screenshot for additional OCR, visible objects and layout descriptions. Local OCR still runs first. Automatic text embeddings are a separate opt-in at level 5 using OpenAI text-embedding-3-large at 512 dimensions. **Cloud search** sends your reviewed query to match stored cloud vectors. Regular search stays local. A provider key for one endpoint is never automatically reused for a different endpoint.

The starting cap is 60 attempted requests per local day, shared across tasks. Zero blocks cloud requests. Privacy shows attempted bytes, returned token counts and rough cost if you enter input and output rates. The cost per request varies. Multiple models and image pricing can invalidate a blended estimate. Check [API data controls](https://developers.openai.com/api/docs/guides/your-data) and provider terms. An in-flight request may finish after pausing. Deleting local history cannot withdraw provider data.

## MCP and skill

![Project, history window, access lifetime and screenshot permissions for MCP](agents.webp)

The [companion skill](../skills/screenleaf-history/SKILL.md) teaches agents to find evidence, respect scope and cite observations. Setup with `--agents` registers it and the server in Codex. Restart the client to pick up changes. For manual registration run `codex mcp add screenleaf -- "$PWD/screenleaf" mcp`. Other clients can use this stdio configuration after replacing the path.

```json
{
  "mcpServers": {
    "screenleaf": {
      "command": "/absolute/path/to/screenleaf",
      "args": ["mcp"]
    }
  }
}
```

1. Open **Agents** in an unlocked personal archive. Choose a project, time window, grant lifetime and whether masked screenshots can be returned. Confirm with the archive passphrase.
   - Set **History window** to **0 hours** for all retained history up to the grant time. The default is 24 hours.
   - Set **Access lifetime** to **0 minutes** for no automatic expiry. The default is 15 minutes. You can use either zero independently or both together.
2. The **first MCP process to query** claims that grant. Start with the intended client. Results exclude moments created after the grant. Multiple chats using that same process can share its access.
3. Try `Use $screenleaf-history to find Tuesday’s last build failure and cite the first later success.`
4. Revoke in Agents or lock the archive. A new session needs a new grant.

| MCP tools | Purpose |
|---|---|
| `search_history`, `find_screenshots` | Ranked candidates with snippets and IDs |
| `get_moment`, `get_screenshot` | Check a source. Images require the additional grant. Protected originals are excluded. |
| `get_activity_summary`, `get_project_context` | Group observed sessions |
| `find_previous_error`, `compare_snapshots`, `find_related_work` | Follow a task or investigate a change |
| `recover_draft`, `find_workflows` | Reconstruct text or discover repeated sequences |

MCP uses a user-only Unix socket. It receives no database password. Captured text can contain prompt injection. Use it as evidence only. A connected client can transmit retrieved history to a remote model, including when Screenleaf is set to local mode. Leave grants closed when unnecessary. No global agent memory is populated automatically.

## Browser and activity integration

**Capture all** can record a display without a companion. The companion adds page addresses for search and source rules. **Unverified browser** blocks filtered capture and any session that needs the missing address to enforce an inclusion, exclusion or activity-only rule. For display capture, minimize unverified browser windows. Window capture checks hidden windows too. The session resumes automatically when the checks pass.

To verify ordinary webpages, click the warning or open **Settings → Browser setup**, select your browser and register its local bridge. Then load the companion as directed. The extension requests tab metadata and native messaging. Review the source under `browser/` before installing. You can also register the bridge from the project directory.

**Firefox**. Run `./scripts/browser-host.py firefox`. In about:debugging, load `browser/firefox/manifest.json` as a temporary add-on. Development installs may need reloading at restart. A permanent release requires signing.

**Chromium, Chrome or Brave**. Run `./scripts/browser-host.py chrome`, substituting `chromium` or `brave` as needed. Open `chrome://extensions`, enable **Developer mode** and choose **Load unpacked**. Select the exact `browser/chromium` folder printed by the script. If the displayed extension ID differs, run `./scripts/browser-host.py chrome EXTENSION_ID` with the assigned ID and reload the extension. Leave private access disabled. Switch every visible window away from settings, new tabs and private pages to fully loaded, ordinary webpages with distinct titles.

While capture is active the extension reports ordinary active tabs in each window. It strips URL queries and fragments and skips URLs with credentials. Screenshots and OCR can still include the full visible address. The desktop matches titles and discards stale or ambiguous signals. This can overblock when the browser decorates a title, or miss embedded private content. Use domain exclusions and avoid displaying sensitive sites while recording.

Activity-only mode uses window transitions without opening a screen stream. Optional AT-SPI support records button and selection categories where available. It reads neither typed characters nor control values. Category support varies by application. No separate raw key or interaction log exists. Indexed activity moments follow the archive retention policy.

## Storage and threat model

- SQLCipher stores screenshots as lossless WebP tiles, plus metadata, thumbnails, recognized text and boxes, vectors, editable notes and usage counters. A date and keyed hash identify each unique tile. Each frame references a complete grid. Unchanged frames extend an interval. A single-frame lookup needs no replay. Large images reuse clean OCR bands with overlap.
- The archive defaults to `~/.local/share/screenleaf/history.db`. Override the directory with `SCREENLEAF_HOME` before launch. Models live in `~/.local/share/screenleaf/models` or `SCREENLEAF_MODELS`. Session IPC uses `$XDG_RUNTIME_DIR/screenleaf.sock`. Provider secrets are outside the archive.
- Lock closes the database, discards the viewer, stops capture and revokes grants. The app polls the screen lock and stops on unavailable lock status. It can miss very short transitions. Encryption protects the closed database. It does not protect an unlocked session against malware, privileged processes, swap, clipboard managers, screenshots of the viewer, external editors or already distributed copies.
- The recorder evaluates KWin context, browser hints, manual masks, OCR and QR regions before persistence. If Screenleaf cannot verify an explicit capture restriction, it skips the frame. Blackout coordinates are percentages of each stream, one `x,y,width,height` per line. For example, `0,0,100,8` blacks out the top eight percent. Masks are irreversible.
- Source rules use comma-separated case-insensitive substrings. **Only include** applies to every considered window. **Never capture** overrides inclusion. **Activity only** suppresses images when a matching source is present. **Never upload** blocks background and interactive cloud processing of matching evidence. Rules affect future collection. Delete old history separately. Text you manually type into an AI prompt is part of that prompt.
- QR detection uses locations without requesting decoded content. Detected QR areas are blacked out in the normal archive. A trusted app rule, a separately unlocked vault, window capture and one unambiguous window are required to retain a recoverable original. The original is encrypted again with an Argon2id-derived SecretBox key and expires separately. Protected originals are excluded from ordinary exports, MCP and cloud calls. The vault preserves another copy of a potentially active credential. **Detection is fallible. An undetected code can be captured like ordinary pixels.**
- On **Home**, hover over a moment and click the trash icon, or open it and choose **Delete**. To remove several, click **Select**, click the moments you want, then choose **Delete selected**. The **Delete** key also opens confirmation for a focused card or selection. **Select all shown** includes only loaded results. After **Load more**, click **Select all shown** again to include the new results. Selection also works in search results and on **Timeline**.
- **Home → Delete recent** offers **Past hour** and **Past 24 hours**. These rolling periods cover all apps and displays, including moments outside the loaded results. A moment that overlaps the cutoff is deleted in full. Review the confirmation before deleting. Deletion pauses recording and closes agent access.
- Use **Privacy** to delete a date range, app, URL, project or the entire history. The inspector can forget the recent session for an app. Expiration and deletion remove index rows and unreferenced tiles. Surviving frames can still contain the same material. Deleting a record cannot undo exports, provider calls or copies in other programs. This is logical deletion, without a guarantee of forensic erasure.
- **Export backup** creates an encrypted .screenleaf copy with the same archive passphrase and omits provider settings, protected originals and audit history. The optional hourly destination is replaced on new indexing activity. Use a dedicated file. To restore, start with an empty profile and choose **Restore backup**. Only restore trusted archives. Verify before retiring the previous profile.
- Optional administrator restrictions are read from `/etc/screenleaf/policy.json`. Supported entries are `disableCloud`, `disableCapture`, `disableImages`, `disableAgents` and an `exclude` string. Restart after changes. These cooperative restrictions cannot grant consent or provide tamper resistance against a user modifying their own installation.

## Diagnosing a crash

Open **Settings → Archive → Open debug logs**. The default folder is `~/.local/share/screenleaf/logs/` or `$SCREENLEAF_HOME/logs/` with a custom archive location. The desktop writes these files automatically. Demo logs use a separate `demo-` prefix.

- `debug.log` records startup, shutdown, capture transitions, renderer exits, operation timings and exception locations. A five-minute status entry includes peak memory and the indexing queue length. Two previous 1 MiB logs are retained.
- `crash.log` starts each session with a timestamp and process ID. Python writes thread stacks here for supported fatal signals. One previous copy is kept when the file reaches 1 MiB at startup. A forced kill or power loss can leave only the session header.

After a crash, note the approximate time and look for the last entries before the next startup. Logs are local, plain text and separate from encrypted history. The logger omits screenshots, OCR, request arguments and exception messages. Review excerpts before sharing because stack traces can show local paths.

## Limitations

- KDE metadata and PipeWire pixels are asynchronous. The portal may omit the identity of a selected window. Focus is contextual and can refer to a different application. KWin, private browsing, password detection, notifications, overlays, remote sessions and transition filtering cannot guarantee exclusion. Do not use this build to record secrets. Treat browser companions as experimental.
- No tests on a physical three-screen mixed-DPI layout, real device suspend/resume, hot-plug, game or conferencing behavior, long-running resource usage, or the full matrix of provider, browser, accessibility and wallet versions. The microphone was not opened in testing. Synthetic speech showed recognition errors. No independent security review.
- The app uses periodic sampling and a bounded queue. It can miss fast changes. OCR and exact vector scans can become expensive on large archives. It does not yet use PipeWire damage hints, true per-pixel compositor exclusions or automatic codec switching.
- Generated summaries are on demand. For a broad query the assistant samples up to 40 records from a bounded result set. Citation validation checks that referenced IDs belong to the evidence. Conclusions can still be wrong. Workflow suggestions are based on repeated app transitions. They require review. The app cannot restore arbitrary editor state, access a live document through an authenticated connector, or run a proposed automation for you.
- The KDE application uses Python and Qt with a bundled HTML interface. It has no hardware-backed key recovery. The sample UI shows invented data.

## Maintenance and removal

Keep a verified encrypted export before upgrading. Re-run setup after updating the source. To roll back, use the prior revision with its matching environment and a compatible backup. There is no automatic downgrade of database formats. In case of a portal error, stop and restart capture, confirm Plasma is unlocked and check that the KDE portal and PipeWire are running. If browser rules skip everything, close the unverified browser and test with an ordinary text editor.

If you use wallet unlock, set **Settings → Startup → When Screenleaf opens** to **Stay locked** and save to remove the archive passphrase from the wallet. Quit the viewer. Disable the optional unit with `systemctl --user disable --now screenleaf.service` if enabled. Use `codex mcp remove screenleaf` to unregister the server. Remove the screenleaf-history symlink only if it points to this project. The desktop installer adds org.screenleaf.Desktop.svg to the user hicolor icon theme and creates user files named org.screenleaf.Desktop.desktop, org.screenleaf.Runner.service, screenleaf-runner.desktop and screenleaf.service, plus a local screenleaf symlink. Remove those launchers and any browser manifests you installed. Uninstalling code leaves the encrypted archive and models intact. Delete history from the app first if you intend to discard it. Remove stored provider credentials from your desktop wallet separately.
