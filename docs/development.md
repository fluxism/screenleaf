# Developing Screenleaf

[Overview](../README.md) · [User guide](guide.md) · [Original proposal](../PLAN.md)

Run commands from the repository root after completing [setup](guide.md#install). The proposal includes research ideas beyond the current release.

## Internals

| Area | Source |
|---|---|
| Qt 6 / PySide6 shell, tray and bundled WebEngine UI | [app.py](../screenleaf_app/app.py), [ui](../screenleaf_app/ui), [service.py](../screenleaf_app/service.py) |
| Portal, PipeWire/GStreamer, KWin, AT-SPI | [capture.py](../screenleaf_app/capture.py), [context.js](../screenleaf_app/context.js), [activity.py](../screenleaf_app/activity.py) |
| Source eligibility, Tesseract TSV, local screening | [privacy.py](../screenleaf_app/privacy.py) |
| SQLCipher, tile deduplication and expiry | [store.py](../screenleaf_app/store.py) |
| FTS5, trigram candidates, per-word fuzzy ranking, ONNX and time parsing | [search.py](../screenleaf_app/search.py) |
| Outbound review and stateless provider subprocess | [intelligence.py](../screenleaf_app/intelligence.py), [provider.py](../screenleaf_app/provider.py) |
| Desktop logging and fatal signal reports | [diagnostics.py](../screenleaf_app/diagnostics.py) |
| Scoped Unix socket and MCP stdio | [broker.py](../screenleaf_app/broker.py), [mcp.py](../screenleaf_app/mcp.py) |

The UI runs local assets with an off-the-record profile and a restricted web channel. There is no HTTP dashboard. Capture and OCR use worker threads and subprocesses. Cloud requests go through a separate provider program. There is no OS-enforced network sandbox. Further reading includes [Computer History](https://learn.chatgpt.com/docs/customization/computer-history), [XDG ScreenCast](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html), [KWin scripting](https://develop.kde.org/docs/plasma/kwin/api/) and [OpenAI Responses](https://developers.openai.com/api/docs/quickstart).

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

The portal test saves settings during capture and processes pending disconnect events to check that the application stays open. The diagnostics tests check file permissions, rotation and exception handling. See [Diagnosing a crash](guide.md#diagnosing-a-crash) for log locations.

Local checks covered encryption, reconstruction, deletion, private source suppression, QR masking and protected backup omission, OCR, text retrieval, date filters, workflows, AI citation rejection and a real stdio MCP handshake with revocation. GUI checks exercised navigation, inspection, QR filtering, comparison, a day brief and lock. Virtual KWin tests exercised activity-only, one window and two displays. Separate live OpenAI smoke tests used invented material for text answers, image OCR and embeddings. The automated tests require no cloud account.

## Build Linux releases

On an x86_64 Arch build host with Git, makepkg, fakeroot, bsdtar, rpmbuild and dpkg-deb, run `./packaging/build.sh` from a checkout. If dpkg-deb is unavailable the builder uses Docker with the Debian 13 slim image for that step. The script packages HEAD by default. Pass a commit or tree ID to build a specific snapshot. Uncommitted files are excluded.

The builder stages the application once using PKGBUILD. It skips local runtime dependency checks because the target package managers install those dependencies. The DEB and RPM use the same files under `/opt/screenleaf` and the same command links as the Arch package. The tarball contains the full source tree. Release builds require GnuPG, gpgv, RPM 6 with rpmsign and rpmkeys, and the Screenleaf signing key available through gpg-agent. Keep the secret key and its passphrase outside the checkout and CI. Provide apt-ftparchive and createrepo_c on the host or build the offline indexing container first.

```bash
docker build -t screenleaf-index:local - < packaging/repositories.Dockerfile
./packaging/build.sh HEAD
./packaging/release.sh verify dist/0.2.2
```

For a local test without the signing key, run `./packaging/build.sh HEAD --unsigned`. These outputs go to a separate `dist/<version>-unsigned/` directory. Each build requires a fresh destination.

Signed builds in `dist/<version>/` include a signed RPM, detached signatures for all four packages, signed SHA-256 checksums and the public key. The build checks these against the pinned fingerprint and verifies the APT and RPM repository signatures before copying the results. Refresh the example version for each release. Check that the distribution and browser versions match and test both installers in fresh environments after changing either lockfile. Keep the single source dependency (srt) and its build tools hash-pinned.

Publish the top-level files as assets on the matching signed Git tag after tests pass. In a separate checkout of the `packages` branch, copy the contents of `repositories/` to the root. Keep previous versioned packages and content-addressed metadata available while cached indexes expire. Inspect the changes and push a normal commit. Test APT and DNF using the [public installation instructions](guide.md#package-repositories) and verify the downloaded packages match the release hashes. Keep an offline encrypted key backup and the revocation certificate. Renew the signing key before expiry and update the public key files and documented key hash together.

Install each native package in a disposable target system and run `screenleaf-setup --desktop` as a regular user. Run `/opt/screenleaf/packaging/smoke-test.sh` to check the system bindings, GStreamer pipeline, OCR, search and encrypted archive. For the extracted tarball, use `./setup.sh` and `./packaging/smoke-test.sh`. Open the demo separately to check Qt WebEngine. These checks use fictional data. Test actual capture in a disposable Plasma session as described above.

## Synthetic measurements

On a Ryzen AI Max+ 395, 32 generated 1120×650 frames produced the following compressed image payloads. These exclude database overhead, thumbnails, text and vectors.

| Scenario | 128 px tiles | 256 px tiles | 512 px tiles | Full WebP | Lossless RGB H.264, GOP 8 |
|---|---:|---:|---:|---:|---:|
| Small edits | 54 KiB | 78 KiB | 176 KiB | 511 KiB | 259 KiB |
| Scroll | 466 KiB | 503 KiB | 474 KiB | 476 KiB | 449 KiB |

The build keeps a 256 px grid for direct seeks and deletion with fewer references than the 128 px grid. The video path is benchmark-only. Measure the actual archive size on your displays before setting retention.

In a small retrieval experiment with one simulated OCR error in roughly a third of examples, the original combined ranker returned the right item in the top five 85/100 times. Scoring each word separately improved this to 100/100 on the same corpus. An alternate corpus with changed names and typo locations scored 98/100 hybrid and 100/100 lexical. Warm p95 engine times on the alternate set were 4.12 ms hybrid, 0.82 ms lexical and 1.78 ms to reconstruct a frame. These small synthetic tests cannot predict everyday search quality, full desktop latency, battery use or 30-day storage.

## License and contributions

[GPL-3.0-or-later](../LICENSE). Bundled [Lucide icons](../screenleaf_app/ui/LUCIDE-LICENSE) have their own license. Optional models are fetched separately from [MiniLM](https://huggingface.co/Xenova/all-MiniLM-L6-v2), [CLIP](https://huggingface.co/Xenova/clip-vit-base-patch32), [Vosk](https://alphacephei.com/vosk/models) and [Tesseract](https://github.com/tesseract-ocr/tessdata_fast). Review the corresponding licenses before redistribution.

Use invented data in issues, screenshots and tests. Include your Plasma, portal and package versions and a minimal reproduction. Report sensitive issues privately to the repository owner. Never attach a real archive, private screenshot, API key, restore token or passphrase.
