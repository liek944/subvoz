# Mirada — Architecture, Hardening & Feature Progress

Tracking Round 1 (bilingual UI, reliability, security, polish), Round 2 (offline word tracking), and Round 3 (dual-mode interview & cue-card HUD) milestones from [SPEC.md](SPEC.md) under [AGENTS.md](AGENTS.md) rules.

---

## Baseline Verification
- **Test Regression Baseline:** 116/116 tests passing across 10 test suites (`tests/test_aligner.py`, `tests/test_audio.py`, `tests/test_config.py`, `tests/test_emoji.py`, `tests/test_geometry.py`, `tests/test_gui_smoke.py`, `tests/test_interview.py`, `tests/test_remote.py`, `tests/test_speech.py`, `tests/test_speech_models.py`) via `PYTHONPATH="src:$HOME/.local/share/mirada/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v` (and `74 passed, 3 skipped` in pure-Python `PYTHONPATH="src" pytest -v` without PySide6/sounddevice).
- **Lint & Script Status:** `ruff check .` passing with 0 errors; Qt-free import check passing across all 8 Qt-free modules (`config.py`, `audio.py`, `geometry.py`, `i18n.py`, `aligner.py`, `speech_models.py`, `speech.py`, `interview.py`); `node --check` passing on generated ES/EN remote `<script>`.
- **Desktop & AppStream Metadata:** `desktop-file-validate data/mirada.desktop` and `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` passing (`v0.5.0` release parity preserved; subsequent additions listed under `CHANGELOG.md` `## Sin publicar`).
- **Prior Releases:** `v0.1.0`–`v0.4.1` (`main` at `de102aa`); `v0.5.0` (`69364c2`); `SPEECH-01` (`4c7e584`) & `SPEECH-02`; upstream merge `b1d52ce` (color emoji fallback, experimental macOS support, VPN LAN IP selection); `INT-01` (`bd383cc`) & `INT-02` completed.
- **Active Roadmap:** Round 1 **5/5 COMPLETED** (`I18N-01`, `HARDEN-01`–`HARDEN-04`); Round 2 **2/2 COMPLETED** (`SPEECH-01`, `SPEECH-02`); Round 3 **2/3 COMPLETED** (`INT-01`, `INT-02` `COMPLETED`; `INT-03` `PLANNED`).

---

## Work Package Roadmap (from SPEC.md)

