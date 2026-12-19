# Recall³ · A searchable history for KDE Plasma

**Proposed design • December 19, 2026 • Planning only**

Press a shortcut, describe a half-remembered moment, and jump to the exact screen. Ask a broader question and get a short account of what happened, with timestamps you can open. Everything should work offline after installing the local models. Capture starts only after opt-in.

## Three tests that define the product

| Question | How we find it | What opens |
|---|---|---|
| “What was that quote I saw a few weeks ago about going too far, ‘this point has to be reached’?” | Try the phrase across line breaks, then tolerate OCR errors and missing words. Combine with semantic matches for the idea. Treat “a few weeks” as a preference and show when the search widens. | The clearest instance with the words highlighted, adjacent lines, time, app and original link when known. Distinguish OCR from paraphrase. Never fill in a quote from model memory. |
| “Show me the screen with the backup QR code for WhatsApp from last week.” | Detect QR locations locally without decoding. Intersect last week with QR sightings, WhatsApp context, nearby backup text and neighboring frames. Rank backup ahead of login or pairing codes. | A masked result. Reauthenticate to reveal the original **only if** protected QR retention was enabled when captured. Otherwise show the surrounding screen and explain the omission. |
| “What was I working on Tuesday?” | Show the resolved local date as an editable filter. Group the whole day by project and active intervals, merge related work across apps, then summarize each group. | A short day brief with links into each work session, unresolved items and visible gaps. Distinguish reading a PR from merging it. Never count three monitors as three times the work. |

## Desktop experience

- **Find** opens from a configurable global shortcut or KRunner. Type a phrase, ask a question, use push-to-talk, or drop an image to find similar screens. Results appear immediately as the text search finishes. Visual and related matches arrive progressively. Filter by time, app, site, display, project, virtual desktop, KDE Activity or content type. Group repeats and show first seen, last seen and best view.
- **Timeline** has a day strip, hover previews, keyboard scrubbing, zoom, and individual display tracks synchronized to one clock. Show capture gaps, changed regions, and the active window. Selecting a result reveals what happened before and after it. A static screen occupies one interval.
- **Inspect** makes historical text selectable. Copy a line or image, crop, save, share, open in an editor, search the web, draft a message or meeting, summarize, rewrite, translate, read aloud, or ask about a selection. Delegate advanced image edits such as blur and background removal to installed tools. **Now** runs these actions on an explicitly requested, filtered, in-memory shot even while automatic history is paused. Discard it on close.
- **Resume** offers an optional personalized home page with recent projects, apps, documents, tabs, last meaningful change and open questions. Preview a list of verified destinations to reopen. Fall back to the historical screen if the destination is uncertain or gone. Never execute commands from OCR.
- **Ask** supports follow-ups, daily reports, standups, task status, and questions across weeks. Every factual answer links to supporting moments. An explicitly authorized connector may read the live source separately. Label current contents and historical evidence separately.
- **History settings** show capture status, recent sources, exclusions, storage per day, predicted retention, OCR backlog, outbound usage and deletion controls. A tray icon and shortcuts provide pause, timed pause, resume, forget recent activity and stop. No previews or search snippets on a locked desktop.

## What feature parity means

