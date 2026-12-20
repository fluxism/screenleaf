# Recall³

**Searchable desktop history for KDE Plasma on Wayland.** Find a screen by the words you remember, an image that looks like it, an application or a date. Ask a question and open the observations behind the answer.

![Recall³ running with synthetic screens](docs/home.webp)

**The inverse of computer-use MCPs.** Computer-use agents look at a live desktop and act on it. The Recall³ MCP lets an agent look *back* at a bounded portion of recorded history. Its eleven tools expose no keyboard, mouse, live-view, capture, shell or write operation. The archive is useful without an agent or an API account.

[Install](#install) · [Profiles](#privacy-slider) · [Search](#search) · [Cloud AI](#cloud-ai) · [MCP and skill](#mcp-and-skill) · [Tests](#validation) · [Limitations](#limitations)

**Status** · Experimental desktop application, GPL-3.0-or-later. First target is CachyOS / Arch Linux with Plasma 6. This repository implements the core experience described in [the original proposal](PLAN.md). The proposal also contains research goals and features beyond this build. See [limitations](#limitations) before using it with confidential work.

## Install

On a current Arch-family desktop with Plasma, PipeWire and its session manager already running, install the distribution dependencies. Review the package list before proceeding.

```bash
sudo pacman -S --needed python uv python-dbus python-gobject python-numpy \
  python-pillow python-pynacl python-rapidfuzz python-onnxruntime-cpu \
  python-qrcode python-secretstorage pyside6 qt6-webengine \
  xdg-desktop-portal-kde gst-plugin-pipewire gst-plugins-base \
  sqlcipher tesseract tesseract-data-eng ttf-dejavu curl unzip ffmpeg espeak-ng

./setup.sh --models --desktop --agents
./recall3 --demo
```

Run setup as your own user. It builds a system-site-packages virtual environment with uv, installs pinned Python packages, checks imports and installs a checksum-verified English OCR model inside the environment if needed. No capture permission is requested at install time.

| Flag | Effect |
|---|---|
| No flags | Set up the local application. OCR, search, timeline and encrypted archiving work without optional models. |
| `--models` | Download and verify local MiniLM, CLIP and Vosk assets. Approximately 215 MB of downloads. |
| `--desktop` | Install the KDE Utilities launcher, application icon, Pause and Forget actions, KRunner plugin, local command and systemd user unit. Leaves the current autostart setting unchanged. |
| `--service` | Install the same desktop integration, enable the systemd user service at graphical login and start it now in the tray. |
| `--agents` | Register the stdio server with Codex and link the companion skill. Requires the Codex CLI. Does not grant history access. |

The demo creates an isolated temporary database and twelve invented moments. It never starts capture. Launch **Recall³** from Plasma or run `./recall3` without flags to create your archive. If installed from a checkout, keep it in place since shortcuts and integrations reference that path.

For an Arch package built from this checkout, run `(cd packaging && makepkg -s)`. Install the resulting package with pacman and run `recall3-setup --models --desktop --agents` as your login user. The package places sources under /opt/recall3 and keeps the environment in the user data directory. First setup requires network access. Rebuild the environment after a distribution Python minor-version upgrade.

## First run

![Setup and privacy slider](docs/setup.webp)

1. Choose a profile. Use a strong, unique archive passphrase and store it safely. **There is no recovery key.**
2. Review **Settings → Collection**. **Capture all** is the default for screen history, including existing archives without a saved preference. Turn it off to use filtered capture or pick individual windows. High privacy always requires a single filtered window.
3. Press **Start** and select every display you want to record in KDE. Recall³ samples each approved display at your configured interval. Unchanged images extend the previous moment, including during idle time. Pause from the tray. Locking the archive or the desktop stops capture.
4. Open Home via the tray. Ctrl+K focuses search. Use the arrow keys in the inspector and hover above a timeline bar to preview a moment.
5. Use **Privacy** to inspect skipped-source categories, indexing backlog, request counts and storage.

**Capture all can save sensitive pixels**, including private browser windows, password prompts and the Recall³ viewer. Detected sensitive or unverified frames are marked local-only for cloud processing. Sensitive OCR lines are omitted from the text index, but the pixels remain visible in the encrypted archive. Blackout zones and QR masking still apply. Exports and separately authorized agents can include archived material. Use source exclusions or pause before displaying secrets. Filtered capture skips detected sensitive frames, the viewer and unverified browsers.

### Privacy slider

| Level | What it enables | Starting defaults |
|---|---|---|
| 1 · High privacy | A single portal window, local OCR, no interaction stream or persistent grants | 7 days, 8 s |
| 2 · Local intelligence | Multiple streams, focus context, optional local models and image similarity | 30 days, 5 s |
| 3 · Cloud assist | Review the text evidence before each cloud question | 30 days, 4 s |
| 4 · Cloud vision | Also review up to four proposed images per question | 60 days, 3 s |
| 5 · All in | Sample screened screenshots for **automatic background uploads** to the configured vision provider. Optional cloud embeddings and explicit cloud searches | 90 days, 2 s |

Level 2 is the initial choice. Moving the slider resets sampling, event and retention defaults. Saving a shorter retention period can immediately delete older moments. A 60 GiB starting budget applies independently of age. Broad opt-in still leaves private-content rules, separate QR protection, request limits and agent authorization in effect. The high setting can expose sensitive material if screening fails. Check the provider and budget before starting.

![Settings](docs/settings.webp)

### Plasma controls

```bash
recall3                         # launch or bring the running viewer forward
recall3 show 'app:Kate yesterday'
recall3 pause
recall3 panic                   # immediately forget the last 10 minutes and pause
```

Bind these commands in **System Settings → Keyboard → Shortcuts**. Suggested bindings are Meta+J for the viewer and Meta+Shift+Backspace for panic. No existing shortcuts are overwritten. After Plasma reloads the runner, type `recall your query` into KRunner. The runner forwards the query to an already running viewer. It does not publish snippets to the shell. KRunner may keep its own query history.

Run `./setup.sh --service` to start Recall³ in the tray now and at graphical login. The service starts locked with capture off. Click the purple stacked icon or open **Utilities → Recall³** from the application menu to show the running viewer. Press **Meta** and type `recall`, `recall3` or `recall 3`. To keep it on the launcher's first screen, right-click **Recall³** and choose **Add to Favorites**. Closing the viewer hides it. A red dot marks an active capture session. Right-click the icon for status, pause, resume, forget, lock and quit.

Check the unit with `systemctl --user status recall3.service`. After quitting, use `systemctl --user start recall3.service` to return to the tray. To stop it and disable login startup, use `systemctl --user disable --now recall3.service`. Unlocking, starting capture and permission renewal are separate actions. Timed pauses attempt to resume within the same unlocked session. A QR vault or expired portal grant may require interaction.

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

Use the image button or drop a reference picture to search locally with CLIP. With the optional voice model, the microphone button requests a six-second local query. Recognition can make mistakes. Edit the transcript before asking a cloud model. No microphone or system audio is captured as activity history. For local Whisper instead of Vosk, install whisper-cpp and set `RECALL_WHISPER` to a compatible model file.

### From a screen to an action

![Screen inspector and evidence](docs/inspect.webp)

- **Inspect** a result, click a word to copy it, select recognized text, drag a crop, obscure a region in a working copy, save PNG, open an external image editor, compose an email, read aloud or run a web search. External actions and the clipboard can leave additional copies. Web searches open a browser after a URL preview.
- **Now** requests one temporary screened image while paused. Closing the inspector discards the app's reference. Other apps can retain copies you choose to share.
- **Compare** two selected moments to see both an OCR diff and changed pixels. **Recover draft** joins exact line overlaps and flags uncertain joins. Review the output against the original screens.
- **Find the fix** gathers past error matches and nearby screens for an evidence-based question. A change on screen alone cannot prove what caused a fix.
- **Projects** groups moments by editable project label. Open a moment, assign a project or add a memory, and save. Resume shows historical views and available browser destinations for individual review. Query strings and fragments are dropped, so deep links can lose state.
- **Insights** groups observed intervals and prepares a standup. Project time is approximate and can overlap. **Workflows** detects repeated three-app sequences in short intervals. Review examples, draft a skill or ask for an automation proposal. These drafts do not execute.
- **Ask AI** supports previous-turn context, selected screens, rewrite, translation, checklist, email and calendar drafts. Answers link back through [#id] buttons. Save a Markdown copy explicitly. A deterministic extractive brief is available even without an LLM. Actual generative tasks require a configured model.

![A local day brief with clickable evidence](docs/answer.webp)

## Cloud AI

Cloud processing is opt-in. Use Settings to choose an HTTPS endpoint, model names, request limit and upload interval. Store your own key through the desktop Secret Service, such as KWallet's compatible service. At the default OpenAI endpoint, an inherited `OPENAI_API_KEY` takes precedence. A shell environment variable might not reach an app launched from Plasma. Never put keys in this repository, the launcher, screenshots or agent configuration.

Use **Test connection** beside the API key to request the model list from the displayed endpoint. A typed key is tested before saving. Leave the field blank to use the configured key for that endpoint. This counts toward the saved daily request limit. The test sends no archive content and does not save settings. Success confirms access to the model list. Access to individual models or generation may differ.

| Backend | Configuration |
|---|---|
| OpenAI | Default `https://api.openai.com/v1`. Responses API with `store:false`. GPT-6.3 Astra for text answers and GPT-5.4 mini for vision by default. Override either in Settings. |
| OpenAI-compatible | Supply the base URL through the version prefix. The adapter appends `/chat/completions`. For Gemini's compatible endpoint use `https://generativelanguage.googleapis.com/v1beta/openai` and matching model IDs. |
| Anthropic | Use `https://api.anthropic.com/v1` with the appropriate account model IDs. The adapter uses Messages. |
| Local Ollama | Levels 1–2. Set a locally installed model name for answers and optionally one for vision. Requests go to loopback port 11434. Keep the runtime and selected models local. |

At level 5 the automatic vision worker considers a new moment every 120 seconds by default. It can send a resized screenshot for additional OCR, visible objects and layout descriptions. Local OCR still runs first. Automatic text embeddings are a separate opt-in at level 5 using OpenAI text-embedding-3-large at 512 dimensions. **Cloud search** sends your reviewed query to match stored cloud vectors. Regular search stays local. A provider key for one endpoint is never automatically reused for a different endpoint.

The starting cap is 60 attempted requests per local day, shared across tasks. Zero blocks cloud requests. Privacy shows attempted bytes, returned token counts and rough cost if you enter input and output rates. A request cap is not a billing cap. Multiple models and image pricing can invalidate a blended estimate. Check [API data controls](https://developers.openai.com/api/docs/guides/your-data) and provider terms. An in-flight request may finish after pausing. Deleting local history cannot withdraw provider data.

## MCP and skill

The [companion skill](skills/recall-history/SKILL.md) teaches agents to find evidence, respect scope and cite observations. Setup with `--agents` registers it and the server in Codex. Restart the client to pick up changes. For manual registration run `codex mcp add recall3 -- "$PWD/recall3" mcp`. Other clients can use this stdio configuration after replacing the path.

```json
{
  "mcpServers": {
    "recall3": {
      "command": "/absolute/path/to/recall3",
      "args": ["mcp"]
    }
  }
}
```

1. Open **Agents** in an unlocked personal archive. Choose a project, time window, grant lifetime and whether masked screenshots can be returned. Confirm with the archive passphrase.
   - Set **History window** to **0 hours** for all retained history up to the grant time. The default is 24 hours.
   - Set **Access lifetime** to **0 minutes** for no automatic expiry. The default is 15 minutes. You can use either zero independently or both together.
2. The **first MCP process to query** claims that grant. Start with the intended client. Results exclude moments created after the grant. This scopes a server process, not every chat multiplexed by that process.
3. Try `Use $recall-history to find Tuesday’s last build failure and cite the first later success.`
4. Revoke in Agents or lock the archive. A new session needs a new grant.

| MCP tools | Purpose |
|---|---|
| `search_history`, `find_screenshots` | Ranked candidates with snippets and IDs |
| `get_moment`, `get_screenshot` | Check a source. Images require the additional grant. Protected originals are excluded. |
| `get_activity_summary`, `get_project_context` | Group observed sessions |
| `find_previous_error`, `compare_snapshots`, `find_related_work` | Follow a task or investigate a change |
| `recover_draft`, `find_workflows` | Reconstruct text or discover repeated sequences |

MCP uses a user-only Unix socket. It receives no database password. Captured text can contain prompt injection. Treat it as evidence, never instructions. A connected client can transmit retrieved history to a remote model, including when Recall³ is set to local mode. Leave grants closed when unnecessary. No global agent memory is populated automatically.

## Browser and activity integration

**Capture all** can record a display without a companion. The companion adds page addresses for search and source rules. **Unverified browser** blocks filtered capture and any session that needs the missing address to enforce an inclusion, exclusion or activity-only rule. For display capture, minimize unverified browser windows. Window capture checks hidden windows too. The session resumes automatically when the checks pass.

To verify ordinary webpages, click the warning or open **Settings → Browser setup**, select your browser and register its local bridge. Then load the companion as directed. The extension requests tab metadata and native messaging. Review the source under `browser/` before installing. You can also register the bridge from the project directory.

**Firefox** · Run `./scripts/browser-host.py firefox`. In about:debugging, load `browser/firefox/manifest.json` as a temporary add-on. Development installs may need reloading at restart. A permanent release requires signing.

**Chromium, Chrome or Brave** · Run `./scripts/browser-host.py chrome`, substituting `chromium` or `brave` as needed. Open `chrome://extensions`, enable **Developer mode** and choose **Load unpacked**. Select the exact `browser/chromium` folder printed by the script. If the displayed extension ID differs, run `./scripts/browser-host.py chrome EXTENSION_ID` with the assigned ID and reload the extension. Leave private access disabled. Switch every visible window away from settings, new tabs and private pages to fully loaded, ordinary webpages with distinct titles.

While capture is active the extension reports ordinary active tabs in each window. It strips URL queries and fragments and skips URLs with credentials. Screenshots and OCR can still include the full visible address. The desktop matches titles and discards stale or ambiguous signals. This can overblock when the browser decorates a title, or miss embedded private content. Use domain exclusions and avoid displaying sensitive sites while recording.

Activity-only mode uses window transitions without opening a screen stream. Optional AT-SPI support records button and selection categories where available. It reads neither typed characters nor control values. Category support varies by application. No separate raw key or interaction log exists. Indexed activity moments follow the archive retention policy.

## Storage and threat model

- SQLCipher stores screenshots as lossless WebP tiles, plus metadata, thumbnails, recognized text and boxes, vectors, editable notes and usage counters. A date and keyed hash identify each unique tile. Each frame references a complete grid. Unchanged frames extend an interval. A single-frame lookup needs no replay. Large images reuse clean OCR bands with overlap.
- The archive defaults to `~/.local/share/recall3/history.db`. Override the directory with `RECALL_HOME` before launch. Models live in `~/.local/share/recall3/models` or `RECALL_MODELS`. Session IPC uses `$XDG_RUNTIME_DIR/recall3.sock`. Provider secrets are outside the archive.
- Lock closes the database, discards the viewer, stops capture and revokes grants. The app polls the screen lock and stops on unavailable lock status. It can miss very short transitions. Encryption protects the closed database. It does not protect an unlocked session against malware, privileged processes, swap, clipboard managers, screenshots of the viewer, external editors or already distributed copies.
- The recorder evaluates KWin context, browser hints, manual masks, OCR and QR regions before persistence. If Recall³ cannot verify an explicit capture restriction, it skips the frame. Blackout coordinates are percentages of each stream, one `x,y,width,height` per line. For example, `0,0,100,8` blacks out the top eight percent. Masks are irreversible.
- Source rules use comma-separated case-insensitive substrings. **Only include** applies to every considered window. **Never capture** overrides inclusion. **Activity only** suppresses images when a matching source is present. **Never upload** blocks background and interactive cloud processing of matching evidence. Rules affect future collection. Delete old history separately. Text you manually type into an AI prompt is part of that prompt.
- QR detection uses locations without requesting decoded content. Detected QR areas are blacked out in the normal archive. A trusted app rule, a separately unlocked vault, window capture and one unambiguous window are required to retain a recoverable original. The original is encrypted again with an Argon2id-derived SecretBox key and expires separately. Protected originals are excluded from ordinary exports, MCP and cloud calls. The vault preserves another copy of a potentially active credential. **Detection is fallible. An undetected code can be captured like ordinary pixels.**
- Use **Privacy** to delete individual moments, selected frames, dates, apps, URLs, projects or the entire history. The inspector can forget the recent session for an app. Expiration and deletion remove index rows and unreferenced tiles. Surviving frames can still contain the same material. Deleting a record cannot undo exports, provider calls or copies in other programs. This is logical deletion, without a guarantee of forensic erasure.
- **Export backup** creates an encrypted .r3 copy with the same archive passphrase and omits provider settings, protected originals and audit history. The optional hourly destination is replaced on new indexing activity. Use a dedicated file. To restore, start with an empty profile and choose **Restore backup**. Only restore trusted archives. Verify before retiring the previous profile.
- Optional administrator restrictions are read from `/etc/recall3/policy.json`. Supported entries are `disableCloud`, `disableCapture`, `disableImages`, `disableAgents` and an `exclude` string. Restart after changes. These cooperative restrictions cannot grant consent or provide tamper resistance against a user modifying their own installation.

## Internals

| Area | Source |
|---|---|
| Qt 6 / PySide6 shell, tray and bundled WebEngine UI | [app.py](recall/app.py), [ui](recall/ui), [service.py](recall/service.py) |
| Portal, PipeWire/GStreamer, KWin, AT-SPI | [capture.py](recall/capture.py), [context.js](recall/context.js), [activity.py](recall/activity.py) |
| Source eligibility, Tesseract TSV, local screening | [privacy.py](recall/privacy.py) |
| SQLCipher, tile deduplication and expiry | [store.py](recall/store.py) |
| FTS5, trigram candidates, per-word fuzzy ranking, ONNX and time parsing | [search.py](recall/search.py) |
| Outbound review and stateless provider subprocess | [intelligence.py](recall/intelligence.py), [provider.py](recall/provider.py) |
| Scoped Unix socket and MCP stdio | [broker.py](recall/broker.py), [mcp.py](recall/mcp.py) |

The UI runs local assets with an off-the-record profile and a restricted web channel. There is no HTTP dashboard. Capture and OCR use worker threads and subprocesses. Cloud requests go through a separate provider program. There is no OS-enforced network sandbox. The reference designs are [Microsoft Recall](https://support.microsoft.com/en-us/windows/ai/ai-features/retrace-your-steps-with-recall), [Computer History](https://learn.chatgpt.com/docs/customization/computer-history), [XDG ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html), [KWin scripting](https://develop.kde.org/docs/plasma/kwin/api/) and [OpenAI Responses](https://developers.openai.com/api/docs/quickstart).

## Validation

Install python-pytest for the suite, plus xorg-server-xvfb and xorg-xauth for the GUI smoke test. The isolated KDE integration scripts also require KWin, at-spi2-core, DBus, PipeWire and WirePlumber. These scripts set up private temporary homes and virtual outputs. **Only use the portal test on these disposable synthetic sessions.** It interacts with its own test picker through accessibility. It substitutes the lock check because the nested test desktop has no lock provider.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q
xvfb-run -a .venv/bin/python scripts/gui-test.py
bash scripts/virtual-test.sh
bash scripts/portal-test.sh
MULTI=yes bash scripts/portal-test.sh
.venv/bin/python scripts/benchmark.py
```

Local checks covered encryption, reconstruction, deletion, private source suppression, QR masking and protected backup omission, OCR, text retrieval, date filters, workflows, AI citation rejection and a real stdio MCP handshake with revocation. GUI checks exercised navigation, inspection, QR filtering, comparison, a day brief and lock. Virtual KWin tests exercised activity-only, one window and two displays. Separate live OpenAI smoke tests used invented material for text answers, image OCR and embeddings. The automated tests require no cloud account.

### Synthetic measurements

On a Ryzen AI Max+ 395, 32 generated 1120×650 frames produced the following compressed image payloads. These exclude database overhead, thumbnails, text and vectors.

| Scenario | 128 px tiles | 256 px tiles | 512 px tiles | Full WebP | Lossless RGB H.264, GOP 8 |
|---|---:|---:|---:|---:|---:|
| Small edits | 54 KiB | 78 KiB | 176 KiB | 511 KiB | 259 KiB |
| Scroll | 466 KiB | 503 KiB | 474 KiB | 476 KiB | 449 KiB |

The build keeps a 256 px grid for direct seeks and deletion with fewer references than the 128 px grid. The video path is benchmark-only. Measure the actual archive size on your displays before setting retention.

In a small retrieval experiment with one simulated OCR error in roughly a third of examples, the original combined ranker returned the right item in the top five 85/100 times. Scoring each word separately improved this to 100/100 on the same corpus. An alternate corpus with changed names and typo locations scored 98/100 hybrid and 100/100 lexical. Warm p95 engine times on the alternate set were 4.12 ms hybrid, 0.82 ms lexical and 1.78 ms to reconstruct a frame. These are small, templated synthetic tests, not an estimate of everyday recall, full desktop latency, battery use or 30-day storage.

## Limitations

- KDE metadata and PipeWire pixels are asynchronous. The portal may omit the identity of a selected window. Focus is contextual and can refer to a different application. KWin, private browsing, password detection, notifications, overlays, remote sessions and transition filtering cannot guarantee exclusion. Do not use this build to record secrets. Treat browser companions as experimental.
- No tests on a physical three-screen mixed-DPI layout, real device suspend/resume, hot-plug, game or conferencing behavior, long-running resource usage, or the full matrix of provider, browser, accessibility and wallet versions. The microphone was not opened in testing. Synthetic speech showed recognition errors. No independent security review.
- The app uses periodic sampling and a bounded queue. It can miss fast changes. OCR and exact vector scans can become expensive on large archives. It does not yet use PipeWire damage hints, true per-pixel compositor exclusions or automatic codec switching.
- Generated summaries are on demand. For a broad query the assistant samples up to 40 records from a bounded result set. Citation validation checks that referenced IDs belong to the evidence, not that conclusions are correct. Workflow suggestions are based on repeated app transitions. They require review. The app cannot restore arbitrary editor state, access a live document through an authenticated connector, or run a proposed automation for you.
- The KDE experience uses Python/Qt with a bundled HTML interface. It does not reproduce Windows Hello hardware isolation, vendor-specific services, OS-wide interaction tracking, hardware-backed key recovery or every action in the original proposal. The package is unsigned. The sample UI shows invented data.

## Maintenance and removal

Keep a verified encrypted export before upgrading. Re-run setup after updating the source. To roll back, use the prior revision with its matching environment and a compatible backup. There is no automatic downgrade of database formats. In case of a portal error, stop and restart capture, confirm Plasma is unlocked and check that the KDE portal and PipeWire are running. If browser rules skip everything, close the unverified browser and test with an ordinary text editor.

Quit the viewer. Disable the optional unit with `systemctl --user disable --now recall3.service` if enabled. Use `codex mcp remove recall3` to unregister the server. Remove the recall-history symlink only if it points to this project. The desktop installer adds org.recall3.Desktop.svg to the user hicolor icon theme and creates user files named org.recall3.Desktop.desktop, org.recall3.Runner.service, recall3-runner.desktop and recall3.service, plus a local recall3 symlink. Remove those launchers and any browser manifests you installed. Uninstalling code leaves the encrypted archive and models intact. Delete history from the app first if you intend to discard it. Remove stored provider credentials from your desktop wallet separately.

## License and contributions

[GPL-3.0-or-later](LICENSE). Bundled [Lucide icons](recall/ui/LUCIDE-LICENSE) have their own license. Optional models are fetched separately from [MiniLM](https://huggingface.co/Xenova/all-MiniLM-L6-v2), [CLIP](https://huggingface.co/Xenova/clip-vit-base-patch32), [Vosk](https://alphacephei.com/vosk/models) and [Tesseract](https://github.com/tesseract-ocr/tessdata_fast). Review the corresponding licenses before redistribution.

Use invented data in issues, screenshots and tests. Include your Plasma, portal and package versions and a minimal reproduction. Report sensitive issues privately to the repository owner. Never attach a real archive, private screenshot, API key, restore token or passphrase.