| Priority | ID | Work Package | Findings | Status | Target Deliverables | Verification Target |
| :---: | :---: | :--- | :---: | :---: | :--- | :--- |
| **1** | **I18N-01** | **Bilingual UI (`es`/`en`) Finalization, Lint Fix & Docs Sync (Effort: S)** | #1, #6 | `COMPLETED` | `src/mirada/i18n.py`<br>`src/mirada/config.py`<br>`src/mirada/app.py`<br>`src/mirada/prompter.py`<br>`src/mirada/settings.py`<br>`src/mirada/remote.py`<br>`tests/test_config.py`<br>`tests/test_gui_smoke.py`<br>`tests/test_remote.py`<br>`README.md`<br>`README.en.md`<br>`CONTRIBUTING.md`<br>`CHANGELOG.md` | Clean `ruff check .` (0 errors) + `43/43` pytest tests across 5 suites + clean `desktop-file-validate` & `appstreamcli validate --no-net`; branch `feat/I18N-01-bilingual-es-en-polish` |
| **2** | **HARDEN-01** | **Prompter Lifecycle, Color Sanitization & Audio Thread Safety (Effort: M)** | #2, #3, #4, #11 | `COMPLETED` | `src/mirada/prompter.py`<br>`src/mirada/audio.py`<br>`src/mirada/config.py`<br>`src/mirada/settings.py`<br>`tests/test_audio.py`<br>`tests/test_config.py`<br>`tests/test_gui_smoke.py` | Clean `Prompter` screen-signal disconnect on close, `None` screen guard, `notch_height` max `1200`, lock-free `VoiceMeter.feed()` snapshot, `#RRGGBB` validation & HTML escaping; `ruff check .` + `48/48` pytest tests; branch `fix/HARDEN-01-lifecycle-colors-audio-race` |
| **3** | **HARDEN-02** | **Atomic Script I/O, Error Dialogs, Live Voice Settings & Idle Efficiency (Effort: M)** | #5, #8, #9, #12 | `COMPLETED` | `src/mirada/app.py`<br>`src/mirada/prompter.py`<br>`src/mirada/i18n.py`<br>`tests/test_gui_smoke.py` | Atomic dirty-checked `guion.md` autosave, `OSError`-safe open/save dialogs, live `VoiceMeter` reconfigure in Settings, `max_offset()` scroll clamp, remote-gated `state_timer`; `ruff check .` + `53/53` pytest tests; branch `fix/HARDEN-02-atomic-io-voice-idle` |
| **4** | **HARDEN-03** | **Remote Control Error Honesty, Token Permissions & Disconnect UX (Effort: S)** | #7, #10, #14 | `COMPLETED` | `src/mirada/remote.py`<br>`src/mirada/app.py`<br>`src/mirada/config.py`<br>`src/mirada/i18n.py`<br>`tests/test_remote.py`<br>`tests/test_config.py`<br>`tests/test_gui_smoke.py` | Distinct `RemoteBridge.error` vs URL, `0o600` `config.json` permissions (`0o700` dir), remote web UI disconnect notice, `pytest.importorskip` in `test_remote.py`; `ruff check .` + `57/57` pytest tests (`37 passed, 2 skipped` without PySide6); branch `fix/HARDEN-03-remote-ux-and-security` |
| **5** | **HARDEN-04** | **Prompter Rendering Polish & Release Readiness (`v0.5.0`) (Effort: S)** | #13, release | `COMPLETED` | `src/mirada/prompter.py`<br>`src/mirada/app.py`<br>`src/mirada/config.py`<br>`src/mirada/remote.py`<br>`src/mirada/settings.py`<br>`src/mirada/__init__.py`<br>`CHANGELOG.md`<br>`data/io.github.jleiva831.mirada.metainfo.xml`<br>`tests/test_gui_smoke.py` | Clipped `QLinearGradient` fade in `paintEvent`, unused legacy aliases removed, `v0.5.0` version/AppStream/CHANGELOG parity, clean `ruff check .`, `58/58` pytest tests (`37 passed, 2 skipped` without PySide6), `uv build`, `desktop-file-validate`, `appstreamcli validate --no-net`; branch `chore/HARDEN-04-render-polish-release` |
| **R2-1** | **SPEECH-01** | **Offline Streaming Word-Tracking & Script Alignment (`sherpa-onnx`, Effort: L)** | — | `COMPLETED` | `pyproject.toml`<br>`src/mirada/config.py`<br>`src/mirada/aligner.py`<br>`src/mirada/speech_models.py`<br>`src/mirada/audio.py`<br>`src/mirada/speech.py`<br>`src/mirada/prompter.py`<br>`src/mirada/settings.py`<br>`src/mirada/app.py`<br>`src/mirada/i18n.py`<br>`install.sh`<br>`tests/test_aligner.py`<br>`tests/test_speech_models.py`<br>`tests/test_speech.py`<br>`tests/test_audio.py`<br>`tests/test_config.py`<br>`tests/test_gui_smoke.py`<br>`README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md` | `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`86 passed` across 8 suites), `PYTHONPATH="src" pytest -v` (`59 passed, 2 skipped`), Qt-free import check on all 7 Qt-free modules, `desktop-file-validate` & `appstreamcli validate --no-net`, `bash -n install.sh`; branch `feat/SPEECH-01-word-tracking` |
| **R2-2** | **SPEECH-02** | **Word-Tracking Layout, Alignment Performance & Cleanup Hardening (Effort: M)** | #15, #16, #17, #18, #19 | `COMPLETED` | `src/mirada/prompter.py`<br>`src/mirada/aligner.py`<br>`src/mirada/speech.py`<br>`src/mirada/app.py`<br>`src/mirada/settings.py`<br>`tests/test_aligner.py`<br>`tests/test_speech.py`<br>`tests/test_gui_smoke.py` | Fixed manual-jump `relayout()` snap-back, collapsed-space/UTF-16 `word_y` drift, and off-script `feed_partial()` O(N²) stalls; deduplicated `word_index_for_block` / double-seek and removed dead fields; `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`90 passed`), `PYTHONPATH="src" pytest -v` (`61 passed, 2 skipped`), Qt-free import check, `desktop-file-validate`, `appstreamcli validate --no-net`; branch `fix/SPEECH-02-word-tracking-hardening` |
| **R3-1** | **INT-01** | **Multi-Tab Interview Decks, Isolated Notch Cue-Cards & Tabbed Phone Remote (Effort: L)** | — | `COMPLETED` | `src/mirada/config.py`<br>`src/mirada/interview.py`<br>`src/mirada/app.py`<br>`src/mirada/settings.py`<br>`src/mirada/prompter.py`<br>`src/mirada/remote.py`<br>`src/mirada/i18n.py`<br>`tests/test_interview.py`<br>`tests/test_config.py`<br>`tests/test_remote.py`<br>`tests/test_gui_smoke.py`<br>`README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md` | `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`109 passed` across 10 suites), `PYTHONPATH="src" pytest -v` (`70 passed, 3 skipped`), Qt-free 8/8 import check, `desktop-file-validate`, `appstreamcli validate --no-net`, `node --check` on ES/EN remote JS; branch `feat/INT-01-interview-tabs-cards-remote` |
| **R3-2** | **INT-02** | **STAR Scenario Builder, Competency Tag Matrix, Beat Stepper & Answer Timer (Effort: M)** | — | `COMPLETED` | `src/mirada/config.py`<br>`src/mirada/interview.py`<br>`src/mirada/app.py`<br>`src/mirada/settings.py`<br>`src/mirada/prompter.py`<br>`src/mirada/remote.py`<br>`src/mirada/i18n.py`<br>`tests/test_config.py`<br>`tests/test_interview.py`<br>`tests/test_remote.py`<br>`tests/test_gui_smoke.py`<br>`README.md`, `README.en.md`, `CHANGELOG.md` | `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`116 passed` across 10 suites), `PYTHONPATH="src" pytest -v` (`74 passed, 3 skipped`), Qt-free 8/8 import check, `node --check` on ES/EN remote JS, `desktop-file-validate`, `appstreamcli validate --no-net`; branch `feat/INT-02-star-cards-tags-timer` |
| **R3-3** | **INT-03** | **Offline Voice Beat Tracking for Interview Cards (`sherpa-onnx`, Effort: M)** | — | `PLANNED` | `src/mirada/interview.py`<br>`src/mirada/speech.py`<br>`src/mirada/app.py`<br>`src/mirada/prompter.py`<br>`src/mirada/remote.py`<br>`src/mirada/i18n.py`<br>`tests/` | Qt-free `BeatMatcher`, cached-recognizer card switching, live beat check-offs in HUD & remote, graceful fallback, full lint/test/metadata gates; branch `feat/INT-03-offline-voice-beat-tracking` |