| Reference | Planned equivalent | Boundary |
|---|---|---|
| [Microsoft Recall](https://support.microsoft.com/en-us/windows/ai/ai-features/retrace-your-steps-with-recall) and [Click to Do](https://support.microsoft.com/en-us/windows/ai/ai-features/click-to-do-in-recall-do-more-with-what-s-on-your-screen) | Opt-in adaptive snapshots, personalized home, voice, ranked text and visual search, app filters, segmented timeline, contextual actions, Now and return to source. | Native Linux apps and user-selected models handle actions. Microsoft-specific services and exact application state depend on external integrations. |
| [Recall privacy](https://support.microsoft.com/en-us/windows/privacy/privacy-and-control-over-your-recall-experience), [filters](https://support.microsoft.com/en-us/windows/ai/ai-features/filtering-apps-websites-and-sensitive-information-in-recall) and [exports](https://support.microsoft.com/en-us/windows/ai/ai-features/export-recall-snapshots) | Per-user encrypted archive, reauthentication, visible status, sensitive-content controls, source filters, quotas, age limits, selective deletion, reset, encrypted one-time and ongoing export. | Use Linux authentication. No claim of equivalence to Windows Hello hardware isolation. Make administrator restrictions deny-only, with individual consent still required. |
| [OpenAI Computer History](https://learn.chatgpt.com/docs/customization/computer-history) | Optional activity-only mode, time-grouped editable memories with contributing apps, history chat, source lookup, per-chat context controls and repeat-work suggestions. Reveal or export individual notes as Markdown. | OpenAI describes an interaction history without screenshots. Here either stream can run alone. Capture semantic actions where supported, omit raw keystrokes and audio recording, and keep local processing available. |

## Architecture

Use **C++20, Qt 6, KDE Frameworks and Kirigami**, CMake, a user-session service, and separate capture, indexing and optional provider processes. Start with a CachyOS/Arch package and a proposed GPL-3.0-or-later code license. Keep model downloads separate with checksums and license information. No privileged system daemon or mandatory account.

### 1. Capture and context

- Use the [XDG ScreenCast portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) and PipeWire, with one stream per selected output where available. Request cursor-free frames. Rotate single-use restore tokens when granted. Prompt again if permission expires. Test actual KDE behavior before promising unattended restart.
- Start with a low-rate stream and a target of one saved state every three seconds when changing. Also sample after focus changes, tab switches and settled scrolling. Coalesce animations, suppress cursor blinks and clocks, cap continuous video, and keep small meaningful changes such as one new terminal line. Keep a bounded queue and drop stale work before it can slow the desktop.
- Use [PipeWire damage metadata](https://docs.pipewire.org/group__spa__buffer.html) when available. Verify changes independently with tile checks and periodic full comparisons. Rebaseline on resolution, orientation, color-space, permission or layout changes.
- A small [KWin script](https://develop.kde.org/docs/plasma/kwin/api/) reports window identity, visibility, geometry, workspace, focus and activity. Treat metadata and pixels as asynchronous. Add optional [AT-SPI](https://docs.gtk.org/atspi2/class.EventListener.html) controls and browser companions for permitted document references, tab changes, button actions and edits. Keep action categories such as “saved document” or “changed tab” without logging individual keystrokes. Raw events expire within 48 hours by default.
- Give each source separate activity and image switches. Both off excludes it. Images alone retain approved screenshots and their search index without interaction history. No microphone or system audio archive.

### 2. Privacy before persistence

1. Start with a portal-selected test window. For desktop mode, evaluate **all visible windows on every selected output**. Drop affected frames when excluded content, ambiguous window mapping, stale metadata, notifications, desktop effects, private browsing or an uncertain transition could be visible. Prefer skipping a display over guessing a mask. Use window-only capture if display filtering cannot meet the tests.
2. Respect compositor-protected content and offer automatic pause during games, presentations and screen sharing when detectable. Default exclusions include the history viewer itself, password managers, authentication prompts, remote desktops and unverified browser windows. Support app and URL allowlists and denylists, manual zones and an exclusion action on any result. Browser extensions report eligibility without sending private URLs. Check [browser-specific private window permissions](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/manifest.json/incognito). A title is insufficient evidence. Embedded content and secret detection remain imperfect.
3. Inspect eligible frames locally in memory for sensitive text and QR regions before saving, generating thumbnails, embedding or sending anything out. Mask or discard risky regions. Optional protected QR originals live in a separate local vault with a separate unlock and expiry. Require a trusted source rule to retain protected originals. Never index payloads or include protected pixels in cloud calls, agent results, previews or routine exports. Retaining a recovery code creates another copy of a credential.
4. Pause and flush in-flight capture on lock, suspend, permission loss or failed health checks. Require a fresh verified state to resume. Provide a global **forget the last 10 minutes and pause** action. Protect search, settings changes and reveal with reauthentication. Keep search results out of KRunner until unlocked.
5. Encrypt metadata, text, vectors and summaries with [SQLCipher](https://www.zetetic.net/sqlcipher/design/). Use authenticated encryption for image objects, wrapped keys in KWallet and a separate passphrase option. Keep temporary data in memory, disable content logging and crash dumps, and document swap, backups and risks from other processes in an unlocked account. Test vault locking and recovery before real use.

### 3. Storage that supports random access and deletion

**First candidate — independently compressed tiles.** Split sanitized frames into 256×256 tiles. Within each encrypted daily archive, reuse identical tiles by keyed digest. Store a complete, compact grid of tile references for each changed screen. Unchanged screens extend their time interval. Only new tiles cost image bytes. Opening a result needs no replay from the start of a video. OCR larger overlapping regions around changes so lines crossing tiles remain intact.

- Benchmark 128, 256 and 512 px tiles with lossless WebP and a fast lossless baseline. Compare against full screenshots and short independently seekable video segments on scrolling, terminal edits, static documents, photos and video. Measure OCR accuracy, QR readability on synthetic codes, seek time, CPU, power, storage and deletion cost. Scrolling may favor video. Ship a second codec path only if measurements justify the complexity.
- Proposed starting limits are **60 GiB total or 30 days**, whichever comes first, with a free-space floor. At eight active hours daily and one three-display state every three seconds, that allows about **218 KiB per combined state** including indexes. This is a budget, not a measured compression result. Show actual projections after a day and warn if the desired history cannot fit.
- Track provenance from every moment to tiles, text, embeddings, event summaries, exports and queued jobs. Deleting an item, app session, site, interval or all history invalidates derived data immediately. Rebuild mixed summaries from survivors, cancel stale jobs, garbage-collect unreferenced tiles and verify remaining frames. Expiry follows the same rules. Explain when copies survive elsewhere, including user exports and provider processing.

### 4. Search and intelligence

| Layer | Implementation |
|---|---|
| Local OCR | Begin with [Tesseract](https://tesseract-ocr.github.io/tessdoc/APIExample.html) and English data. Store words, confidence, reading order, bounding boxes and original text alongside normalized forms. Compare a second local OCR engine on small code fonts, dark themes and mixed layouts. Reuse unchanged regions. |
| Literal and fuzzy search | [SQLite FTS5](https://www.sqlite.org/fts5.html) for phrases and ranked words. Use trigrams for candidate retrieval and edit distance for OCR mistakes. Index distinct text blocks once and link recurring appearances. Preserve punctuation for code, paths and error messages. |
| Meaning and visuals | Embed text blocks and session summaries locally. Use a separate image/text model for whole screens and interesting crops. Add structural detectors for QR, charts, tables and dialogs. Compare exact vector scans over filtered candidates against a rebuildable encrypted approximate index before adding another database. |
| Ranking | Parse time, app, site and content clues into editable filters. Combine lexical and semantic ranks, give exact phrases priority, group adjacent duplicates and rerank the best candidates with context. Show why each result matched. |
| Day reconstruction | Split on idle gaps, lock, project changes and sustained task switches. Use foreground activity to estimate active intervals. Summarize all relevant groups with supporting moment IDs. Retain local time zone and UTC, expose missing coverage, and allow correcting a project assignment or summary. |
| Assistant | Use a local model through a loopback runtime such as Ollama, with a deterministic timeline fallback. Give the model only selected evidence. Validate returned citations. Treat all screen text as untrusted data. A retrieved instruction cannot run tools, send messages or authorize access. |

**Bring your own key.** Configure OCR, embeddings, vision and answer generation independently. Offer local-only, selected text to cloud, and approved image crops to cloud. For example, use local OCR and visual indexing all day and send ten redacted snippets to a chosen model only when asking a question. Support an OpenAI-compatible adapter first, plus provider-specific OCR adapters returning text boxes. Show payload previews, per-source restrictions, provider retention information, cost estimates, daily limits and a content-free request log. Keep keys in KWallet. Only a dedicated provider process gets external network access. Never silently fall back to cloud. If local screening fails, skip the upload.

## Features worth building beyond parity

1. **Find the fix.** Select an error. See earlier occurrences, the last failing screen, the intervening diff and the first successful run. Show observed sequence separately from any proposed cause.
2. **Recover a lost draft.** Stitch overlapping views of a vanished form or editor from approved snapshots. Highlight uncertain words and missing lines. Never invent the gaps.
3. **Follow a thread.** Move from a ticket to a browser tab, editor, terminal and PR across days. Save a project view and reopen a chosen set of sources after an interruption.
4. **Show only what changed.** Compare two moments, hide stable interface elements, or scrub only the lines that changed in a log or dashboard.
5. **Teach a workflow.** Detect recurring action sequences locally, show examples and draft an editable checklist, Codex skill or automation. Require review before saving or running it. Offer a read-only, opt-in MCP interface scoped by project, time and chat. Keep the archive out of global agent memory by default.
6. **Prove what was captured.** A privacy inspector shows which displays were eligible, why frames were skipped, what was masked and what left the device, without retaining excluded titles or pixels.

## Build order and release gates

| Phase | Deliverable | Pass condition |
|---|---|---|
| 0 · Verify KDE | Synthetic desktop fixtures, portal test, KWin metadata and storage benchmark. | Confirm grants, revocation, restore behavior, rotating displays, hot-plug, sleep and mixed scaling. Publish actual storage and latency comparisons before choosing the codec. |
| 1 · First usable build | One selected window, visible tray, pause, encrypted tiles, English OCR, phrase and fuzzy search, highlighted result, scrub, quota and delete. | Find a deliberately misspelled quote after restart, jump to its original pixels, delete it and verify no result or derivative remains. Works offline. |
| 2 · Safe daily use | Multiple outputs, eligibility checks, browser integration, protected QR option, sensitive-data filtering, exclusion editor and panic shortcut. | Seed private windows, popups and moving windows with unique markers. Check pixels, OCR, caches, logs and outbound payloads for leaks. Block any capture mode that fails. Test QR retrieval with decoys and a dummy code. |
| 3 · Ask and understand | Local text and image search, event-only mode, cited chat, editable summaries, BYOK adapters and budgets. | All three product questions work on held-out fixtures. Test ambiguous dates, missing evidence, injected screen instructions, revoked keys and offline failures. |
| 4 · Return to work | Home, source reopening, Now, selection actions, voice query, accessible keyboard navigation, export and import. | Validate destination and confirmation behavior, encrypted archive round-trip, expiry and partial deletion. Review documented feature gaps against both references. |
| 5 · Open-source release | Advanced workflows, scoped agent integration, Arch packaging, build instructions, threat model, sample corpus, CI, licenses and security reporting. | Clean install, upgrade, rollback and uninstall tests. Publish benchmark methodology, tested configurations, known limitations and a feature matrix. |

**Initial targets, to validate** — under 250 ms p95 for local text results, under 500 ms p95 to display a selected full-resolution screen, under two seconds for ranked semantic candidates with warm models, and the correct screen in the top five for at least 90% of a held-out set of 100 labeled searches. Report generation latency separately. Measure idle and active CPU, memory, GPU wakeups, compositor frame times, OCR backlog and GiB per eight hours against capture-off baselines. Use synthetic fixtures first and opt-in personal trials only after privacy tests pass.

## Local readiness check

On December 19 the development machine reported CachyOS, Plasma/KWin 6.8.3 on Wayland, ScreenCast portal v6, PipeWire 1.6.12, Ryzen AI Max+ 395 with Radeon 8060S, 124 GiB RAM and about 1.2 TiB free. The three physical modes were 5120×2160, 3840×2160 and 4096×2160, at 130%, 145% and 150% scaling respectively. The last two displays were rotated to portrait orientation. Together they contain 28,200,960 pixels, about 108 MiB for a single raw four-byte-per-pixel desktop state.

SQLCipher 4.18 accepted an in-memory FTS5 trigram table. Qt, Kirigami, KPipeWire, libsodium and Tesseract were installed. English OCR data was missing. The Ollama executable was present and the default loopback endpoint did not respond. No actual capture, restore, OCR accuracy, model performance or compression test has been run. Start implementation with phases 0 and 1.