---

## Detailed Work Package Checklists

### Work Package 1: I18N-01 — Bilingual UI (`es`/`en`) Finalization, Lint Fix & Docs Sync
- **Status:** [x] **COMPLETED** (Priority 1 • Effort: S • Branch: `feat/I18N-01-bilingual-es-en-polish`)
- **Verification:** `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`43/43` passed across 5 suites), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), Qt-free import check on `config.py`, `audio.py`, `geometry.py`, `i18n.py` (ok).
- **Tasks**:
  - [x] Create Qt-free `src/mirada/i18n.py` (`LANGUAGES`, `LANG_CODES`, `TEXTS`, `tr()`) with full Spanish (`es`) and English (`en`) UI, help, sample script, and remote strings.
  - [x] Persist and sanitize `"language"` in `src/mirada/config.py` and wire dynamic UI/remote translation across `app.py`, `settings.py`, `prompter.py`, and `remote.py`.
  - [x] Add i18n placeholder-parity, GUI language-switching, and English remote tests in `tests/test_config.py`, `tests/test_gui_smoke.py`, and `tests/test_remote.py` (`43/43` passing across 5 suites).
  - [x] Fix `UP038` lint errors in `src/mirada/config.py:L90,L98` (`isinstance(..., int | float)`) so `ruff check .` passes cleanly.
  - [x] Update `README.en.md`, `README.md`, `CONTRIBUTING.md`, and `CHANGELOG.md` to reflect bilingual UI support and current module layout (`geometry.py`, `i18n.py`).
  - [x] Verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v`, `desktop-file-validate`, and `appstreamcli validate --no-net`, then commit on branch.

### Work Package 2: HARDEN-01 — Prompter Lifecycle, Color Sanitization & Audio Thread Safety
- **Status:** [x] **COMPLETED** (Priority 2 • Effort: M • Branch: `fix/HARDEN-01-lifecycle-colors-audio-race`)
- **Verification:** `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`48/48` passed across 5 suites), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), Qt-free import check on `config.py`, `audio.py`, `geometry.py`, `i18n.py` (ok).
- **Tasks**:
  - [x] Replace undisconnected screen-signal lambdas in `src/mirada/prompter.py` with bound slots and disconnect all `QGuiApplication`/`QScreen` signals in `closeEvent()`.
  - [x] Guard `target_screen()` callers in `prompter.py` and `settings.py` against `None`, and align `SettingsDialog.nh` max with `RANGES["notch_height"]` (`1200`).
  - [x] Snapshot `samples = self._samples` in `VoiceMeter.feed()` (`src/mirada/audio.py`) to eliminate the callback/UI race with `end_capture()`.
  - [x] Validate `text_color` / `accent_color` as `#RRGGBB` in `config.sanitize()` and HTML-escape color values in `Prompter.build_doc()`.
  - [x] Add unit & GUI smoke regression tests and verify `ruff check .` + `QT_QPA_PLATFORM=offscreen pytest -v`.

### Work Package 3: HARDEN-02 — Atomic Script I/O, Error Dialogs, Live Voice Settings & Idle Efficiency
- **Status:** [x] **COMPLETED** (Priority 3 • Effort: M • Branch: `fix/HARDEN-02-atomic-io-voice-idle`)
- **Verification:** `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`53/53` passed across 5 suites), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), Qt-free import check on `config.py`, `audio.py`, `geometry.py`, `i18n.py` (ok).
- **Tasks**:
  - [x] Make `MainWindow.save_internal()` write `guion.md` atomically via `.md.tmp` + `replace()` and skip unchanged disk writes with a `_dirty` flag.
  - [x] Catch `OSError` in `MainWindow.open_file()` / `save_file()` and display localized error dialogs/status feedback.
  - [x] Reconfigure `self.voice` (start/stop/restart device) inside `MainWindow.open_settings()` when the prompter is open.
  - [x] Extract `Prompter.max_offset()` and clamp `handle_remote("fwd")` and `wheelEvent()` scrolling to `[0.0, max_offset()]`.
  - [x] Run `MainWindow.state_timer` only when remote control is enabled.
  - [x] Add regression tests and verify `ruff check .` + `QT_QPA_PLATFORM=offscreen pytest -v`.

### Work Package 4: HARDEN-03 — Remote Control Error Honesty, Token Permissions & Disconnect UX
- **Status:** [x] **COMPLETED** (Priority 4 • Effort: S • Branch: `fix/HARDEN-03-remote-ux-and-security`)
- **Verification:** `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`57/57` passed across 5 suites; `37 passed, 2 skipped` without PySide6), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), Qt-free import check on `config.py`, `audio.py`, `geometry.py`, `i18n.py` (ok), `node --check` on generated ES/EN remote `<script>` (ok).
- **Tasks**:
  - [x] Track `RemoteBridge.error` separately from the returned URL and render port-bind failures honestly in `MainWindow.show_help()` and `update_status()`.
  - [x] Enforce `0o600` file permissions on `config.json` in `config.save_conf()` so `remote_token` is protected on multi-user Linux systems.
  - [x] Display a localized disconnected notice in the embedded remote HTML page when `/api/state` polling fails.
  - [x] Use `pytest.importorskip("PySide6.QtCore")` in `tests/test_remote.py`, add regression tests, and verify `ruff check .` + `QT_QPA_PLATFORM=offscreen pytest -v`.

### Work Package 5: HARDEN-04 — Prompter Rendering Polish & Release Readiness (`v0.5.0`)
- **Status:** [x] **COMPLETED** (Priority 5 • Effort: S • Branch: `chore/HARDEN-04-render-polish-release`)
- **Verification:** `ruff check .` (0 errors), `QT_QPA_PLATFORM=offscreen pytest -v` (`58/58` passed across 5 suites; `37 passed, 2 skipped` without PySide6), `uv build` (`mirada-0.5.0.tar.gz` + `mirada-0.5.0-py3-none-any.whl` ok), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), version parity check (`0.5.0` across `__init__.py`, `CHANGELOG.md`, and AppStream XML ok), Qt-free import check on `config.py`, `audio.py`, `geometry.py`, `i18n.py` (ok). Not checked: `shellcheck` (not installed locally; no packaging scripts changed).
- **Tasks**:
  - [x] Replace the 30-strip bottom fade loop in `Prompter.paintEvent()` with a single `QLinearGradient` clipped to the rounded background `QPainterPath` and add corner-clipping smoke test.
  - [x] Audit legacy constants (`HELP`, `SAMPLE`, `REMOTE_PAGE`) and `SettingsDialog` live calibration language behavior: removed unused aliases and documented fixed-until-accepted dialog language in `SettingsDialog`.
  - [x] Synchronize `src/mirada/__init__.py:__version__`, `CHANGELOG.md`, and `data/io.github.jleiva831.mirada.metainfo.xml` for `v0.5.0`, and verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v`, `uv build`, `desktop-file-validate`, and `appstreamcli validate --no-net`.

### Work Package 6 (Round 2): SPEECH-01 — Offline Streaming Word-Tracking & Script Alignment
- **Status:** [x] **COMPLETED** (Round 2 • Priority 1 • Effort: L • Branch: `feat/SPEECH-01-word-tracking`)
- **Verification:** `ruff check .` (0 errors), `PYTHONPATH="src:$HOME/.local/share/mirada/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v` (`86 passed` across 8 suites), `PYTHONPATH="src" pytest -v` (`59 passed, 2 skipped` without PySide6/sounddevice), Qt-free import check (`mirada.config`, `mirada.audio`, `mirada.geometry`, `mirada.i18n`, `mirada.aligner`, `mirada.speech_models`, `mirada.speech` ok), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), `bash -n install.sh` (ok), `bash install.sh --bogus` (exits 2 without modifying `~/.local`). Not checked: `shellcheck` (not installed locally).
- **Tasks**:
  - [x] Add `voice_mode` and `speech_lang` to `src/mirada/config.py` + `speech` optional extra (`sherpa-onnx>=1.12`) to `pyproject.toml`, with unit tests (`tests/test_config.py`).
  - [x] Implement Qt-free `src/mirada/aligner.py` (`ScriptWord`, `normalize_word`, `tokenize_script`, `word_similarity`, `ScriptAligner`) with unit tests (`tests/test_aligner.py`).
  - [x] Implement Qt-free `src/mirada/speech_models.py` (EN/ES catalog, XDG storage, HTTPS-only/SHA-256 download, TarSlip-safe extraction, cancel/delete) with unit tests (`tests/test_speech_models.py`).
  - [x] Add lock-free audio sink to `VoiceMeter` (`src/mirada/audio.py`) and implement Qt-free `src/mirada/speech.py` (`WordTracker` with bounded queue, cached recognizer, pause/seek thread safety) with unit tests (`tests/test_audio.py`, `tests/test_speech.py`).
  - [x] Wire word-to-Y mapping, smooth easing, manual seek sync, and status rendering into `src/mirada/prompter.py` with offscreen GUI smoke tests (`tests/test_gui_smoke.py`).
  - [x] Wire `SettingsDialog` (mode/language pickers + async model download/cancel/delete), `MainWindow` live tracking/fallback lifecycle, and bilingual `i18n.py` strings with GUI smoke tests (`tests/test_gui_smoke.py`).
  - [x] Add `--speech` flag to `install.sh`, update `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SPEC.md`, and `PROGRESS.md`, and run all verification gates.

### Work Package 7 (Round 2): SPEECH-02 — Word-Tracking Layout, Alignment Performance & Cleanup Hardening
- **Status:** [x] **COMPLETED** (Round 2 • Priority 2 • Effort: M • Branch: `fix/SPEECH-02-word-tracking-hardening`)
- **Verification:** `ruff check .` (0 errors), `PYTHONPATH="src:$HOME/.local/share/mirada/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v` (`90 passed` across 8 suites), `PYTHONPATH="src" pytest -v` (`61 passed, 2 skipped` without PySide6/sounddevice), Qt-free import check (`mirada.config`, `mirada.audio`, `mirada.geometry`, `mirada.i18n`, `mirada.aligner`, `mirada.speech_models`, `mirada.speech` ok), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok), 47×60 off-script aligner benchmark (`19.67 ms` identical / `63.64 ms` growing 1..60, down from `2.34 s`).
- **Tasks**:
  - [x] Add `self._following_word` state on `Prompter` (`src/mirada/prompter.py`) so `relayout()` only recomputes `_target_offset` from `_last_word_idx` when actively following spoken words (fixing snap-back after `jump_section()`, `wheelEvent()`, remote `fwd`/`back`, or live settings sync) (#15).
  - [x] Map `word_y` in `Prompter.relayout()` (`src/mirada/prompter.py`) by sequentially finding each `w.raw` inside collapsed `blk.text()` and converting to UTF-16 code units before calling `lineForTextPosition()`, fixing line drift on repeated spaces, tabs, and emojis (#16).
  - [x] Eliminate off-script real-time stalls by skipping unchanged partials in `WordTracker._worker` (`src/mirada/speech.py`) and advancing `ScriptAligner.feed_partial()` (`src/mirada/aligner.py`) past already-checked identical prefixes (`max(self._utt_consumed, full_common) + 1`) (#17).
  - [x] Deduplicate `word_index_for_block` into a single helper in `src/mirada/aligner.py`, remove redundant `seek_word` / double-seek plumbing from `MainWindow._configure_audio_tracking()` and `_on_prompter_voice_toggled()`, and replace direct writes to `prompter._target_offset` / `_last_word_idx` in `open_settings()` with `Prompter.sync_to_offset()` (#18).
  - [x] Remove unused `WordTracker.last_heard` (`src/mirada/speech.py`) and `SettingsDialog._dl_thread` (`src/mirada/settings.py`) fields and update affected assertions in `tests/test_speech.py` (#19).
  - [x] Add regression tests covering manual jump/scroll + `relayout()` (`move_camera`, `change_font`), wrapped paragraphs with double spaces and emojis, and off-script partial alignment performance/correctness; run full verification (`ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v`, `PYTHONPATH="src" pytest -v`, Qt-free import check, `desktop-file-validate`, `appstreamcli validate --no-net`) and commit on `fix/SPEECH-02-word-tracking-hardening`.

### Work Package 8 (Round 3): INT-01 — Multi-Tab Interview Decks, Isolated Notch Cue-Cards & Tabbed Phone Remote
- **Status:** [x] **COMPLETED** (Round 3 • Priority 1 • Effort: L • Branch: `feat/INT-01-interview-tabs-cards-remote`)
- **Verification:** `ruff check .` (0 errors), `PYTHONPATH="src:$HOME/.local/share/mirada/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v` (`109 passed` across 10 suites), `PYTHONPATH="src" pytest -v` (`70 passed, 3 skipped` without PySide6/sounddevice), Qt-free import check (`config.py`, `audio.py`, `geometry.py`, `i18n.py`, `aligner.py`, `speech_models.py`, `speech.py`, `interview.py` ok), `node --check` on generated ES/EN remote `<script>` (ok), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok).
- **Tasks**:
  - [x] Add `app_mode` (`teleprompter` | `interview`) and `interview_deck_file()` to `src/mirada/config.py`, with unit tests (`tests/test_config.py`).
  - [x] Implement Qt-free `src/mirada/interview.py` (dataclasses, Markdown card/tag/STAR parser, bilingual sample deck, atomic `0600` JSON persistence, remote state serializer) with comprehensive unit tests (`tests/test_interview.py`).
  - [x] Wire dual-mode `QStackedWidget` workspace (Teleprompter editor + multi-tab Interview deck editor with add/rename/delete tab, atomic dirty autosave, JSON/MD open/save, mode switcher in toolbar and `SettingsDialog`) in `src/mirada/app.py` and `src/mirada/settings.py`.
  - [x] Implement isolated cue-card mode, static display, tab/card switching without countdown, stealth blank/hide (`H`), and hotkeys/context menu in `src/mirada/prompter.py`.
  - [x] Upgrade `src/mirada/remote.py` (`COMMANDS` allowlist, dual-mode HTML/JS cockpit with tab pills, instant search, card selection, and hide/show toggle) and add full bilingual `es`/`en` translations in `src/mirada/i18n.py`.
  - [x] Add unit, remote, and offscreen GUI smoke tests (`tests/test_interview.py`, `tests/test_remote.py`, `tests/test_gui_smoke.py`), verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` (`109 passed`), `PYTHONPATH="src" pytest -v` (`70 passed, 3 skipped`), Qt-free 8/8 import check, `desktop-file-validate`, `appstreamcli validate --no-net`, and `node --check` on generated remote JS, update docs/specs, and commit on `feat/INT-01-interview-tabs-cards-remote`.

### Work Package 9 (Round 3): INT-02 — STAR Scenario Builder, Competency Tag Matrix, Beat Stepper & Answer Timer
- **Status:** [x] **COMPLETED** (Round 3 • Priority 2 • Effort: M • Branch: `feat/INT-02-star-cards-tags-timer`)
- **Verification:** `ruff check .` (0 errors), `PYTHONPATH="src:$HOME/.local/share/mirada/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v` (`116 passed` across 10 suites), `PYTHONPATH="src" pytest -v` (`74 passed, 3 skipped` without PySide6/sounddevice), Qt-free import check (`config.py`, `audio.py`, `geometry.py`, `i18n.py`, `aligner.py`, `speech_models.py`, `speech.py`, `interview.py` ok), `node --check` on generated ES/EN remote `<script>` (ok), `desktop-file-validate data/mirada.desktop` (ok), `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml` (ok).
- **Tasks**:
  - [x] Add `interview_view` (`card` | `stepper`) and `interview_target_sec` (`30..600`, default `120`) to `src/mirada/config.py` and `SettingsDialog`.
  - [x] Add STAR story template/builder UI (`StarCardDialog`, `format_star_card`) and cross-tab competency tag helpers (`deck_tag_index`, `all_deck_cards`, `deck_card_at`, workspace tag filter & jump bar) in `src/mirada/interview.py` and `src/mirada/app.py`.
  - [x] Add beat-stepper focus rendering (`S`/`Space`/`Shift+Space`/`Backspace`) and answer pacing timer (75%/100% visual cues, `T` reset, auto-reset on card/tab switch) in `src/mirada/prompter.py`.
  - [x] Add cross-tab tag filter chips (`card_jump`), beat step (`beat_next`/`beat_prev`), and `timer_reset` to `src/mirada/remote.py` and `src/mirada/i18n.py`, with full unit, remote, and offscreen GUI tests.

### Work Package 10 (Round 3): INT-03 — Offline Voice Beat Tracking for Interview Cards
- **Status:** [ ] **PLANNED** (Round 3 • Priority 3 • Effort: M • Branch: `feat/INT-03-offline-voice-beat-tracking`)
- **Tasks**:
  - [ ] Implement Qt-free `BeatMatcher` in `src/mirada/interview.py` (beat anchor extraction + monotonic fuzzy beat check-off tolerant of paraphrasing/off-script speech) with unit tests.
  - [ ] Integrate `WordTracker` beat-tracking lifecycle for Interview mode (instant stream reset on card switch reusing cached recognizer, graceful fallback to manual mode) in `src/mirada/speech.py`, `src/mirada/app.py`, and `src/mirada/prompter.py`.
  - [ ] Surface live beat check-off state in the notch HUD and remote UI with full unit and offscreen GUI smoke tests.
