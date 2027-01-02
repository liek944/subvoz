# Subvoz — Architecture, Audit & Hardening Specification
**Updated:** 2027-01-02 (Rounds 1–4, `REBRAND-01`, & `UI-01` Completed; Round 5 Active — `REMOTE-01`–`REMOTE-02` `PLANNED`)  
**Baseline Verified:** 145/145 tests passing across 10 suites (`PYTHONPATH="src:$HOME/.local/share/subvoz/venv/lib/python3.14/site-packages" QT_QPA_PLATFORM=offscreen pytest -v`; `90 passed, 3 skipped` in pure-Python `PYTHONPATH="src" pytest -v` without PySide6/sounddevice), `ruff check .` passing with 0 errors, `bash -n install.sh uninstall.sh` passing, `desktop-file-validate data/subvoz.desktop` passing, `appstreamcli validate --no-net data/io.github.liek944.subvoz.metainfo.xml` passing, Qt-free 8/8 import check passing, `node --check` + DOM diffing test on ES/EN remote `<script>` passing  
**Prior Releases / Cycles:** Evolved from Mirada (`v0.1.0`–`v0.5.0`, MIT); Round 1 (`I18N-01`, `HARDEN-01`–`HARDEN-04`); Round 2 (`SPEECH-01` `4c7e584`, `SPEECH-02`); upstream merge `b1d52ce` (color emoji fallback, experimental macOS support, VPN-safe LAN IP selection); Round 3 (`INT-01` `bd383cc`, `INT-02` `4e10ff7`, `INT-03` `bcea55c`); `REBRAND-01` (`8708447`, Subvoz `v0.1.0`); `162293e` (Subvoz dual-mode media refresh); Round 4 (`HARDEN-05` `3cabfb5`, `HARDEN-06` `47433ec`, `HARDEN-07` `adfc847`, `HARDEN-08` `cced569`); Round 5 (`UI-01` completed)  
**Active Roadmap:** Round 5 — Compact Settings & Multi-Transport Phone Remote + QR Code (`1/3 COMPLETED`: `UI-01` `COMPLETED`, `REMOTE-01`–`REMOTE-02` `PLANNED`; Rounds 1–4 & `REBRAND-01` COMPLETED)

---

## Executive Summary

**What this repo does:** Subvoz (evolved from Mirada, MIT) is a Linux (and experimental macOS) desktop teleprompter and dual-mode interview cue-card HUD (Python 3.10+ / PySide6 / NumPy / sounddevice, with optional `sherpa-onnx` offline speech recognition). In classic **Teleprompter** mode, it displays a continuous script in an always-on-top notch strip under the webcam or a floating window, advancing while the user speaks (volume or offline EN/ES word tracking) and jumping between `#` sections. In **Interview** mode, it adds multi-tab cue-card decks, isolated glanceable STAR scenario cards with competency tags and answer pacing, tabbed/searchable phone remote switching, and optional offline voice beat tracking. It ships via `install.sh` (`~/.local`), `.deb`, and self-updating `AppImage` packages, and performs a one-time non-destructive migration of legacy `~/.config/mirada` and `~/.local/share/mirada/models` user data.  
**Assumed runtime / load:** Single-user Linux desktop (X11 or Wayland via XWayland, plus experimental macOS Cocoa, single or multi-monitor layouts with top/bottom panels, optional PortAudio/ALSA/PipeWire microphone streaming ~47 chunks/s at 48 kHz / `blocksize=1024`, scripts and 5–50 card multi-tab interview decks, optional local phone remote over LAN Wi-Fi, USB tethering, Bluetooth PAN, or Tailscale polling every 2 s) targeting Debian 12/13, Ubuntu 22.04/24.04, Fedora, Arch, and generic x86_64 AppImage hosts.

**Verdict:** All Round 1–4 defects (`#1`–`#36`) and `UI-01` (`#39`) are resolved and all 145 tests and lint/metadata gates are green. Two Round 5 usability/connectivity gaps remain for real-world phone remote usage (`#37`–`#38`): `RemoteBridge.start()` computes only one static LAN IP at start time (hiding USB tethering, Bluetooth PAN, and Tailscale links that bypass ISP router AP/client isolation, and showing stale URLs across network switches), and Subvoz provides no QR code, one-click URL copy, or contextual firewall/dual-link guidance. Next build `REMOTE-01` and `REMOTE-02`.  
**Lean Opportunity:** Implement both multi-transport classification (`remote_transports.py`) and ISO/IEC 18004 Byte-mode QR encoding (`qr.py`) in ~400 lines of dependency-free, Qt-free stdlib Python (`0` new packages) and isolate the new Qt dialog in `remote_dialog.py` so `MainWindow` and `SettingsDialog` stay lean and zero background network polling runs when the dialog is closed.

---

## Architecture & Module Map

| Module / Path | Qt-Free | Responsibility & Key Contracts |
| :--- | :---: | :--- |
| `src/subvoz/config.py` | Yes | XDG paths (`~/.config/subvoz/{config.json,guion.md,interview_deck.json}`), shared `atomic_write_private()` (`0700`/`0600`), one-time non-destructive `migrate_legacy_config()` from `~/.config/mirada`, `DEFAULTS`, `RANGES`, `is_finite_number()`, `sanitize()`, atomic `save_conf()`, `load_conf()`, `parse_sections()`, `reading_minutes()`. |
| `src/subvoz/i18n.py` | Yes | Bilingual Spanish/English catalog (`LANGUAGES`, `LANG_CODES`, `TEXTS`, `tr()`). |
| `src/subvoz/geometry.py` | Yes | Pure screen math (`top_panel_height()`, `notch_rect()`, `intersection_area()`, `fit_floating()`, `CAMERA_PRESETS`) on `(x, y, w, h)` tuples. |
| `src/subvoz/audio.py` | Yes | Optional `numpy` + `sounddevice` import (`AUDIO_OK` fallback), `threshold_for()`, `sensitivity_for_threshold()`, P90 `calibrate()`, `rms_to_level()`, and `VoiceMeter` (PortAudio callback thread with optional lock-free non-blocking audio sink). |
| `src/subvoz/aligner.py` | Yes | Pure-Python script tokenizer (`ScriptWord`, `normalize_word()`, `tokenize_script()`), fuzzy edit-similarity, and monotonic sliding-window `ScriptAligner` immune to stray/noise words. |
| `src/subvoz/speech_models.py` | Yes | XDG data-dir model catalog (`~/.local/share/subvoz/models/`, one-time non-destructive `migrate_legacy_models()` from `~/.local/share/mirada/models/`, `MODELS` for `en`/`es` streaming Zipformer models), HTTPS + SHA-256 verified downloader with cancel/progress, and TarSlip-safe atomic extraction. |
| `src/subvoz/speech.py` | Yes | Optional `sherpa_onnx` import (`SPEECH_OK` fallback) and `WordTracker` daemon worker consuming audio chunks from a bounded queue, decoding streaming ASR, and updating `ScriptAligner`/`BeatMatcher`. |
| `src/subvoz/interview.py` | Yes | Round 3 interview deck model (`InterviewBeat`, `InterviewCard`, `InterviewTab`, `InterviewDeck`, `TagMatch`), Markdown card/tag/STAR parser (`parse_beat_line`), STAR template formatter (`format_star_card`), cross-tab tag index (`deck_tag_index`, `all_deck_cards`, `deck_card_at`), timer helpers (`format_duration`, `timer_zone`), bilingual sample deck, atomic `0600` `interview_deck.json` persistence, remote state serializer, and offline `beat_anchors` / `BeatMatcher`. |
| `src/subvoz/emoji.py` | Partial | Color-emoji probe (`is_colorful()` pure Python; `renders_in_color()` / `ensure_emoji_font()` lazy-import Qt) and bundled CBDT font fallback (`fonts/SubvozEmoji.ttf`, OFL-1.1). |
| `src/subvoz/macos.py` | Partial | Optional macOS Cocoa window-level helper (`float_above_menu_bar()` via `ctypes` Objective-C runtime; no-op on Linux/offscreen). |
| `src/subvoz/interview_ui.py` | No | Qt Interview workspace widget (`InterviewWorkspace(QWidget)` + `StarCardDialog(QDialog)`) managing multi-tab deck editors, STAR story insertion, competency tag filter/jump bar, and validated `.json`/`.md` open/save. |
| `src/subvoz/interview_hud.py` | No | Qt Interview HUD controller/renderer (`InterviewHud`) isolating cached card/beat state, stepper/card HTML generation, beat-tracking sync, pacing bar/status painting, and Interview key/remote/context-menu handling for `Prompter`. |
| `src/subvoz/prompter.py` | No | Frameless always-on-top `Prompter(QWidget)` (`notch` / `floating`), delegating Interview HUD state/rendering to `InterviewHud`, adaptive battery timer (`FPS_MOVING=16`, `FPS_VOICE=50`, `FPS_IDLE=250`), HTML `QTextDocument`, mirror paint, keyboard/mouse/remote controls, display-change listeners. |
| `src/subvoz/settings.py` | No | `SettingsDialog(QDialog)` (compact scrollable `QScrollArea` with `_ScrollWheelGuard`, `_scaled_font()`, and screen-bounded `_fit_to_screen()`) covering language, mode, screen picker, camera presets, panel mode, notch dimensions, typography/color/opacity, speed, voice sensitivity + 3 s live noise calibration, mic selector (preserving disconnected saved mics), countdown, hover pause, mirror, and remote port. |
| `src/subvoz/remote.py` | No | `RemoteBridge(QObject)` running stdlib `ThreadingHTTPServer` on a daemon thread, constant-time token auth (`secrets.compare_digest`), `COMMANDS` allowlist, localized mobile HTML UI (`remote_page()`), and `is_lan()` / `pick_lan_ip()` IP selection. |
| `src/subvoz/remote_transports.py` *(planned `REMOTE-01`)* | Yes | Pure-Python multi-transport endpoint discovery & classification (`LAN / Wi-Fi`, `USB Tethering` via `ipheth`/`rndis_host`/`cdc_ether`/`usb*`, `Bluetooth PAN` via `bnep*`, `Tailscale` via `100.64.0.0/10`), preferred-transport selection, and sanitized UFW / dual-link guidance helpers. |
| `src/subvoz/qr.py` *(planned `REMOTE-01`)* | Yes | Pure-Python stdlib ISO/IEC 18004 Byte-mode QR code encoder (Versions 1–10, Error Correction Level M, `QUIET_ZONE = 4`) returning immutable boolean module matrices with zero external dependencies. |
| `src/subvoz/remote_dialog.py` *(planned `REMOTE-02`)* | No | Qt `QrWidget` (pixel-aligned `QPainter` QR renderer with 4-module white quiet zone) and `RemoteDialog(QDialog)` providing live transport switching, URL copy, periodic refresh while open, and contextual firewall / dual-link instructions. |
| `src/subvoz/app.py` | No | `MainWindow(QMainWindow)` dual-mode script editor & `InterviewWorkspace` host, toolbar/shortcuts, autosave & remote state timers, `setup_platform()` XWayland fallback (`SUBVOZ_WAYLAND=1`), crash logging (`~/.local/state/subvoz/crash.log`), CLI entrypoint (`subvoz --start`, `--version`, `--help`). |
| `data/` & `packaging/` | N/A | Desktop entry (`data/subvoz.desktop`), AppStream metadata (`data/io.github.liek944.subvoz.metainfo.xml`), `.deb` and AppImage build/test scripts (`packaging/`), and GitHub Actions (`ci.yml`, `release.yml`). |

---

## Audit Findings

### Must Fix

1. **[Resolved in `I18N-01`] CI lint fails (`UP038`) on tuple `isinstance` calls in `config.py`** (`src/mirada/config.py:L90`, `L98`)
   - **What this is:** Config type validation inside `sanitize()` checked on every push/PR by `.github/workflows/ci.yml` (`ruff check .`).
   - **Problem:** `pyproject.toml` enables `UP` rules with `target-version = "py310"`; under `ruff 0.11.11`, `isinstance(val, (int, float))` at `L90` and `isinstance(x, (int, float))` at `L98` fail lint with exit code 1 (`UP038`).
   - **Fix:** Replace `(int, float)` with `int | float` (supported natively on Python 3.10+ and clean across ruff 0.6–0.12+).
   - **If we skip it:** Local lint and CI jobs using ruff 0.11.x fail immediately before tests even run.

2. **[Resolved in `HARDEN-01`] Dangling screen-signal lambdas in `Prompter` leak widgets and crash on display changes** (`src/mirada/prompter.py:L59`, `L78-L88`, `L378-L382`)
   - **What this is:** Multi-monitor / panel hotplug listeners wired inside `Prompter.__init__` on `QGuiApplication` and every `QScreen`.
   - **Problem:** `Prompter` sets `WA_DeleteOnClose` (`L59`), so C++ deletes the widget when closed, yet `screenRemoved`, `primaryScreenChanged`, `geometryChanged`, and `availableGeometryChanged` are bound to anonymous Python lambdas (`lambda _s: self._schedule_apply()`) and are never disconnected in `closeEvent`. Every start/stop cycle retains a zombie closure reference to `self`, and any subsequent resolution, panel, or monitor change invokes `self._schedule_apply()` -> `self.isVisible()` on a destroyed C++ QWidget (`RuntimeError: Internal C++ object (Prompter) already deleted`).
   - **Fix:** Replace the lambdas with a bound slot method (`_on_screen_changed`), track watched screens, and disconnect all `QGuiApplication` and `QScreen` signals cleanly in `closeEvent()`.
   - **If we skip it:** Repeatedly opening/closing the prompter leaks memory and crashes Mirada the next time a laptop docks/undocks or a panel changes size.

3. **[Resolved in `HARDEN-01`] PortAudio callback thread races with `VoiceMeter.end_capture()`** (`src/mirada/audio.py:L80-L86`, `L125-L126`, `L133-L135`)
   - **What this is:** Live background-noise capture used during the 3-second calibration flow in `SettingsDialog`.
   - **Problem:** `VoiceMeter._cb()` calls `self.feed()` from the PortAudio audio thread, where `if self._samples is not None: self._samples.append(lvl)` performs a non-atomic check-then-use while the Qt main thread runs `end_capture()` (`out, self._samples = self._samples or [], None`). If `end_capture()` sets `self._samples = None` between `L125` and `L126`, the callback raises `AttributeError: 'NoneType' object has no attribute 'append'` on the audio thread.
   - **Fix:** Snapshot the reference locally (`samples = self._samples`) before checking `if samples is not None: samples.append(lvl)` so capture stop is lock-free and race-free without blocking the audio callback.
   - **If we skip it:** Finishing or canceling noise calibration intermittently throws uncaught exceptions inside the PortAudio stream callback.

4. **[Resolved in `HARDEN-01`] Unvalidated config colors are interpolated raw into Qt Rich Text HTML** (`src/mirada/config.py:L37-L38`, `L93-L95`, `src/mirada/prompter.py:L119-L123`)
   - **What this is:** `text_color` and `accent_color` settings loaded from `config.json` and rendered into `QTextDocument.setHtml()`.
   - **Problem:** `sanitize()` accepts any arbitrary `str` for `text_color` and `accent_color`, and `Prompter.build_doc()` formats them directly into `<p style="color:{c['accent_color']};...">` without `#RRGGBB` validation or `html.escape()`. A corrupted or crafted `config.json` value breaks HTML styling, renders invisible text (`QColor` invalid), or injects arbitrary Qt rich-text markup.
   - **Fix:** Validate `text_color` and `accent_color` against `^#[0-9a-fA-F]{6}$` in `config.sanitize()` (falling back to `DEFAULTS`) and escape them in `build_doc()`.
   - **If we skip it:** Hand-edited or corrupted color values in `config.json` break prompter rendering or silently turn script text black.

5. **[Resolved in `HARDEN-02`] Non-atomic autosave and unguarded file open/save crash on I/O errors** (`src/mirada/app.py:L105-L135`)
   - **What this is:** Script persistence (`save_internal()`, `open_file()`, `save_file()`, `save_as()`).
   - **Problem:** Unlike `save_conf()` (which writes `.tmp` and calls `replace()`), `save_internal()` overwrites `~/.config/mirada/guion.md` directly every 5 seconds, risking a 0-byte truncated script on crash or full disk. Meanwhile `open_file()` (`L118`) and `save_file()` (`L124`) do not catch `OSError`, so selecting an unreadable file or read-only directory raises an unhandled exception from the Qt slot.
   - **Fix:** Write `guion.md` atomically via `.md.tmp` + `replace()` (only when dirty), and wrap `open_file()` / `save_file()` in `try ... except OSError` displaying localized `QMessageBox.warning` / status errors.
   - **If we skip it:** A crash during autosave can wipe the user's script, and permission/disk errors crash file dialogs without feedback.

6. **[Resolved in `I18N-01`] Uncommitted bilingual i18n (`es`/`en`) lacks docs sync and first-run locale defaults** (`src/mirada/i18n.py`, `src/mirada/config.py:L28`, `README.en.md:L73`, `README.md`, `CONTRIBUTING.md:L29-L38`, `CHANGELOG.md`)
   - **What this is:** In-progress bilingual Spanish/English UI (`src/mirada/i18n.py` + 8 modified files currently uncommitted in working tree).
   - **Problem:** Code and tests for `es`/`en` are implemented and passing, but `README.en.md:L73` still states `"The interface is currently in Spanish"`, `CONTRIBUTING.md` omits `geometry.py` and `i18n.py` from its module table, `CHANGELOG.md` does not record the feature under `## Sin publicar`, and `src/mirada/config.py:L90,L98` still fails `ruff check .` (Finding #1).
   - **Fix:** Complete `I18N-01` by fixing the `UP038` lint errors, updating `README.en.md`, `README.md`, `CONTRIBUTING.md`, and `CHANGELOG.md`, and (if desired) documenting or adding safe locale detection when no `config.json` exists before committing cleanly.
   - **If we skip it:** Documentation contradicts shipped behavior and the working tree remains dirty and failing `ruff check .`.

15. **[Resolved in `SPEECH-02`] Manual jumps and scrolls snap backward after any layout change in word mode** (`src/mirada/prompter.py:L242-L245`, `src/mirada/prompter.py:L317-L322`, `src/mirada/prompter.py:L412-L415`, `src/mirada/app.py:L325-L326`)
    - **What this is:** `Prompter.relayout()` recalculates `_target_offset` when the window resizes, changes font size (`+`/`-`), aligns the notch (`←`/`→`), toggles mode (`N`), or applies Settings.
    - **Problem:** `_sync_manual_offset()` stores the word *before* the jumped section or scrolled viewport in `_last_word_idx` (so the next spoken word matches). Any `relayout()` call before the user speaks sees `self.using_word_tracking() and self._last_word_idx >= 0` and overwrites `_target_offset` with `target_offset_for_word(self._last_word_idx)` — verified via offscreen repro where `jump_section(1)` (`offset = 965.0`, `_last_word_idx = 19`) followed by `move_camera(1)` eased 184 px backward to `780.8` (Section 1).
    - **Fix:** Track a boolean `self._following_word = False` on `Prompter`: set it `True` only when `tick()` adopts a spoken word from `tracker.word_index`, set it `False` in `_sync_manual_offset()`, and gate `relayout()`'s `_target_offset` recomputation on `self._following_word`. Add a regression test covering `jump_section()` followed by `move_camera()` and `change_font()`.
    - **If we skip it:** Adjusting notch alignment, font size, or window size after jumping to a section yanks the teleprompter back into the previous section.

16. **[Resolved in `SPEECH-02`] Repeated spaces, tabs, or emojis drift `word_y` onto the wrong lines** (`src/mirada/prompter.py:L184-L185`, `src/mirada/prompter.py:L228-L235`)
    - **What this is:** `Prompter.relayout()` maps each `ScriptWord` to its vertical pixel coordinate (`word_y`) inside Qt's wrapped `QTextDocument`.
    - **Problem:** `Prompter.build_doc()` renders script lines in HTML `<p>` tags, where Qt collapses consecutive spaces and tabs into a single space in `blk.text()`, and `QTextLayout.lineForTextPosition()` indexes UTF-16 code units (2 units per emoji), whereas `tokenize_script()` stores raw Python character offsets from `line.strip()`. Verified via offscreen repro: in a 40-word wrapped paragraph with double spaces after periods, words 35–38 all map to the last line (`1872.0` instead of `1680.0–1824.0`, up to 4 lines too low), and emoji-bearing paragraphs drift 2–3 lines too high.
    - **Fix:** In `Prompter.relayout()`, locate each `w.raw` sequentially inside `blk_text` using a per-block cursor (`pos = blk_text.find(w.raw, cursor)`) and convert `pos` to UTF-16 units (`len(blk_text[:pos].encode("utf-16-le")) // 2`) before calling `lineForTextPosition()`. Add a regression test asserting exact line Y for wrapped paragraphs with double spaces and emojis.
    - **If we skip it:** Pasted scripts with double spaces, tabs, or emojis scroll several lines ahead of or behind the speaker's actual line.

17. **[Resolved in `SPEECH-02`] Off-script speech makes `ScriptAligner.feed_partial()` fall behind live audio and stall `_state_lock`** (`src/mirada/aligner.py:L181-L193`, `src/mirada/speech.py:L276-L294`)
    - **What this is:** `WordTracker._worker` feeds cumulative ASR partial text into `ScriptAligner.feed_partial()` on every incoming audio chunk (~47 chunks/s at 48 kHz / `blocksize=1024`) while holding `self._state_lock`.
    - **Problem:** `_worker` invokes `feed_partial(text)` on every chunk even when `text` has not changed since the previous chunk, and `feed_partial()` rescans all unmatched tokens from `_utt_consumed + 1` to `len(tokens)` with pure-Python Levenshtein calls across up to 20 lookahead words. Verified via benchmark: with 60 unmatched off-script words (~20 s before `rule3_min_utterance_length`), 47 calls (1 s of audio) took **2.34 s** (`49.8 ms` per `21 ms` chunk) before ONNX decoding even runs — overflowing the 64-chunk audio queue and holding `_state_lock` for ~50 ms while `seek()`/`set_paused()` wait on the UI thread.
    - **Fix:** In `WordTracker._worker`, skip calling `aligner.feed_partial(text)` when `not endpoint` and `text == prev_text` (clearing `prev_text` on reset/endpoint); in `ScriptAligner.feed_partial()`, compute the exact unchanged prefix `full_common` against `self._utt_tokens` and start the scan at `max(self._utt_consumed, full_common) + 1` whenever `_utt_consumed` did not shrink. Add unit tests verifying unchanged/growing off-script partials avoid rescanning and still match once on-script speech resumes.
    - **If we skip it:** Talking off-script or answering a question drops live audio chunks and causes sluggish seek/pause responsiveness when returning to the script.

20. **[Resolved in `HARDEN-05`] Mouse wheel scrolling resets offline voice beat tracking in Interview mode** (`src/subvoz/prompter.py:L928-935`, `src/subvoz/prompter.py:L493-499`)
    - **What this is:** `Prompter.wheelEvent()` scrolls tall scripts and tall interview cue-cards.
    - **Problem:** In Interview mode, `wheelEvent()` still calls `self.sync_to_offset()`, which calls `word_index_for_offset()` over `self.word_y` (always empty in Interview mode), returning `-1`, and then calls `self.tracker.seek(-1)`. Verified via offscreen repro: scrolling after Beat 1 (`completed_beat = 1`, `tracker.cursor = 1`) resets `BeatMatcher.cursor` to `-1`, pushing Beats 4–5 outside its 4-beat lookahead window and halting voice check-offs.
    - **Fix:** In `Prompter.wheelEvent()`, when `self.interview_mode` is true, update only `self._target_offset = self.offset` (matching `keyPressEvent` Up/Down and remote `fwd`/`back`) without calling `sync_to_offset()`. Add a regression test in `tests/test_gui_smoke.py`.
    - **If we skip it:** Scrolling a tall interview card with the mouse wheel silently breaks offline voice beat tracking for the remainder of the answer.

21. **[Resolved in `HARDEN-06`] Opening a non-deck `.json` file in Interview mode wipes the user's saved deck** (`src/subvoz/app.py:L612-625`)
    - **What this is:** `MainWindow.open_file()` loading `.json` deck files in Interview mode.
    - **Problem:** Any valid JSON file lacking a `"tabs"` list (e.g., `config.json` or `package.json`) passes `json.loads()` and is passed directly to `sanitize_deck()`, which falls back to `sample_deck()`, replaces `self.deck`, sets `self._deck_dirty = True`, and binds `self.deck_path = path`. Verified via offscreen repro: 5 s autosave then overwrites `~/.config/subvoz/interview_deck.json` with `sample_deck()`, destroying the user's real notes, and `Ctrl+S` overwrites the opened foreign JSON file.
    - **Fix:** Validate that `raw` is a `dict` with a non-empty `"tabs"` list containing at least one `dict` entry before mutating `self.deck` or `self.deck_path`; otherwise surface the localized `file.open_error` warning and return.
    - **If we skip it:** Choosing the wrong `.json` file in the open dialog silently destroys the user's real interview deck and risks overwriting the chosen file.

22. **[Resolved in `HARDEN-05`] Boundary card/tab presses wipe the answer timer and voice check-offs on the card already shown** (`src/subvoz/prompter.py:L612-662`)
    - **What this is:** `Prompter.select_tab_card()`, `select_card()`, `next_card()`, and `next_tab()` handling live interview navigation.
    - **Problem:** Pressing `PgDn` on the last card, `PgUp` on the first card, `]` on the last tab, or `5` on a 2-card tab clamps back to the card already displayed, yet `select_tab_card()` unconditionally resets `offset = 0.0`, `active_beat = 0`, `completed_beat = -1`, `_timer_start`, and `BeatMatcher`. Verified via offscreen repro: `PgDn` on card 2/2 or `Key_5` on a 2-card tab immediately clears `completed_beat = 1` to `-1` and resets a 75 s timer to `0.0 s`.
    - **Fix:** Track the last displayed `(tab, card)` tuple on `Prompter` (because `MainWindow` mutates the shared `deck` before calling in), ignore out-of-range indices in `select_card()`, and return early in `select_tab_card()` when the clamped `(tab, card)` has not changed.
    - **If we skip it:** One stray edge keypress or phone tap resets the live interview pacing timer and discards all voice beat check-offs.

23. **[Resolved in `HARDEN-05`] Mid-sentence ASR prefix revisions replay consumed tokens and falsely check off the next beat** (`src/subvoz/interview.py:L249-266`)
    - **What this is:** `BeatMatcher.feed_partial()` scanning cumulative ASR partial transcripts in Interview mode.
    - **Problem:** Unlike `ScriptAligner`, `BeatMatcher` tracks only the exact common prefix against the previous partial (`common`) with no `_utt_consumed` offset. Verified via unit repro: when ASR refines an early filler word (`"um database migration"` → `"uh database migration"`, or `"um the payment latency tripled"` → `"uh the payment latency tripled"`), `common` drops to `0` and replays already-consumed tokens against subsequent beats, immediately checking off Beat 1 whenever Beat 0 and Beat 1 share two domain words.
    - **Fix:** Track `_utt_consumed` in `BeatMatcher` (advancing it when `cursor` advances, tolerating a single-edit prefix revision just like `ScriptAligner._consumed_prefix`) and scan only `tokens[max(common, self._utt_consumed):]`. Add regression tests in `tests/test_interview.py`.
    - **If we skip it:** Routine streaming ASR corrections prematurely check off upcoming STAR beats before they are spoken.

24. **[Resolved in `HARDEN-06`] Non-finite JSON numbers (`NaN` / `Infinity`) crash startup in `sanitize()` and `sanitize_deck()`** (`src/subvoz/config.py:L157-167`, `src/subvoz/config.py:L191-197`, `src/subvoz/interview.py:L503-518`)
    - **What this is:** Numeric validation in `config.sanitize()` and `interview.sanitize_deck()`.
    - **Problem:** Python's `json.loads()` accepts non-standard `NaN` and `Infinity`, and `sanitize()` / `sanitize_deck()` run `int(val)` on any `int | float` outside `load_conf()`'s and `load_deck()`'s `try/except`. Verified via repro: `{"speed": NaN}` raises `ValueError`, `{"speed": Infinity}` and `{"float_geometry": [Infinity, 0, 100, 100]}` raise `OverflowError`, and `{"active_tab": NaN, ...}` crashes `sanitize_deck()`.
    - **Fix:** Guard every `int | float` conversion with `math.isfinite(val)` in `config.sanitize()` and `interview.sanitize_deck()` (and/or pass `parse_constant` to `json.loads`). Add unit tests in `tests/test_config.py` and `tests/test_interview.py`.
    - **If we skip it:** A corrupted `config.json` or `interview_deck.json` containing `NaN` or `Infinity` prevents Subvoz from launching.

25. **[Resolved in `HARDEN-06`] First-run autosave creates `~/.config/subvoz` at `0755` and writes `guion.md` / exported decks at `0644`** (`src/subvoz/app.py:L576-586`, `src/subvoz/app.py:L656-669`, `src/subvoz/config.py:L200-213`)
    - **What this is:** Persistence permissions and atomicity for `guion.md`, `config.json`, and exported interview decks.
    - **Problem:** Verified via repro under default umask `022`: if `MainWindow.save_internal()` autosaves `guion.md` on a fresh install before `save_conf()` runs, `path.parent.mkdir(parents=True, exist_ok=True)` creates `~/.config/subvoz` at `0o755` and writes `guion.md` at `0o644`, and `save_conf()` never tightens an existing directory's mode. Separately, `MainWindow.save_file()` in Interview mode calls `self.deck_path.write_text(...)` directly (non-atomic, `0o644`) instead of reusing `save_deck(deck, self.deck_path)`.
    - **Fix:** Add one shared `atomic_write_private()` helper in `src/subvoz/config.py` that ensures `0o700` on `config_dir()`, writes temp files with `0o600`, unlinks `.tmp` on write failure, and replaces atomically; use it across `save_conf()`, `migrate_legacy_config()`, `save_internal()`, and `save_deck()`, and call `save_deck(..., self.deck_path)` in `save_file()`.
    - **If we skip it:** Other local accounts on shared Linux machines can read autosaved scripts and exported interview notes, and interrupted deck exports risk truncated files.

---

### Should Fix

7. **[Resolved in `HARDEN-03`] Remote port-bind errors are stored and rendered as a clickable `remote_url`** (`src/mirada/remote.py:L155-L163`, `src/mirada/app.py:L161-L169`, `L204-L206`, `L213-L214`)
   - **What this is:** Return value of `RemoteBridge.start()` used by `MainWindow.apply_remote()`, `show_help()`, and `update_status()`.
   - **Problem:** When binding `ThreadingHTTPServer` raises `OSError` (e.g., port 8765 already in use), `start()` returns the localized error text, which `app.py` stores in `self.remote_url`. `show_help()` then displays `"Remote control: open on your phone\nCould not open port 8765: ..."`.
   - **Fix:** Track `self.remote.error` separately (or return `""` on failure while setting `self.remote.error`), and display error text cleanly in status/help without pretending it is a URL.
   - **If we skip it:** Users with a port conflict get confusing help instructions telling them to open an error message on their phone.

8. **[Resolved in `HARDEN-02`] Toggling voice or changing microphone in Settings while prompter is open does not update `VoiceMeter`** (`src/mirada/app.py:L188-L201`)
   - **What this is:** Live settings application in `MainWindow.open_settings()` while `self.prompter is not None`.
   - **Problem:** `open_settings()` calls `self.voice.set_sensitivity(...)`, `build_doc()`, and `apply_mode()`, but never starts, stops, or restarts `self.voice` when `conf["voice"]` or `conf["input_device"]` changed.
   - **Fix:** When `self.prompter is not None`, stop `self.voice` if `voice` was turned off, or (re)start `self.voice` with `self.conf["input_device"]` if `voice` was enabled or the device changed (surfacing `status.no_mic` on error).
   - **If we skip it:** Switching microphones or enabling voice tracking in Settings silently does nothing until the user closes and relaunches the prompter.

9. **[Resolved in `HARDEN-02`] Remote Forward and mouse wheel down can scroll past the bottom of the script** (`src/mirada/prompter.py:L245-L246`, `L269-L270`, `L328-L330`)
   - **What this is:** Manual scroll offset updates in `Prompter.handle_remote("fwd")` and `Prompter.wheelEvent()`.
   - **Problem:** `tick()` clamps `self.offset` to `max_off = max(0.0, self.doc.size().height() - self.text_rect().height() * 0.3)` (`L269-L270`), but `handle_remote("fwd")` and `wheelEvent()` only clamp the lower bound (`>= 0.0`), allowing scrolling arbitrarily far into empty black space.
   - **Fix:** Extract a `max_offset()` helper and clamp `self.offset` to `[0.0, self.max_offset()]` across `tick()`, `handle_remote()`, and `wheelEvent()`.
   - **If we skip it:** Scrolling too far down with the mouse wheel or phone remote leaves a blank prompter until the user scrolls back up repeatedly.

10. **[Resolved in `HARDEN-03`] `config.json` writes `remote_token` with default umask instead of `0600`** (`src/mirada/config.py:L120-L125`)
    - **What this is:** Atomic config save writing `~/.config/mirada/config.json`, which persists the bearer `remote_token`.
    - **Problem:** `tmp.write_text(...)` creates the file with the process's default umask (typically `0644`), making `remote_token` readable by other local users on shared Linux machines.
    - **Fix:** Set `0o600` permissions on the temp file before `tmp.replace(path)` (and `0o700` on `config_dir()` if created).
    - **If we skip it:** Local accounts on a shared machine can read `remote_token` and control an active Mirada session.

11. **[Resolved in `HARDEN-01`] Missing `None` screen guard in `target_screen()` callers and `notch_height` range mismatch (`800` vs `1200`)** (`src/mirada/prompter.py:L28-L35`, `L163-L173`, `src/mirada/settings.py:L95`, `L181-L184`, `src/mirada/config.py:L56`)
    - **What this is:** Monitor lookup in `Prompter.apply_mode()` / `SettingsDialog.update_panel_hint()` and notch height spinbox bounds.
    - **Problem:** If `QGuiApplication.primaryScreen()` momentarily returns `None` during a monitor disconnect/headless switch, `s.geometry()` raises `AttributeError`. Separately, `config.py:L56` allows `notch_height` up to `1200`, while `settings.py:L95` caps the spinbox at `800`, silently shrinking higher configured values on Save.
    - **Fix:** Guard `if scr is None: return` in `apply_mode()` / `update_panel_hint()`, and align `SettingsDialog.nh` range with `RANGES["notch_height"]` (`(60, 1200)`).
    - **If we skip it:** Transient zero-screen states crash the UI, and high-DPI users lose configured `notch_height > 800` when saving unrelated settings.

12. **[Resolved in `HARDEN-02`] Idle background disk and CPU churn from unconditional timers** (`src/mirada/app.py:L78-L84`, `L105-L111`, `L178-L185`)
    - **What this is:** `MainWindow.autosave` (5 s) and `MainWindow.state_timer` (500 ms).
    - **Problem:** `autosave` rewrites `guion.md` to SSD every 5 seconds indefinitely even when the document has not changed, and `state_timer` calls `parse_sections(self.editor.toPlainText(), ...)` twice per second even when `conf["remote"]` is `False`.
    - **Fix:** Track a `_dirty` flag toggled by `editor.textChanged` so `save_internal()` skips unchanged writes, and start/stop `state_timer` inside `apply_remote()` only when the remote server is active.
    - **If we skip it:** Leaving Mirada open wastes laptop battery and performs ~720 unnecessary SSD writes per hour.

18. **[Resolved in `SPEECH-02`] Duplicate `word_index_for_block` helper and redundant `seek_word` / double-seek plumbing** (`src/mirada/aligner.py:L211-L216`, `src/mirada/prompter.py:L311-L315`, `src/mirada/prompter.py:L466-L472`, `src/mirada/app.py:L170-L244`, `src/mirada/app.py:L318-L326`)
    - **What this is:** Section-to-word lookup and manual-offset synchronization between `MainWindow` and `Prompter`.
    - **Problem:** `ScriptAligner.word_index_for_block()` (`aligner.py:L211-L216`) has zero callers in `src/`, while `Prompter._word_index_for_block()` (`prompter.py:L311-L315`) duplicates the exact same 5-line loop. Separately, pressing `V` triggers `tracker.seek()` twice (once inside `_configure_audio_tracking(..., seek_word=...)` via `_on_prompter_voice_toggled()` and again in `Prompter._sync_manual_offset()`), while `MainWindow.open_settings()` mutates private `prompter._target_offset` and `prompter._last_word_idx` fields directly.
    - **Fix:** Export one `word_index_for_block(words, block_index)` helper in `aligner.py` (used by `Prompter.jump_section` and delegated to by `ScriptAligner.word_index_for_block`), remove `seek_word` from `_configure_audio_tracking()`, and let `open_settings()` call `self.prompter._sync_manual_offset()` (or a public `sync_to_offset()`).
    - **If we skip it:** Sync fixes like #15 must be kept in lockstep across duplicate helpers and direct writes to private widget fields, and `V` needlessly resets the speech stream twice.

26. **[Resolved in `HARDEN-07`] Active interview tab is re-parsed up to 40×/s in `Prompter` and 37× per keystroke in `MainWindow`** (`src/subvoz/prompter.py:L775`, `src/subvoz/prompter.py:L1111`, `src/subvoz/app.py:L400-411`, `src/subvoz/app.py:L893-929`)
    - **What this is:** Markdown card parsing (`parse_cards`) driving the Interview HUD timer/status bar, editor competency tag bar, and remote state sync.
    - **Problem:** Both `Prompter.tick()` and `Prompter.paintEvent()` call `parse_cards()` on every tick (40 full parses/s at `FPS_VOICE = 50 ms`, 8/s even idle at `FPS_IDLE = 250 ms`). Verified via benchmark on an 8-tab (48-card) deck: a single keystroke calls `parse_cards()` **37 times** (`6.66 ms`), and each 500 ms `push_state()` calls it **11 times** (`1.91 ms`).
    - **Fix:** Cache the active tab's parsed cards and current beats inside `Prompter.build_doc()` (reading cached tuples in `tick()` and `paintEvent()`), and parse the deck once per edit inside `MainWindow` instead of re-parsing in every helper.
    - **If we skip it:** Laptop battery drains faster while the Interview HUD sits idle, and editing larger decks becomes sluggish with the phone remote active.

27. **[Resolved in `HARDEN-07`] Phone remote clears and rebuilds tab, tag, card, beat, and section DOM lists every 2 seconds** (`src/subvoz/remote.py:L113-143`)
    - **What this is:** Embedded mobile web UI polling `/api/state` every 2 seconds (`setInterval(load, 2000)`).
    - **Problem:** Every poll unconditionally runs `innerHTML = ''` on `#tabs`, `#tags`, `#cards`, `#beats`, and `#secs` even when state has not changed, resetting horizontal scroll on mobile `#tabs`/`#tags` bars back to `0` every 2 seconds and dropping taps when a button is destroyed mid-press.
    - **Fix:** Compute compact JSON signatures for each list plus active indices and only rebuild a DOM container when its signature changes.
    - **If we skip it:** Scrolling wide tab/tag strips on a phone jumps back to the start every 2 seconds and card taps can be swallowed mid-interview.

28. **[Resolved in `HARDEN-07`] Embedded phone remote JavaScript is not syntax-checked in `pytest` or CI** (`tests/test_remote.py:L127-229`, `.github/workflows/ci.yml:L1-35`)
    - **What this is:** Inline `<script>` inside `_REMOTE_TEMPLATE` in `src/subvoz/remote.py`.
    - **Problem:** `tests/test_remote.py` only asserts HTML substrings, and `.github/workflows/ci.yml` never runs a JS syntax check on `remote_page()`. A JS syntax error passes all 125 tests and CI while breaking the phone remote completely.
    - **Fix:** Add a test in `tests/test_remote.py` extracting `<script>...</script>` from `remote_page("es")` and `remote_page("en")` and running `node --check` (skipping cleanly only if `node` is not installed; `ubuntu-latest` CI has `node`).
    - **If we skip it:** Any typo in the embedded remote script can ship to users undetected.

29. **[Resolved in `HARDEN-06`] Wayland startup fallback (`setup_platform`) and legacy migration symlink guards have no tests** (`src/subvoz/app.py:L1032-1037`, `src/subvoz/config.py:L34-38`, `src/subvoz/speech_models.py:L109-116`)
    - **What this is:** XWayland platform selection (`SUBVOZ_WAYLAND=1` / `QT_QPA_PLATFORM=xcb`) and symlink rejection during one-time migration from `~/.config/mirada` and `~/.local/share/mirada/models`.
    - **Problem:** Zero tests in `tests/` exercise `setup_platform()`, and neither migration test verifies symlinked legacy directories or files.
    - **Fix:** Add a unit test for `setup_platform()` (Wayland default, `SUBVOZ_WAYLAND=1`, preset `QT_QPA_PLATFORM`, non-Wayland) and add symlinked legacy dir/file cases to `tests/test_config.py` and `tests/test_speech_models.py`.
    - **If we skip it:** Regressions in Wayland window pinning or migration symlink safety pass the test suite silently.

30. **[Resolved in `HARDEN-08`] `Prompter` and `MainWindow` mix Teleprompter and Interview state in 1,000+ line classes** (`src/subvoz/prompter.py:L61-1177`, `src/subvoz/app.py:L116-1022`)
    - **What this is:** The two primary UI classes (`Prompter` at 1,122 lines; `MainWindow` at 905 lines), branching on `interview_mode` across rendering, hotkeys, remote handling, file I/O, audio tracking, and settings.
    - **Problem:** Interleaving both modes inside shared methods directly caused Findings `#20`, `#21`, and `#25` (Teleprompter `sync_to_offset()` running on Interview wheel events, and Interview file open/save diverging from `save_deck()`).
    - **Fix:** Extract the Interview workspace widget (tabs, `StarCardDialog`, tag matrix bar, deck open/save) from `MainWindow` and isolate Interview HUD state/HTML building into a dedicated helper used by `Prompter`, preserving all public signatures and attributes.
    - **If we skip it:** Future changes to either mode will continue leaking cross-mode bugs.

31. **[Resolved in `HARDEN-06`] Atomic `0600` file-write boilerplate is duplicated three times and leaks `.tmp` files on error** (`src/subvoz/config.py:L50-66`, `src/subvoz/config.py:L200-213`, `src/subvoz/interview.py:L521-535`)
    - **What this is:** `os.open` / `os.fchmod(0o600)` / `os.fdopen` / `tmp.replace()` logic duplicated across `migrate_legacy_config()`, `save_conf()`, and `save_deck()`.
    - **Problem:** The copies already drifted: `migrate_legacy_config()` calls `os.chmod(dst, 0o700)` and unlinks `.tmp` on `OSError`, while `save_conf()` and `save_deck()` do neither, leaving stray `.json.tmp` files on write failure.
    - **Fix:** Consolidate all three copies (plus `save_internal()`) onto one `atomic_write_private()` helper in `src/subvoz/config.py` (deleting ~35 duplicate lines).
    - **If we skip it:** Security and cleanup fixes must be duplicated in three places.

32. **[Resolved in `HARDEN-07`] Unused remote state/commands, no-op `moveEvent`, and unused `load_deck(path=)` parameter** (`src/subvoz/prompter.py:L435-436`, `src/subvoz/remote.py:L20`, `src/subvoz/remote.py:L270`, `src/subvoz/app.py:L909`, `src/subvoz/interview.py:L510`)
    - **What this is:** Leftover unused widget/API plumbing.
    - **Problem:** `Prompter.moveEvent()` only calls `super().moveEvent(e)`; `push_state()` emits `"interview_view"` every 500 ms though the phone JS never reads it; `"prev_tab"` and `"next_tab"` are wired through `COMMANDS`, `app.py`, and `prompter.py` with no remote UI button sending them; and `load_deck(path=...)` is never called with a `path` anywhere in `src/` or `tests/`.
    - **Fix:** Delete `Prompter.moveEvent()`, drop `"interview_view"` from remote state, remove unused `"prev_tab"`/`"next_tab"` remote branches (unless buttons are added), and remove the unused `path` parameter from `load_deck()`.
    - **If we skip it:** Dead plumbing stays in the remote API and widget surface to read and maintain.

37. **Single static remote URL hides USB tethering, Bluetooth PAN, Tailscale, and live network changes** (`src/subvoz/remote.py:L215-L261`, `src/subvoz/remote.py:L368`, `src/subvoz/app.py:L485-L500`)
    - **What this is:** Network interface enumeration and URL generation for the phone remote (`_interfaces()`, `pick_lan_ip()`, `RemoteBridge.start()`, `MainWindow.apply_remote()`).
    - **Problem:** `RemoteBridge.start()` computes a single URL once at server start using `pick_lan_ip()`, which returns only one IPv4 address, intentionally skips Tailscale CGNAT (`100.64.0.0/10`), cannot distinguish or surface secondary direct transports (iPhone/Android USB tethering `ipheth`/`rndis_host`/`cdc_ether`/`enx*` or Bluetooth PAN `bnep*`) when the laptop remains on home Wi-Fi for video calls, and never updates `self.remote_url` when interfaces change (e.g., switching to a phone hotspot or plugging in USB). On ISP routers with AP/Client Isolation (where LAN Wi-Fi blocks peer-to-peer traffic), users have no way to discover or select working alternate transports from Subvoz.
    - **Fix:** Add a Qt-free transport discovery module (`src/subvoz/remote_transports.py`) classifying all live `LAN / Wi-Fi`, `USB Tethering`, `Bluetooth PAN`, and `Tailscale` endpoints (with Linux sysfs driver/devtype probes and subnet prefix lengths), add `"remote_transport"` (`auto`/`lan`/`usb`/`bluetooth`/`tailscale`) to `config.py`, expose `RemoteBridge.endpoints()` / `url_for()`, and refresh live inside `RemoteDialog`.
    - **If we skip it:** Users behind ISP AP-isolated routers or running dual-link setups (Wi-Fi internet + USB/Bluetooth phone tether or Tailscale) cannot see or connect to their working remote URL without manually inspecting `ip addr` in a terminal.

38. **No scannable QR code, one-click URL copy, or contextual firewall / dual-link guidance for phone remote** (`src/subvoz/app.py:L616-L639`, `src/subvoz/settings.py:L319-L323`)
    - **What this is:** Phone onboarding UX for opening the tokenized remote URL (`http://<ip>:<port>/?t=<22-char-token>`).
    - **Problem:** The tokenized remote URL is only displayed as plain status-bar text and inside `QMessageBox.information()` (`show_help()`), forcing phone users to manually transcribe a case-sensitive 22-character secret token on a mobile keyboard, with no QR code, no Copy button, and no transport-specific firewall/routing guidance (such as allowing `172.20.10.0/28` in `ufw` for iPhone hotspot/USB/Bluetooth tethering or setting `ipv4.never-default yes` so USB/Bluetooth tethering does not hijack Zoom/Meet traffic off home Wi-Fi).
    - **Fix:** Implement a dependency-free, Qt-free ISO/IEC 18004 Byte-mode QR encoder (`src/subvoz/qr.py`) and a dedicated `RemoteDialog` (`src/subvoz/remote_dialog.py`) with crisp `QPainter` QR rendering (4-module white quiet zone), transport picker, one-click Copy URL, live refresh while open, and copyable contextual UFW / dual-link hints.
    - **If we skip it:** Connecting a phone remains error-prone (manual token typing) and confusing when UFW blocks hotspot/USB subnets (`172.20.10.0/28`) with a silent white loading screen in mobile Safari.

---

### Nice to Have

13. **[Resolved in `HARDEN-04`] Bottom fade gradient paints 30 unclipped 1 px strips per frame outside rounded notch corners** (`src/mirada/prompter.py:L395-L408`, `L432-L437`)
    - **What this is:** Soft bottom fade drawn over scrolled text inside `Prompter.paintEvent()`.
    - **Problem:** `for i in range(int(grad_h)): p.fillRect(...)` issues up to 30 separate rectangle draw calls per frame at 60 FPS and paints full width (`0..w`) without clipping to the rounded notch/floating `QPainterPath`, slightly darkening the transparent corner pixels.
    - **Fix:** Clip to `path` and draw a single `QLinearGradient` rectangle.
    - **If we skip it:** Minor visual bleed on rounded corners and avoidable per-frame paint overhead.

14. **[Resolved in `HARDEN-03`] Remote web UI silently hides disconnects, and `test_remote.py` hard-imports `PySide6`** (`src/mirada/remote.py:L38-L42`, `tests/test_remote.py:L6`)
    - **What this is:** Embedded phone remote polling loop (`load()`) and remote unit test collection.
    - **Problem:** `load()` uses `catch(e){}` so when Mirada closes or Wi-Fi drops, the phone UI shows stale `"Running"` state indefinitely. In tests, `tests/test_remote.py:L6` directly imports `PySide6.QtCore` instead of `pytest.importorskip("PySide6.QtCore")` like `test_gui_smoke.py:L8`.
    - **Fix:** Display a localized disconnected status message in `catch(e)` on the remote page, and use `pytest.importorskip("PySide6.QtCore")` in `tests/test_remote.py`.
    - **If we skip it:** Phone users cannot tell whether the remote lost connection, and headless pure-Python test runs fail collection instead of skipping Qt tests cleanly.

19. **[Resolved in `SPEECH-02`] Unused `WordTracker.last_heard` and `SettingsDialog._dl_thread` fields** (`src/mirada/speech.py:L55`, `L90`, `L130`, `L166`, `L291-L292`, `src/mirada/settings.py:L55`, `L355`, `L393`)
    - **What this is:** Instance attributes updated during speech decoding and model downloads.
    - **Problem:** `WordTracker.last_heard` is written in 5 places (`speech.py:L55, L90, L130, L166, L291-L292`) and never read anywhere in `src/`; `SettingsDialog._dl_thread` (`settings.py:L55, L355, L393`) is assigned and cleared without ever being read or joined.
    - **Fix:** Remove both dead fields and their assignments (along with the 3 `last_heard` assertions in `tests/test_speech.py`).
    - **If we skip it:** Minor unused state stays around to read and maintain.

33. **[Resolved in `HARDEN-08`] `uninstall.sh` deletes downloaded offline speech models without `--purge`** (`uninstall.sh:L5`, `src/subvoz/speech_models.py:L95-97`)
    - **What this is:** User-space uninstaller script for `~/.local` installs.
    - **Problem:** `rm -rf "$DATA/subvoz"` deletes both `venv/` and 55–174 MB of downloaded offline speech models in `~/.local/share/subvoz/models/` even without `--purge`, while `--purge` leaves `~/.local/state/subvoz/crash.log` behind.
    - **Fix:** Remove only `"$DATA/subvoz/venv"` (plus `rmdir "$DATA/subvoz"` if empty) by default, and delete `"$DATA/subvoz/models"` and `"${XDG_STATE_HOME:-$HOME/.local/state}/subvoz"` only under `--purge`.
    - **If we skip it:** Uninstalling or reinstalling without `--purge` forces re-downloading large speech models.

34. **[Resolved in `HARDEN-07`] `Prompter.jump_section()` can scroll past `max_offset()` in tall windows** (`src/subvoz/prompter.py:L672-676`)
    - **What this is:** Jumping to a `#` section via keys `1`–`9`, `PgUp`/`PgDn`, or the phone remote.
    - **Problem:** `jump_section()` sets `self.offset = max(0.0, self.section_y[i] - 4)` without clamping to `self.max_offset()`. Verified via offscreen repro: in a 500 px tall floating window, jumping to a short closing section sets `offset = 647.0` > `max_offset = 608.8`, snapping backward on the next tick.
    - **Fix:** Clamp upper bound: `self.offset = max(0.0, min(self.max_offset(), self.section_y[i] - 4))`.
    - **If we skip it:** Jumping to a short closing section in a tall window causes a visible backward snap when scrolling resumes.

35. **[Resolved in `HARDEN-05`] `normalize_tags()` does not strip `[` / `]`, breaking tags entered with brackets in `StarCardDialog`** (`src/subvoz/interview.py:L138-148`, `src/subvoz/interview.py:L550-551`)
    - **What this is:** Tag normalization used by `format_star_card()` for `# Title [tag1, tag2]` headings.
    - **Problem:** Verified via unit repro: typing `[crisis, ownership]` into `StarCardDialog`'s Tags box produces `# Outage [[crisis, ownership]]`, which `_HEADING_TAGS_RE` fails to parse, yielding `tags = ()` and leaving brackets in the title.
    - **Fix:** Strip `[` and `]` inside `normalize_tags()` (`str(part).strip(" \t[]").lower()`).
    - **If we skip it:** STAR stories entered with bracketed tags silently disappear from competency tag filtering.

36. **[Resolved in `HARDEN-08`] `SettingsDialog.device` drops an unplugged saved microphone when saving unrelated settings** (`src/subvoz/settings.py:L211-217`)
    - **What this is:** Microphone dropdown in `SettingsDialog`.
    - **Problem:** Unlike `screen_box` (`settings.py:L97-102`), `device` falls back to `""` (System default) when the saved `input_device` is absent, erasing the user's saved microphone whenever they tweak another setting while it is unplugged.
    - **Fix:** Mirror `screen_box`: if `conf["input_device"]` is non-empty and `findData()` returns `-1`, append a `(disconnected)` placeholder item preserving that value.
    - **If we skip it:** Users must re-select their external microphone every time they change settings while it is unplugged.

39. **[Resolved in `UI-01`] Uncommitted compact/scrollable `SettingsDialog` WIP in working tree** (`src/subvoz/settings.py:L52-L380`, `tests/test_gui_smoke.py:L2412-L2501`)
    - **What this is:** Working-tree UI enhancement making `SettingsDialog` fit small displays (e.g. 800×480 / 1366×768) inside a `QScrollArea` with `_ScrollWheelGuard`, `_scaled_font()`, screen-bounded `_fit_to_screen()`, and pinned `OK`/`Cancel` buttons.
    - **Problem:** The implementation and offscreen Qt regression test (`test_settings_dialog_compact_and_scrollable_on_small_screens`) are modified on disk atop `cced569` (`chore/HARDEN-08-modular-ui-and-polish`) and pass `ruff check .` and `145/145` tests, but are not yet committed on a dedicated milestone branch or recorded in `CHANGELOG.md`.
    - **Fix:** Complete `UI-01` by verifying all gates, updating docs/specs, and committing cleanly on `feat/UI-01-compact-scrollable-settings` before starting `REMOTE-01`.
    - **If we skip it:** Working-tree edits remain mixed onto the completed `HARDEN-08` branch and risk tangling with Round 5 remote commits.

*(2 smaller Round 1 notes — resolved in `HARDEN-04`: unused legacy constants `HELP`, `SAMPLE`, and `REMOTE_PAGE` had zero internal or packaging callers and were removed; `SettingsDialog` intentionally keeps `self._lang` fixed for the dialog lifetime so all labels, panel hints, and calibration messages stay in one consistent language until OK applies the new language. 3 smaller Round 4 notes deferred: `float_geometry` allows zero/negative dimensions if hand-edited in `config.json`, `packaging/build-deb.sh` exits silently if git `user.name`/`user.email` is unset outside CI, and pressing `V` in Interview mode while `voice_mode == "volume"` flips `conf["voice"]` without status feedback.)*

---

### Not Checked

- Live `sherpa-onnx` runtime inference and ONNX model loading (`sherpa_onnx` is not installed in this environment; all `WordTracker` tests use fake recognizers).
- Live microphone capture, 3-second noise calibration, and switching microphones with different sample rates mid-stream on physical ALSA/PipeWire/JACK audio hardware.
- Downloading the live GitHub `k2-fsa/sherpa-onnx` release archives over the network to verify remote SHA-256 digests and real archive layouts.
- Interactive compositor behavior (`WindowStaysOnTopHint`, panel geometry changes, physical multi-monitor hotplug, and macOS Cocoa menu-bar layering) on real GNOME/KDE/XFCE X11, Wayland, and macOS sessions.
- End-to-end Docker builds and container tests for `.deb` and `AppImage` (`packaging/build-deb.sh`, `packaging/build-appimage.sh`, `packaging/test/test-deb.sh`, `packaging/test/test-appimage.sh`) and `shellcheck` (not installed locally in this environment).
- Live physical iPhone/Android USB tethering (`ipheth` / `rndis_host`), Bluetooth PAN (`bnep0`), and Tailscale (`tailscale0` / `utun*`) interface transitions, live `ufw status` rules (requires root), and physical phone camera scanning of rendered QR codes (Round 5 unit/GUI tests verify sysfs/interface classification, ISO/IEC 18004 QR test vectors, and offscreen `QPainter` rendering).
- Historical planning notes in `docs/superpowers/plans/2026-12-01-word-tracking.md`.

---

## Design Constraints

- **Base stack (always required):** Python 3.10+ stdlib, `PySide6-Essentials>=6.9`, `numpy>=1.24`, `sounddevice>=0.4.6`. Base Subvoz must run, lint, and pass tests without optional extras installed. **Zero new runtime dependencies** for Round 5: implement transport discovery (`remote_transports.py`) and Byte-mode QR encoding (`qr.py`) strictly with Python 3.10+ stdlib (no `qrcode` or `segno` dependency).
- **Optional Speech stack (Round 2 `SPEECH-01`, user-approved 2026-12-01):** `[project.optional-dependencies] speech = ["sherpa-onnx>=1.12"]` (Apache-2.0, prebuilt `manylinux2014_x86_64` wheels for Python 3.10–3.15, zero transitive Python deps outside `sherpa-onnx-core`). Imported lazily/optionally (`SPEECH_OK = False` fallback); language models are downloaded on demand to `$XDG_DATA_HOME/subvoz/models/` (never bundled inside the Python package or git repo).
- **100% local / direct remote transports:** Multi-transport remote support (`LAN / Wi-Fi`, `USB Tethering`, `Bluetooth PAN`, `Tailscale`) uses only local OS network interfaces on the already-running `0.0.0.0:<port>` `ThreadingHTTPServer` — no third-party cloud relay servers and no custom native iOS/Android companion apps required (Safari/Chrome opens the URL directly).
- Preserve Qt-free purity of `config.py`, `audio.py`, `geometry.py`, `i18n.py`, `aligner.py`, `speech_models.py`, `speech.py`, `interview.py`, plus planned Round 5 modules `remote_transports.py` and `qr.py`.
- Keep existing `~/.config/subvoz/{config.json,guion.md,interview_deck.json}` (and one-time non-destructive migration from `~/.config/mirada` and `~/.local/share/mirada/models`) fully backward-compatible on upgrade (`app_mode` defaults to `"teleprompter"`, `voice_mode` defaults to `"volume"`, `speech_lang` defaults to `"auto"`, and planned `remote_transport` defaults to `"auto"`).
- Preserve `MainWindow._actions[0]` (`action.start`), `MainWindow.remote_url`, `is_lan()` / `pick_lan_ip()` exports in `src/subvoz/remote.py`, and `RemoteBridge.start(port, token, host="0.0.0.0", lang=None) -> str` backward compatibility.
- Implement **one milestone per session**, stopping at each milestone boundary after full verification.

---

## Round 1 — Bilingual UI Finalization, Reliability & Hardening Work Packages

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **I18N-01** | **Bilingual UI (`es`/`en`) Finalization, Lint Fix & Docs Sync** | #1, #6 | S | `COMPLETED` | `feat/I18N-01-bilingual-es-en-polish` |
| **2** | **HARDEN-01** | **Prompter Lifecycle, Color Sanitization & Audio Thread Safety** | #2, #3, #4, #11 | M | `COMPLETED` | `fix/HARDEN-01-lifecycle-colors-audio-race` |
| **3** | **HARDEN-02** | **Atomic Script I/O, Error Dialogs, Live Voice Settings & Idle Efficiency** | #5, #8, #9, #12 | M | `COMPLETED` | `fix/HARDEN-02-atomic-io-voice-idle` |
| **4** | **HARDEN-03** | **Remote Control Error Honesty, Token Permissions & Disconnect UX** | #7, #10, #14 | S | `COMPLETED` | `fix/HARDEN-03-remote-ux-and-security` |
| **5** | **HARDEN-04** | **Prompter Rendering Polish & Release Readiness (`v0.5.0`)** | #13, release parity | S | `COMPLETED` | `chore/HARDEN-04-render-polish-release` |

### I18N-01: Bilingual UI (`es`/`en`) Finalization, Lint Fix & Docs Sync
- [x] Add Qt-free translation catalog `src/mirada/i18n.py` (`LANGUAGES`, `LANG_CODES`, `TEXTS`, `tr()`) covering all Spanish (`es`) and English (`en`) UI, help, sample script, and remote strings.
- [x] Add `"language"` to `src/mirada/config.py` (`DEFAULTS`, `LANGUAGES`, `sanitize()`, `parse_sections()`) and wire live language switching across `app.py`, `settings.py`, `prompter.py`, and `remote.py` without overwriting edited user scripts.
- [x] Add translation placeholder-parity, GUI language-switch, and English remote tests in `tests/test_config.py`, `tests/test_gui_smoke.py`, and `tests/test_remote.py` (`43/43` tests passing across 5 suites).
- [x] Fix `UP038` lint violations in `src/mirada/config.py:L90,L98` (`int | float`) so `ruff check .` passes with 0 errors.
- [x] Update `README.en.md` (remove outdated "interface is currently in Spanish" note), `README.md`, `CONTRIBUTING.md` (document `geometry.py` and `i18n.py`), and `CHANGELOG.md` (`## Sin publicar`) for bilingual ES/EN support.
- [x] Verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v`, `desktop-file-validate data/mirada.desktop`, and `appstreamcli validate --no-net data/io.github.jleiva831.mirada.metainfo.xml`, then commit cleanly.

### HARDEN-01: Prompter Lifecycle, Color Sanitization & Audio Thread Safety
- [x] Replace anonymous screen-signal lambdas in `src/mirada/prompter.py` with bound slots, track watched `QScreen` instances, and disconnect all `QGuiApplication`/`QScreen` connections in `closeEvent()`.
- [x] Guard `target_screen()` callers in `src/mirada/prompter.py:apply_mode()` and `src/mirada/settings.py:update_panel_hint()` when no screen is available (`None`), and align `SettingsDialog.nh` max with `RANGES["notch_height"]` (`1200`).
- [x] Snapshot `samples = self._samples` inside `VoiceMeter.feed()` (`src/mirada/audio.py`) to eliminate the check-then-append race with `end_capture()`.
- [x] Validate `text_color` and `accent_color` as `#RRGGBB` hex in `config.sanitize()` (`src/mirada/config.py`) and HTML-escape style values in `Prompter.build_doc()` (`src/mirada/prompter.py`).
- [x] Add regression tests covering prompter open/close screen-signal cleanup, invalid color rejection/escaping, `notch_height` upper bound, and concurrent `feed()`/`end_capture()` safety.

### HARDEN-02: Atomic Script I/O, Error Dialogs, Live Voice Settings & Idle Efficiency
- [x] Make `MainWindow.save_internal()` (`src/mirada/app.py`) write `~/.config/mirada/guion.md` atomically via `.md.tmp` + `replace()` and skip writes when editor content is unchanged (`_dirty` flag).
- [x] Catch `OSError` in `MainWindow.open_file()` and `save_file()`, surfacing localized error feedback (`src/mirada/i18n.py`) instead of unhandled tracebacks.
- [x] Update `MainWindow.open_settings()` to start, stop, or restart `self.voice` when `voice` or `input_device` changes while `self.prompter` is open.
- [x] Extract `Prompter.max_offset()` and clamp `self.offset` in `handle_remote("fwd")` and `wheelEvent()` as well as `tick()`.
- [x] Start `MainWindow.state_timer` only when `conf["remote"]` is active (stop it when disabled) to eliminate idle 500 ms `parse_sections()` polling.
- [x] Add regression tests covering atomic/dirty autosave, file I/O error handling, live voice setting changes, scroll upper-bound clamping, and idle timer gating.

### HARDEN-03: Remote Control Error Honesty, Token Permissions & Disconnect UX
- [x] Separate `RemoteBridge.error` from the returned URL in `src/mirada/remote.py:start()` and update `MainWindow.apply_remote()`, `show_help()`, and `update_status()` (`src/mirada/app.py`) so port-bind errors are displayed honestly as errors rather than as phone URLs.
- [x] Restrict `config.json` file permissions to `0o600` during atomic `save_conf()` (`src/mirada/config.py`) so `remote_token` is not world-readable.
- [x] Show a localized disconnected indicator in the remote control web UI (`src/mirada/remote.py`, `src/mirada/i18n.py`) when `/api/state` polling fails.
- [x] Switch `tests/test_remote.py` to `pytest.importorskip("PySide6.QtCore")` and add regression tests for port-conflict error separation, `0600` config permissions, and localized disconnect text.

### HARDEN-04: Prompter Rendering Polish & Release Readiness (`v0.5.0`)
- [x] Replace the per-pixel bottom fade loop in `Prompter.paintEvent()` (`src/mirada/prompter.py`) with a single `QLinearGradient` clipped to the rounded background `QPainterPath`, verified by corner-alpha smoke test (`tests/test_gui_smoke.py::test_prompter_fade_clipped_to_rounded_corners`).
- [x] Review module-level legacy constants (`HELP`, `SAMPLE`, `REMOTE_PAGE`) and `SettingsDialog` live calibration language consistency: removed the 3 unused aliases (`app.py`, `config.py`, `remote.py`) and documented `SettingsDialog._lang` as intentionally fixed until accepted (`settings.py`).
- [x] Prepare release parity for `v0.5.0`: synchronized `src/mirada/__init__.py:__version__`, `CHANGELOG.md`, and `data/io.github.jleiva831.mirada.metainfo.xml` `<release>` entry, and verified `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` (`58/58`), `uv build` (`mirada-0.5.0` sdist + wheel), `desktop-file-validate`, and `appstreamcli validate --no-net` (`shellcheck` not installed locally; packaging scripts untouched).

---

## Round 2 — Offline Word-Tracking Teleprompter (`SPEECH-01`–`SPEECH-02`)

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **SPEECH-01** | **Offline Streaming Word-Tracking & Script Alignment (`sherpa-onnx`)** | — | L | `COMPLETED` | `feat/SPEECH-01-word-tracking` |
| **2** | **SPEECH-02** | **Word-Tracking Layout, Alignment Performance & Cleanup Hardening** | #15, #16, #17, #18, #19 | M | `COMPLETED` | `fix/SPEECH-02-word-tracking-hardening` |

### Intent, Goals & Non-Goals
- **Why:** Volume-only voice tracking (`VoiceMeter`) advances the teleprompter on any loud sound — keyboard typing, coughs, animal noises (e.g. roosters), or off-script chatter — and forces a rigid `px/s` scroll speed.
- **Goals:**
  1. Advance the teleprompter **only when spoken words match upcoming words in the script**, tracking the speaker's actual position smoothly at their natural pace.
  2. Run **100% locally and offline** on CPU via optional `sherpa-onnx` streaming Zipformer models for English (`en`) and Spanish (`es`), never sending audio over the network.
  3. Keep the existing volume mode (`"volume"`) and fixed-speed scrolling completely intact as defaults and automatic fallbacks when `sherpa-onnx` or a language model is absent.
  4. Provide clean in-app model management in `SettingsDialog` (download with live progress & cancel, SHA-256 verification, delete) and live settings reconfiguration while the prompter is open.
- **Non-Goals / Anti-Goals:**
  - No cloud speech APIs or network calls during prompter playback.
  - No bundling 50–120 MB ONNX models inside git, wheels, `.deb`, or `AppImage` (packaging script changes for bundling `sherpa-onnx` are deferred to a separate follow-up).
  - No blocking calls or ONNX inference inside PortAudio's `_cb()` thread.
  - No jumping far ahead on a single stray/short word or jittering backward on minor repetitions.

### Specification Details

1. **Configuration (`src/mirada/config.py`)**
   - Add to `DEFAULTS`:
     - `"voice_mode": "volume"` — validated against `VOICE_MODES = ("volume", "words")`.
     - `"speech_lang": "auto"` — validated against `SPEECH_LANGS = ("auto", "en", "es")`.
   - Invalid types or unknown values fall back to `DEFAULTS` in `sanitize()`, preserving full backward compatibility with `v0.5.0` `config.json`.

2. **Script Tokenization & Sliding-Window Alignment (`src/mirada/aligner.py`, Qt-free)**
   - `normalize_word(word: str) -> str`: Unicode NFKD diacritic stripping (`áéíóúñü` → `aeiounu`), lowercase, strip apostrophes (`I'm` → `im`), strip surrounding non-alphanumeric punctuation, return `""` if empty.
   - `tokenize_script(text: str) -> list[ScriptWord]`: iterates `enumerate(text.splitlines())`, strips each line (`s = line.strip()`) to match `Prompter.build_doc()` block indices (`block_index`) and `block.text()` character spans (`char_start`, `char_end`). Skips empty lines and `#` heading lines. Splits tokens on whitespace and hyphen/dash separators (`-`, `–`, `—`) so hyphenated words align with multi-word ASR output.
   - `word_similarity(a: str, b: str) -> float`: `1.0` on exact match; `0.0` if either empty or if `min(len(a), len(b)) <= 3` and `a != b`; otherwise `1.0 - levenshtein(a, b) / max(len(a), len(b))`.
   - `ScriptAligner(words: list[ScriptWord], lookahead: int = 20)`:
     - Tracks monotonic `cursor: int` (starts at `-1`, meaning before word `0`).
     - `feed_partial(text: str) -> int | None`: normalizes incoming cumulative utterance text, inspects only words beyond already-consumed utterance prefix, and advances `cursor` only when confidence rules pass:
       - **Near match (`cursor + 1 .. cursor + 3`):** accepts either a single strong word match (`len(script_word) >= 4` and `similarity >= 0.75`) OR a 2-word ordered match (`similarity >= 0.75` for each, with exact match for `<= 3`-char words) within a 2-word span. (Prevents single short noise hallucinations like `"a"`, `"oh"`, `"the"` from advancing.)
       - **Skip-ahead match (`cursor + 4 .. cursor + lookahead`):** requires at least **2 ordered matching words** from the recent utterance tail (span `<= 3` words in the script, ending at target `idx`), with at least one word of length `>= 4` (or 3 consecutive short words). Bridges dropped/skipped words and numerals without false jumps.
       - Never moves `cursor` backward during speech.
     - `commit_endpoint(text: str) -> int | None`: runs a final `feed_partial(text)` and resets utterance-local tracking while retaining `cursor`.
     - `seek(word_index: int) -> None`: clamps to `[-1, len(words) - 1]`, updates `cursor`, and clears utterance-local tracking.
     - `word_index_for_block(block_index: int) -> int`: returns the `cursor` value right before the first spoken word at or after `block_index` (`first_idx - 1`, or `-1` if at start).

3. **Model Catalog & Secure Downloader (`src/mirada/speech_models.py`, Qt-free)**
   - Storage root: `models_dir() -> Path` = `Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "mirada" / "models"`.
   - `MODELS: dict[str, ModelSpec]` (verified `k2-fsa/sherpa-onnx` `asr-models` release archives):
     - `"en"`: `sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06` (`55 MB`, `model_type="zipformer2"`, `encoder.onnx`, `decoder.onnx`, `joiner.onnx`, `tokens.txt`, SHA-256 `c8676e5ff9ac2a85296e53ee0fd4d5fb1db6770e7a7647166eeafe349ade6834`).
     - `"es"`: `sherpa-onnx-streaming-zipformer-es-kroko-2025-08-06` (`119 MB`, `model_type="zipformer2"`, `encoder.onnx`, `decoder.onnx`, `joiner.onnx`, `tokens.txt`, SHA-256 `31b2230a95d23290b308b393da930015a4b2105cb3abb9367aed35f7fcf29cf1`).
   - `resolve_speech_lang(speech_lang: str, ui_lang: str) -> str`: `"en"` if resolved language is `"en"`, else `"es"`.
   - `is_model_installed(lang: str) -> bool`, `delete_model(lang: str) -> None`.
   - `safe_extract_tar(archive: Path, dest: Path) -> None`: Python 3.10+ safe tar.bz2 extraction allowing only regular files and directories whose resolved paths stay strictly inside `dest.resolve()`.
   - `download_model(lang: str, on_progress=None, cancel=None) -> Path`: HTTPS-only streaming download to `.tar.bz2.tmp`, live progress callback `(downloaded_bytes, total_bytes)`, cooperative `threading.Event` cancellation (`DownloadCancelled`), strict SHA-256 verification, `safe_extract_tar` to temp directory, atomic move into `model_path(lang)`, and guaranteed temp cleanup in `finally`.

4. **Streaming Audio Pipeline & `WordTracker` (`src/mirada/audio.py`, `src/mirada/speech.py`, Qt-free)**
   - `VoiceMeter` (`audio.py`): records `self.samplerate` (from `stream.samplerate`, default `16000`) and adds `set_audio_sink(sink)` with lock-free snapshot in `_cb()`, copying mono `float32` frame `indata[:, 0].copy()` to `sink(frame, self.samplerate)`. Zero change to existing RMS/calibration behavior.
   - `WordTracker` (`speech.py`):
     - Optional `import sherpa_onnx` setting `SPEECH_OK` / `SPEECH_ERR`.
     - Bounded `queue.Queue(maxsize=64)`; `push_audio(samples, samplerate)` uses `put_nowait()` and drops on `queue.Full`.
     - Caches loaded `OnlineRecognizer` keyed by `(lang, model_dir)` across prompter open/close cycles; releases on language switch or `shutdown()`.
     - Daemon worker thread consumes audio frames: when paused, drains frames without decoding and resets stream on resume; when active, calls `stream.accept_waveform(samplerate, samples)` (leveraging `sherpa-onnx`'s built-in linear resampler for 44.1/48 kHz mics), runs `while recognizer.is_ready(stream): recognizer.decode_stream(stream)`, feeds `recognizer.get_result(stream)` to `ScriptAligner`, and resets stream on `recognizer.is_endpoint(stream)`.
     - Thread-safe `seek(word_index)` sets a pending stream-reset flag processed exclusively by the worker thread (never racing on the C++ `OnlineStream`).

5. **Prompter Smooth Word-Following (`src/mirada/prompter.py`)**
   - `Prompter(conf, text, voice, tracker=None)`: backward-compatible optional `tracker` argument.
   - `build_doc()` builds `self.words = tokenize_script(self.text)`; `relayout()` computes `self.word_y: list[float]` via `QTextBlock.layout().lineForTextPosition(word.char_start)` + `blockBoundingRect(block).top()`.
   - `using_word_tracking() -> bool`: True when `conf["voice"]`, `conf["voice_mode"] == "words"`, `voice.stream is not None`, and `tracker is not None and tracker.active`.
   - `target_offset_for_word(idx: int) -> float`: clamps `word_y[idx] - text_rect().height() * 0.22` to `[0.0, max_offset()]`.
   - `tick()`: syncs pause/countdown/hover state to `tracker.set_paused(...)`; when `using_word_tracking()`, polls `tracker.word_index`, updates `self._target_offset`, and eases `self.offset` smoothly (`1 - exp(-8 * dt)`, snapping within `0.5 px`), dropping timer to `FPS_VOICE` when settled and running at `FPS_MOVING` while easing.
   - Manual overrides (`restart()`, `jump_section()`, `wheelEvent()`, `handle_remote("fwd"|"back")`) update `self._target_offset = self.offset` and call `tracker.seek(...)` to the word corresponding to the new viewport position.
   - `paintEvent()` renders localized `prompter.status_words` cleanly when word-tracking is active.

6. **Settings UI, MainWindow & Bilingual i18n (`src/mirada/settings.py`, `src/mirada/app.py`, `src/mirada/i18n.py`)**
   - `SettingsDialog`: adds `voice_mode` selector (`volume` / `words`), `speech_lang` selector (`auto` / `es` / `en`), and model management row (status label + Download / Cancel / Delete button backed by a background thread and Qt signals; cancels cleanly on dialog close). Disables volume sensitivity/calibration controls when `voice_mode == "words"` (keeping values preserved).
   - `MainWindow`: owns `self.word_tracker = WordTracker()`; configures mic + `WordTracker` + audio sink in `_configure_audio_tracking()` for both `start_prompter()` and live `open_settings()`, falling back cleanly to volume mode with localized `status.words_fallback` when `sherpa-onnx` or the model is missing; stops on `on_prompter_closed()` and shuts down on `closeEvent()`.
   - `i18n.py`: full Spanish & English translations with placeholder parity.
   - `pyproject.toml` & `install.sh` & docs: add `[project.optional-dependencies] speech = ["sherpa-onnx>=1.12"]`, optional `--speech` flag in `install.sh`, and update `README.md`, `README.en.md`, `CONTRIBUTING.md`, and `CHANGELOG.md`.

### SPEECH-01 Checklist
- [x] Add `voice_mode` and `speech_lang` to `src/mirada/config.py` + `speech` optional extra to `pyproject.toml`, with unit tests.
- [x] Implement Qt-free `src/mirada/aligner.py` (`ScriptWord`, `normalize_word`, `tokenize_script`, `word_similarity`, `ScriptAligner`) with comprehensive unit tests (including noise/chicken/keyboard rejection, Spanish accents, skips, partials, endpoints, and seeks).
- [x] Implement Qt-free `src/mirada/speech_models.py` (catalog, XDG storage, HTTPS/SHA-256 download, TarSlip-safe extraction, cancel/delete) with unit tests.
- [x] Add lock-free audio sink to `VoiceMeter` (`src/mirada/audio.py`) and implement Qt-free `src/mirada/speech.py` (`WordTracker` with bounded queue, cached recognizer, pause/seek thread safety) with unit tests.
- [x] Wire word-to-Y mapping, smooth easing, manual seek sync, and status rendering into `src/mirada/prompter.py` with offscreen GUI smoke tests.
- [x] Wire `SettingsDialog` (mode/language pickers + async model download/cancel/delete), `MainWindow` live tracking/fallback lifecycle, and bilingual `i18n.py` strings with GUI smoke tests.
- [x] Update `install.sh` (`--speech` option), `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SPEC.md`, and `PROGRESS.md`; run full verification (`ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` [`86 passed`], `PYTHONPATH="src" pytest -v` [`59 passed, 2 skipped`], `desktop-file-validate`, `appstreamcli validate --no-net`, `bash -n install.sh`, Qt-free import check).

### SPEECH-02: Word-Tracking Layout, Alignment Performance & Cleanup Hardening
- [x] Add `self._following_word` state on `Prompter` (`src/mirada/prompter.py`) so `relayout()` only recomputes `_target_offset` from `_last_word_idx` when actively following spoken words (fixing snap-back after `jump_section()`, `wheelEvent()`, remote `fwd`/`back`, or live settings sync) (#15).
- [x] Map `word_y` in `Prompter.relayout()` (`src/mirada/prompter.py`) by sequentially finding each `w.raw` inside collapsed `blk.text()` and converting to UTF-16 code units before calling `lineForTextPosition()`, fixing line drift on repeated spaces, tabs, and emojis (#16).
- [x] Eliminate off-script real-time stalls by skipping unchanged partials in `WordTracker._worker` (`src/mirada/speech.py`) and advancing `ScriptAligner.feed_partial()` (`src/mirada/aligner.py`) past already-checked identical prefixes (`max(self._utt_consumed, full_common) + 1`) (#17).
- [x] Deduplicate `word_index_for_block` into a single helper in `src/mirada/aligner.py`, remove redundant `seek_word` / double-seek plumbing from `MainWindow._configure_audio_tracking()` and `_on_prompter_voice_toggled()`, and replace direct writes to `prompter._target_offset` / `_last_word_idx` in `open_settings()` with `Prompter`'s `sync_to_offset()` method (#18).
- [x] Remove unused `WordTracker.last_heard` (`src/mirada/speech.py`) and `SettingsDialog._dl_thread` (`src/mirada/settings.py`) fields and update affected assertions in `tests/test_speech.py` (#19).
- [x] Add regression tests covering manual jump/scroll + `relayout()` (`move_camera`, `change_font`), wrapped paragraphs with double spaces and emojis, and off-script partial alignment performance/correctness; run full verification (`ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` [`90 passed`], `PYTHONPATH="src" pytest -v` [`61 passed, 2 skipped`], Qt-free import check, `desktop-file-validate`, `appstreamcli validate --no-net`) and commit on `fix/SPEECH-02-word-tracking-hardening`.

---

## Round 3 — Dual-Mode Interview & Cue-Card HUD (`INT-01`–`INT-03`)

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **INT-01** | **Multi-Tab Interview Decks, Isolated Notch Cue-Cards & Tabbed Phone Remote** | — | L | `COMPLETED` | `feat/INT-01-interview-tabs-cards-remote` |
| **2** | **INT-02** | **STAR Scenario Builder, Competency Tag Matrix, Beat Stepper & Answer Timer** | — | M | `COMPLETED` | `feat/INT-02-star-cards-tags-timer` |
| **3** | **INT-03** | **Offline Voice Beat Tracking for Interview Cards (`sherpa-onnx`)** | — | M | `COMPLETED` | `feat/INT-03-offline-voice-beat-tracking` |

### Intent, Goals & Non-Goals
- **Why:** A linear scrolling teleprompter works for prepared speeches, but during live job interviews speakers need to jump instantly across topic decks (Intro, STAR Stories, Technical, Questions), glance at isolated structured bullet/STAR cue-cards without auto-scroll bleeding into the next answer, switch cards silently from their phone or hotkeys, and optionally have offline speech tracking check off STAR beats as they speak naturally.
- **Goals (Path 2 — Dual-Mode Evolution):**
  1. Preserve classic **Teleprompter** mode (`"teleprompter"`, default) with 100% backward compatibility for `config.json`, `guion.md`, hotkeys, remote controls, and volume/word tracking.
  2. Add **Interview** mode (`"interview"`) backed by multi-tab Markdown decks (`~/.config/mirada/interview_deck.json`, atomic `0600` persistence), isolated notch cue-cards, stealth blank/hide (`H` / remote `hide`), and a tabbed + searchable phone remote (`INT-01`).
  3. Add structured **STAR Scenario** creation/templates, cross-tab competency tag filtering, `S → T → A → R` beat stepping, and a configurable answer pacing timer (`INT-02`).
  4. Reuse the existing offline `sherpa-onnx` streaming pipeline (`WordTracker`) for **Voice Beat Tracking** that checks off covered card beats monotonically during natural paraphrased speech without forcing rigid prose scrolling (`INT-03`).
- **Non-Goals / Anti-Goals:**
  - No cloud LLM/ASR APIs or external network dependencies during live interviews.
  - No desktop/loopback audio wiretapping of the interviewer's voice (phone remote + hotkeys + speaker-side local beat tracking remain predictable and zero-setup).
  - No breaking changes to `guion.md`, existing teleprompter shortcuts, or existing remote commands.

### Specification Details

#### `INT-01` — Multi-Tab Interview Decks, Isolated Notch Cue-Cards & Tabbed Phone Remote
1. **Configuration (`src/mirada/config.py`):**
   - Add `"app_mode": "teleprompter"` to `DEFAULTS`, validated against `APP_MODES = ("teleprompter", "interview")` in `sanitize()`.
   - Add `interview_deck_file() -> Path` returning `config_dir() / "interview_deck.json"`.
2. **Qt-Free Interview Deck Engine (`src/mirada/interview.py`):**
   - Dataclasses: `InterviewBeat(label: str, text: str)`, `InterviewCard(title: str, tags: tuple[str, ...], body_lines: tuple[str, ...], beats: tuple[InterviewBeat, ...], line_index: int)`, `InterviewTab(title: str, content: str)`, `InterviewDeck(tabs: list[InterviewTab], active_tab: int = 0, active_card: int = 0)`.
   - `parse_cards(content: str, lang: str = "es") -> list[InterviewCard]`: splits Markdown text on `#` / `##` headings into isolated cards; extracts optional inline bracket tags (`## Conflict with PM [conflict, leadership]` → clean title + normalized lowercase unique tags); extracts structured beats for `S:`/`T:`/`A:`/`R:` (and full `Situation:`/`Task:`/`Action:`/`Result:` / Spanish `Situación:`/`Tarea:`/`Acción:`/`Resultado:`) or `- ` / `* ` bullets; if content has non-empty body lines before any heading, wraps them in a default card so no notes are ever lost.
   - `sample_deck(lang: str = "es") -> InterviewDeck`: bilingual 4-tab starter deck (`Intro`, `STAR Stories`, `Tech & Role`, `Questions to Ask`) with realistic tagged STAR examples.
   - `load_deck(lang: str = "es") -> InterviewDeck` / `save_deck(deck: InterviewDeck) -> None`: atomic `.json.tmp` + `replace()` with `0o600` file permissions (`0o700` dir); graceful fallback to `sample_deck(lang)` on missing/corrupt JSON; `sanitize_deck(raw, lang)` clamps indices and strips invalid entries.
   - `deck_remote_state(deck: InterviewDeck) -> dict`: produces JSON-safe remote state (`tabs`, `active_tab`, `cards: [{"title", "tags"}]`, `active_card`).
3. **Dual-Mode Workspace (`src/mirada/app.py`, `src/mirada/settings.py`):**
   - Toolbar adds a compact mode selector (`QComboBox`: Teleprompter / Interview) placed after existing actions (preserving `self._actions[0]` as `action.start`), synced with `conf["app_mode"]` and `SettingsDialog`.
   - Central widget becomes a `QStackedWidget`: Page 0 keeps `self.editor` (`QPlainTextEdit` for `guion.md`); Page 1 houses the Interview workspace (`QTabWidget` of per-tab Markdown `QPlainTextEdit` editors + tab bar controls to add, rename, and remove tabs).
   - Separate dirty flags (`self._dirty` for `guion.md`, `self._deck_dirty` for `interview_deck.json`) ensure idle autosave writes zero bytes and never overwrites user-edited decks when switching UI language.
   - Open/Save in Interview mode loads/saves JSON deck files (with `.md` import into a new tab on Open), catching `OSError` cleanly with localized warnings.
4. **Isolated Cue-Card Prompter (`src/mirada/prompter.py`):**
   - `Prompter(conf, text, voice, tracker=None, *, deck=None, active_tab=0, active_card=0)` keeps full backward compatibility when `deck is None`.
   - In Interview mode (`deck is not None`):
     - Renders **only** the active card (`tab` eyebrow + card title + escaped tag pills + card body, styling recognized `S`/`T`/`A`/`R` beat prefixes cleanly with `accent_color`).
     - Static by default (`offset = 0.0`, no auto-scroll, `FPS_IDLE` when settled); manual wheel scroll and remote `back`/`fwd` clamp cleanly to `[0.0, max_offset()]`.
     - Zero countdown on live tab/card switches (`select_tab(i)`, `select_card(i)`, `next_tab(step)`, `next_card(step)`), clamping indices safely and updating `deck.active_tab` / `deck.active_card`.
     - Stealth blank/hide (`toggle_blank()`, hotkey `H`, remote `hide`): sets `self.blanked = not self.blanked` and paints fully transparent without calling `hide()` or disrupting window geometry/focus.
     - Interview hotkeys: `[` / `]` and `Tab` / `Shift+Tab` (via `focusNextPrevChild`) switch tabs; `PgUp` / `PgDn` switch cards; `1`–`9` jump to card `N` in the active tab; `H` toggles blank/hide; `←`/`→`, `N`, `+`/`-`, `M`, `Esc` unchanged.
     - Context menu exposes Tab switching, Card switching, and Blank/Show toggle.
     - Emits `deck_position_changed(int, int)` so `MainWindow` keeps active tab/card synced with remote state and persists position on close.
5. **Tabbed & Searchable Phone Remote (`src/mirada/remote.py`, `src/mirada/i18n.py`):**
   - Extend `COMMANDS` allowlist with `"tab"`, `"card"`, `"prev_tab"`, `"next_tab"`, `"hide"`.
   - Extend `RemoteBridge.state` with `app_mode`, `hidden`, `tabs`, `active_tab`, `cards`, `active_card` (preserving `open`, `paused`, `speed`, `sections`).
   - Remote web UI dynamically switches between classic teleprompter controls (`app_mode == "teleprompter"`) and Interview Cockpit (`app_mode == "interview"`): Hide/Show toggle, horizontal tab pills, client-side instant card/tag search box, card list with tag badges and active highlight, prev/next card, and scroll up/down — using DOM `textContent` strictly (never unescaped `innerHTML`).
   - Full ES/EN translations in `src/mirada/i18n.py` with placeholder parity.

#### `INT-02` — STAR Scenario Builder, Competency Tag Matrix, Beat Stepper & Answer Timer
- **Config & Settings (`src/mirada/config.py`, `src/mirada/settings.py`):** Added `interview_view` (`"card"` | `"stepper"`, default `"card"`) and `interview_target_sec` (`30..600`, default `120`) with validation/clamping in `sanitize()` and live controls in `SettingsDialog`.
- **STAR Builder & Competency Tag Matrix (`src/mirada/interview.py`, `src/mirada/app.py`):** Added Qt-free `TagMatch`, `normalize_tags()`, `format_star_card()`, `append_card_markdown()`, `all_deck_cards()`, `deck_tag_index()`, `deck_card_at()`, `format_duration()`, and `timer_zone()`. Added `StarCardDialog` (`+ STAR story` button) and a cross-tab competency tag filter & jump bar in the Interview workspace (`jump_to_deck_card()`).
- **Beat Stepper & Answer Pacing Timer (`src/mirada/prompter.py`):** Added `stepper` focus rendering (card title, active/past/upcoming beat breadcrumb, focused single-beat body with plain-prose fallback), hotkeys (`S` toggle view, `Space` / `Shift+Space` / `Backspace` beat stepping, `T` timer reset) + context menu items, top 3 px pacing progress bar clipped to the rounded path, right-aligned `M:SS / M:SS` readout shifting at 75% (`#ffb347`) and 100% (`#ff5555`), and automatic beat/timer reset on card/tab switch (`select_tab_card()`, `jump_deck_card()`).
- **Phone Remote & i18n (`src/mirada/remote.py`, `src/mirada/i18n.py`):** Added `card_jump`, `beat_next`, `beat_prev`, and `timer_reset` to `COMMANDS`, cross-tab competency tag filter chips (`#tags`) triggering `card_jump` across tabs, live pacing readout (`#pacing`) and beat stepper row (`#beatrow`) rendered strictly via DOM `textContent`, plus bilingual ES/EN strings with placeholder parity.

#### `INT-03` — Offline Voice Beat Tracking for Interview Cards
- **Qt-Free `BeatMatcher` (`src/mirada/interview.py`):** Added `parse_beat_line()`, `beat_anchors()` (accent-folded content words + metric/number tokens + short-beat fallback), and monotonic `BeatMatcher` tolerant of paraphrasing, inflections, cross-endpoint multi-sentence explanations, and off-script chatter (O(N) incremental prefix scanning; skip-ahead hits cleared on `reset_utterance()` to prevent stale cross-sentence jumps).
- **Live Aligner Swap (`src/mirada/speech.py`):** Extended `WordTracker.start(..., aligner=None)` and added lock-safe `WordTracker.set_aligner(aligner)` so switching cards or tabs in Interview mode swaps `BeatMatcher` and triggers a worker-thread `recognizer.reset(stream)` with zero model reload latency and zero stale decode bleed.
- **Interview HUD, Lifecycle & Remote (`src/mirada/prompter.py`, `src/mirada/app.py`, `src/mirada/remote.py`, `src/mirada/i18n.py`):** Activated offline beat tracking in Interview mode when `voice=True` and `voice_mode="words"`, with live `✓` beat check-off rendering in both full-card and stepper views, HUD status counter (`prompter.status_beats_voice`), `V` toggle preserving check-offs, stealth-blank (`H`) / prose-card pause gating, honest manual fallback (`status.beats_fallback`), and live remote beat pills (`#beats`, `completed_beat`, `voice_beats`) rendered strictly via `textContent`.

### INT-01 Checklist
- [x] Add `app_mode` (`teleprompter` | `interview`) and `interview_deck_file()` to `src/mirada/config.py`, with unit tests (`tests/test_config.py`).
- [x] Implement Qt-free `src/mirada/interview.py` (dataclasses, Markdown card/tag/STAR parser, bilingual sample deck, atomic `0600` JSON persistence, remote state serializer) with comprehensive unit tests (`tests/test_interview.py`).
- [x] Wire dual-mode `QStackedWidget` workspace (Teleprompter editor + multi-tab Interview deck editor with add/rename/delete tab, atomic dirty autosave, JSON/MD open/save, mode switcher in toolbar and `SettingsDialog`) in `src/mirada/app.py` and `src/mirada/settings.py`.
- [x] Implement isolated cue-card mode, static display, tab/card switching without countdown, stealth blank/hide (`H`), and hotkeys/context menu in `src/mirada/prompter.py`.
- [x] Upgrade `src/mirada/remote.py` (`COMMANDS` allowlist, dual-mode HTML/JS cockpit with tab pills, instant search, card selection, and hide/show toggle) and add full bilingual `es`/`en` translations in `src/mirada/i18n.py`.
- [x] Add unit, remote, and offscreen GUI smoke tests (`tests/test_interview.py`, `tests/test_remote.py`, `tests/test_gui_smoke.py`), verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` (`109 passed`), `PYTHONPATH="src" pytest -v` (`70 passed, 3 skipped`), Qt-free 8/8 import check, `desktop-file-validate`, `appstreamcli validate --no-net`, and `node --check` on generated remote JS, update docs/specs, and commit on `feat/INT-01-interview-tabs-cards-remote`.

### INT-02 Checklist
- [x] Add `interview_view` (`card` | `stepper`) and `interview_target_sec` (`30..600`, default `120`) to `src/mirada/config.py` and `SettingsDialog`.
- [x] Add STAR story template/builder UI and cross-tab competency tag helpers in `src/mirada/interview.py` and `src/mirada/app.py`.
- [x] Add beat-stepper focus rendering and answer pacing timer (75%/100% visual cues, auto-reset on card switch) in `src/mirada/prompter.py`.
- [x] Add cross-tab tag filter chips, beat step (`beat_next`/`beat_prev`), and `timer_reset` to `src/mirada/remote.py` and `src/mirada/i18n.py`, with full tests (`116 passed` offscreen Qt, `74 passed, 3 skipped` pure-Python, `ruff check .`, Qt-free 8/8, `node --check`, `desktop-file-validate`, `appstreamcli validate --no-net`).

### INT-03 Checklist
- [x] Implement Qt-free `BeatMatcher` in `src/mirada/interview.py` (beat anchor extraction + monotonic fuzzy beat check-off tolerant of paraphrasing/off-script speech) with unit tests.
- [x] Integrate `WordTracker` beat-tracking lifecycle for Interview mode (instant stream reset on card switch reusing cached recognizer, graceful fallback to manual mode) in `src/mirada/speech.py`, `src/mirada/app.py`, and `src/mirada/prompter.py`.
- [x] Surface live beat check-off state in the notch HUD and remote UI with full unit and offscreen GUI smoke tests (`123 passed` offscreen Qt, `78 passed, 3 skipped` pure-Python, `ruff check .`, Qt-free 8/8, `node --check`, `desktop-file-validate`, `appstreamcli validate --no-net`).

---

## Brand Transition — Subvoz Rebrand (`REBRAND-01`)

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **REBRAND-01** | **Full Rebrand to Subvoz (`v0.1.0`), Packaging/Metadata & Legacy Mirada Migration** | — | M | `COMPLETED` | `chore/REBRAND-01-subvoz` |

### REBRAND-01 Checklist
- [x] Rename Python package `src/mirada` → `src/subvoz`, CLI entrypoint `subvoz`, version `0.1.0`, env var `SUBVOZ_WAYLAND`, crash log `~/.local/state/subvoz/crash.log`, and all bilingual UI/remote strings in `src/subvoz/i18n.py`.
- [x] Refresh vector icon (`src/subvoz/subvoz.svg`) and rename bundled OFL-1.1 emoji font (`src/subvoz/fonts/SubvozEmoji.ttf` with OpenType `name` IDs 1, 3, 4, 6 updated to `Subvoz Emoji` / `SubvozEmoji`, preserving `OFL.txt`).
- [x] Implement strictly one-time, non-destructive migration from `~/.config/mirada` (`config.json`, `guion.md`, `interview_deck.json` copied atomically with `0700`/`0600`) and `~/.local/share/mirada/models` (required model files only, never re-copying after Subvoz `models_dir()` exists) with unit tests in `tests/test_config.py` and `tests/test_speech_models.py`.
- [x] Update desktop entry (`data/subvoz.desktop`), AppStream metadata (`data/io.github.liek944.subvoz.metainfo.xml`, `v0.1.0`), `install.sh`, `uninstall.sh`, `packaging/` (`.deb`, AppImage, `gh-releases-zsync|liek944|subvoz|...`, Docker tests), and `.github/workflows/{ci,release}.yml`; remove upstream mobile privacy policy `docs/privacidad-movil.md`.
- [x] Preserve MIT attribution (`Copyright (c) 2026 Mirada contributors` alongside `Copyright (c) 2026 Subvoz contributors` in `LICENSE`) and update `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `AGENTS.md`, `SPEC.md`, and `PROGRESS.md`.
- [x] Verify `ruff check .`, `QT_QPA_PLATFORM=offscreen pytest -v` (`125 passed`), `PYTHONPATH="src" pytest -v` (`80 passed, 3 skipped`), Qt-free 8/8 import check, `node --check` on ES/EN remote JS, `desktop-file-validate data/subvoz.desktop`, `appstreamcli validate --no-net data/io.github.liek944.subvoz.metainfo.xml`, `bash -n` / `sh -n` across scripts, and `uv build` (`subvoz-0.1.0`).

---

## Round 4 — Post-Rebrand Hardening, Performance & Modularity Work Packages

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **HARDEN-05** | **Interview Voice Tracking, Navigation & STAR Tag Fixes** | #20, #22, #23, #35 | M | `COMPLETED` | `fix/HARDEN-05-interview-tracking-nav` |
| **2** | **HARDEN-06** | **Deck Open Validation, Atomic Private Writes & Guard Tests** | #21, #24, #25, #29, #31 | M | `COMPLETED` | `fix/HARDEN-06-persistence-safety-tests` |
| **3** | **HARDEN-07** | **Interview Parse Caching, Diffed Remote DOM & Dead Code Cleanup** | #26, #27, #28, #32, #34 | M | `COMPLETED` | `fix/HARDEN-07-caching-remote-cleanup` |
| **4** | **HARDEN-08** | **Dual-Mode UI Separation, Disconnected Mic & Uninstaller Polish** | #30, #33, #36 | M | `COMPLETED` | `chore/HARDEN-08-modular-ui-and-polish` |

### HARDEN-05: Interview Voice Tracking, Navigation & STAR Tag Fixes
- [x] Guard `Prompter.wheelEvent()` (`src/subvoz/prompter.py`) when `self.interview_mode` is true so mouse scrolling updates `self._target_offset = self.offset` without calling `sync_to_offset()` / `tracker.seek(-1)` (#20).
- [x] Track the last displayed `(tab, card)` tuple (`_displayed_pos`) on `Prompter`, ignore out-of-range tab/card indices in `select_tab()` / `select_card()`, and return early in `select_tab_card()` when the clamped `(tab, card)` is unchanged so boundary presses never wipe the timer, scroll offset, or voice beat check-offs (#22).
- [x] Extract shared `consumed_prefix()` in `src/subvoz/aligner.py` and add consumed-utterance tracking (`_utt_consumed` + single-edit prefix tolerance) to `BeatMatcher.feed_partial()` (`src/subvoz/interview.py`) so ASR prefix revisions (e.g., `"um"` → `"uh"`) never replay already-spoken words onto upcoming beats (#23).
- [x] Strip `[` and `]` inside `normalize_tags()` (`src/subvoz/interview.py`) so bracketed tags entered in `StarCardDialog` parse cleanly (#35).
- [x] Add regression tests in `tests/test_interview.py` and `tests/test_gui_smoke.py` and pass all verification gates (`ruff check .` 0 errors, `QT_QPA_PLATFORM=offscreen pytest -v` `128 passed`, `PYTHONPATH="src" pytest -v` `82 passed, 3 skipped`, Qt-free 8/8, `desktop-file-validate`, `appstreamcli validate --no-net`).

### HARDEN-06: Deck Open Validation, Atomic Private Writes & Guard Tests
- [x] Validate in `MainWindow.open_file()` (`src/subvoz/app.py`) that `.json` files opened in Interview mode are dicts containing a non-empty `"tabs"` list with at least one dict entry before modifying `self.deck` or `self.deck_path`; otherwise show `file.open_error` (#21).
- [x] Guard numeric conversions with `is_finite_number()` / `math.isfinite()` in `config.sanitize()` (`src/subvoz/config.py`) and `interview.sanitize_deck()` (`src/subvoz/interview.py`) so `NaN`/`Infinity` fall back to defaults instead of crashing startup (#24).
- [x] Extract one shared `atomic_write_private()` helper in `src/subvoz/config.py` (enforcing `0o700` on `config_dir()`, `0o600` on temp files with `O_NOFOLLOW`, and `.tmp` cleanup on error) and reuse it across `migrate_legacy_config()`, `save_conf()`, `save_internal()` (`guion.md`), `save_deck()`, and Interview `save_file()` (`save_deck(..., self.deck_path)`) (#25, #31).
- [x] Add unit tests covering `setup_platform()`, symlink rejection in `migrate_legacy_config()` and `migrate_legacy_models()`, non-finite JSON config/deck values, non-deck `.json` open rejection, and first-run `0700`/`0600` autosave permissions (`tests/test_config.py`, `tests/test_speech_models.py`, `tests/test_interview.py`, `tests/test_gui_smoke.py`) (#29).
- [x] Verify all gates (`ruff check .` 0 errors, `QT_QPA_PLATFORM=offscreen pytest -v` `137 passed`, `PYTHONPATH="src" pytest -v` `88 passed, 3 skipped`, Qt-free 8/8, `desktop-file-validate`, `appstreamcli validate --no-net`).

### HARDEN-07: Interview Parse Caching, Diffed Remote DOM & Dead Code Cleanup
- [x] Cache parsed active-tab cards and current beats inside `Prompter.build_doc()` (`src/subvoz/prompter.py`) so `tick()` and `paintEvent()` do zero `parse_cards()` calls per frame, and cache per-tab parses in `InterviewTab.parsed_cards()` plus `_all_deck_cards` in `MainWindow` (`src/subvoz/interview.py`, `src/subvoz/app.py`) so each keystroke parses only the edited tab once and idle `push_state()` does zero parses (#26).
- [x] Diff rendered list signatures in `src/subvoz/remote.py`'s `<script>` so the 2 s poll only rebuilds `#tabs`, `#tags`, `#cards`, `#beats`, and `#secs` DOM containers when their contents or active indices change (#27).
- [x] Add a `node --check` + runtime DOM-diffing test for ES and EN `remote_page()` `<script>` blocks in `tests/test_remote.py` (skipping only if `node` is missing) so CI catches remote JS syntax errors (#28).
- [x] Remove dead `Prompter.moveEvent()`, unused `"interview_view"` remote state key, unused `"prev_tab"`/`"next_tab"` remote command plumbing, and unused `load_deck(path=)` parameter (#32).
- [x] Clamp `Prompter.jump_section()` offset to `self.max_offset()` (#34) and add regression tests; verify all gates (`ruff check .` 0 errors, `QT_QPA_PLATFORM=offscreen pytest -v` `141 passed`, `PYTHONPATH="src" pytest -v` `89 passed, 3 skipped`, Qt-free 8/8, `node --check`, `desktop-file-validate`, `appstreamcli validate --no-net`).

### HARDEN-08: Dual-Mode UI Separation, Disconnected Mic & Uninstaller Polish
- [x] Extracted `InterviewWorkspace` + `StarCardDialog` into `src/subvoz/interview_ui.py` (re-exported from `src/subvoz/app.py`) and isolated Interview HUD state, HTML building, painting, beat tracking, and controls into `InterviewHud` (`src/subvoz/interview_hud.py`), reducing `app.py` (1,091 → 705 lines) and `prompter.py` (1,203 → 907 lines) while keeping all public attributes and signatures intact (`MainWindow.editor`, `_actions[0]`, `Prompter(conf, text, voice, tracker=None, ...)`) (#30).
- [x] Preserved disconnected saved `input_device` values in `SettingsDialog.device` (`src/subvoz/settings.py`) with bilingual `settings.mic_disconnected` labels (`src/subvoz/i18n.py`) matching `screen_box` (#36).
- [x] Updated `uninstall.sh` to remove only `"$DATA/subvoz/venv"` (plus `rmdir "$DATA/subvoz"` when empty) by default while preserving `~/.local/share/subvoz/models/`, deleting `models/`, `config/subvoz`, and `~/.local/state/subvoz` only under `--purge` (#33).
- [x] Added regression tests covering disconnected mic preservation, modular `InterviewWorkspace`/`InterviewHud` separation, and `uninstall.sh` default vs `--purge` behavior (`tests/test_gui_smoke.py`, `tests/test_config.py`); verified all gates (`ruff check .` 0 errors, `QT_QPA_PLATFORM=offscreen pytest -v` `144 passed`, `PYTHONPATH="src" pytest -v` `90 passed, 3 skipped`, Qt-free 8/8, `bash -n uninstall.sh`, `desktop-file-validate`, `appstreamcli validate --no-net`).

---

## Round 5 — Compact Settings & Multi-Transport Phone Remote + QR Code Work Packages

| Priority | ID | Work Package | Findings Covered | Effort | Status | Branch |
| :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **UI-01** | **Compact Scrollable Settings Dialog (`SettingsDialog`)** | #39 | S | `COMPLETED` | `feat/UI-01-compact-scrollable-settings` |
| **2** | **REMOTE-01** | **Qt-Free Multi-Transport Discovery (`LAN` / `USB` / `Bluetooth PAN` / `Tailscale`) & Pure-Python QR Encoder** | #37, #38 | M | `PLANNED` | `feat/REMOTE-01-transports-and-qr-core` |
| **3** | **REMOTE-02** | **Multi-Transport Remote Connection Dialog, QR Renderer, Live Refresh & Firewall/Dual-Link Guidance** | #37, #38 | M | `PLANNED` | `feat/REMOTE-02-remote-dialog-qr-ui` |

### Intent, Goals & Non-Goals
- **Why:** Many ISP-managed routers enable AP/Client Isolation (or separate 2.4 GHz / 5 GHz SSIDs), blocking direct LAN traffic from a phone to Subvoz (and tools like LocalSend) even when both devices share Wi-Fi. Users with iPhone or Android phones can bypass ISP isolation cleanly via **USB Tethering** (`ipheth` / `rndis_host` / `cdc_ether`), **Bluetooth PAN** (`bnep*`), or **Tailscale** (`100.64.0.0/10`), yet Subvoz currently displays only one static LAN IP computed once at start time, requires manually typing a 22-character `?t=` token on the phone, and gives no contextual `ufw` (`172.20.10.0/28` vs `192.168.1.0/24` vs `tailscale0`) or dual-link routing hints.
- **Goals:**
  1. Finalize and commit the in-progress compact scrollable `SettingsDialog` (`UI-01`) cleanly so Settings stays usable on 800×480 / 1366×768 laptop displays.
  2. Discover and classify all reachable local phone remote endpoints (`LAN / Wi-Fi`, `USB Tethering`, `Bluetooth PAN`, `Tailscale`) and encode tokenized remote URLs into ISO/IEC 18004 QR matrices in pure Qt-free Python with **zero external dependencies** (`REMOTE-01`).
  3. Provide a dedicated, bilingual **Remote Connection Dialog** (`RemoteDialog`) with a crisp `QPainter` QR code (4-module white quiet zone), live transport picker, one-click URL copy, live interface refresh while open, and copyable contextual `ufw` + dual-link Wi-Fi tips (`REMOTE-02`).
- **Non-Goals / Anti-Goals:**
  - No native iOS/Android companion app, raw Bluetooth BLE/SPP protocol (unsupported in iOS Safari), or `iproxy` host-to-device forwarding.
  - No third-party cloud tunnel/relay dependencies (e.g., ngrok / cloudflared) or external Python QR libraries (`qrcode` / `segno`).
  - No automatic execution of `sudo ufw` or `nmcli` mutations on the user's host — Subvoz only displays copyable, interface-sanitized commands.
  - No background `QNetworkInterface`/sysfs polling when `RemoteDialog` is closed.

### Specification Details

#### `REMOTE-01` — Qt-Free Multi-Transport Discovery & Pure-Python QR Encoder
1. **Configuration (`src/subvoz/config.py`):**
   - Add `"remote_transport": "auto"` to `DEFAULTS`, validated against `REMOTE_TRANSPORTS = ("auto", "lan", "usb", "bluetooth", "tailscale")` in `sanitize()`.
2. **Qt-Free Multi-Transport Discovery (`src/subvoz/remote_transports.py`):**
   - `TRANSPORT_KINDS = ("lan", "usb", "bluetooth", "tailscale")`, `_VIRTUAL_PREFIXES`, `_CGNAT` (`100.64.0.0/10`), `_APPLE_HOTSPOT` (`172.20.10.0/28`).
   - `@dataclass(frozen=True) class RemoteEndpoint(kind: str, interface: str, ip: str, subnet: str, is_default_route: bool, driver: str = "", is_hotspot: bool = False)` with `url(port: int, token: str) -> str`.
   - `probe_linux_iface_meta(name: str) -> tuple[str, str]`: read-only Linux sysfs probe reading `/sys/class/net/<name>/device/driver` symlink basename and `DEVTYPE=` from `/sys/class/net/<name>/uevent`, rejecting invalid names containing `/` or `..` and degrading safely to `("", "")` on non-Linux or `OSError`.
   - `classify_interface(name: str, ip: str, is_p2p: bool, *, prefixlen: int = 24, driver: str = "", devtype: str = "", is_default_route: bool = False) -> RemoteEndpoint | None`:
     - Excludes loopback, link-local, public/non-private/non-CGNAT IPs, and container/VM virtual bridges (`docker`, `br-`, `virbr`, `veth`, `vmnet`, `vboxnet`, `lxc`, `lxd`, `podman`, `cni`).
     - Classifies `"tailscale"` (`ip` in `100.64.0.0/10` with `is_p2p` or `tailscale`/`utun`/`ts` prefix), `"bluetooth"` (`bnep*` or `devtype == "bluetooth"` with private IPv4), `"usb"` (driver in `ipheth`/`rndis_host`/`cdc_ether`/`cdc_ncm`/`cdc_mbim`/`qmi_wwan`, `devtype == "gadget"`, or `usb`/`rndis`/`ipheth` prefix with private IPv4 — catching Ubuntu's `enx<mac>` predictable names for iPhone USB tethering), and `"lan"` (remaining non-p2p private IPv4, flagging `is_hotspot=True` when in `172.20.10.0/28`).
     - Computes canonical network CIDR `subnet` via `ipaddress.IPv4Interface(f"{ip}/{prefixlen}").network` (clamped `prefixlen` in `8..32`; `"100.64.0.0/10"` for Tailscale).
   - `discover_endpoints(route_ip: str, raw_interfaces: Sequence[tuple], *, meta_fn=None) -> list[RemoteEndpoint]`: accepts 3-tuples `(name, ip, is_p2p)` or 4-tuples `(name, ip, is_p2p, prefixlen)`, deduplicates by `(kind, ip)`, falls back gracefully when only virtual bridges or `route_ip` exist, and returns deterministic ordering (`lan` default route → `usb` → `bluetooth` → `tailscale` → other `lan`).
   - `select_endpoint(endpoints: Sequence[RemoteEndpoint], preferred: str = "auto") -> RemoteEndpoint | None`: picks matching `preferred` kind if present, else first available in priority order.
   - `is_lan(ip: str) -> bool` and `pick_lan_ip(route_ip, interfaces) -> str` kept 100% backward-compatible and re-exported from `src/subvoz/remote.py`.
   - `ufw_command_for(endpoint: RemoteEndpoint, port: int) -> str` (validating interface names against `^[A-Za-z0-9_.:-]+$` and using `in on <iface>` for Tailscale or `from <subnet>` for LAN/USB/Bluetooth) and `needs_keep_wifi_hint(endpoint: RemoteEndpoint) -> bool` (`True` for `"usb"` and `"bluetooth"`).
3. **Qt-Free Pure-Python QR Encoder (`src/subvoz/qr.py`):**
   - ISO/IEC 18004 Byte-mode QR encoder supporting **Versions 1–10 at Error Correction Level M** (up to 213 UTF-8 bytes; raises `ValueError` on empty or oversized input).
   - `QUIET_ZONE = 4` and `encode_qr(text: str, ec_level: str = "M") -> tuple[tuple[bool, ...], ...]` implementing GF(256) Reed-Solomon EC blocks/interleaving, finder/separator/timing/alignment patterns, dark module, BCH(15,5) format bits, BCH(18,6) version bits (v7–v10), and ISO penalty-minimizing mask selection (masks 0–7).
   - Verified in `tests/test_qr.py` against ISO/IEC 18004 structural invariants and known reference QR test vectors plus realistic Subvoz tokenized URLs.

#### `REMOTE-02` — Multi-Transport Remote Connection Dialog, QR Renderer, Live Refresh & Guidance
1. **Remote Bridge Integration (`src/subvoz/remote.py`):**
   - Extend `_interfaces()` to include `entry.prefixLength()` from `QNetworkInterface` (preserving compatibility with 3-tuple test fakes).
   - Add `RemoteBridge.endpoints() -> list[RemoteEndpoint]` and `RemoteBridge.url_for(ip: str) -> str`; update `RemoteBridge.start(port, token, host="0.0.0.0", lang=None, transport="auto") -> str` to resolve the preferred transport URL while preserving default behavior and `self.error` separation on port conflicts.
2. **Qt QR Widget & Connection Dialog (`src/subvoz/remote_dialog.py`):**
   - `QrWidget(QWidget)`: renders `encode_qr(url)` via integer-scaled `QPainter` rects (`#000000` on solid `#FFFFFF`) with a strict 4-module white quiet zone so phone cameras scan reliably under dark desktop themes; renders a clean placeholder when inactive or on port error.
   - `RemoteDialog(QDialog)`: compact, screen-bounded dialog (matching `UI-01` small-screen ergonomics) displaying:
     - Honest server status (running port / disabled / port-bind error — never rendering errors as a URL or QR).
     - Transport selector listing live `LAN / Wi-Fi`, `USB Tethering`, `Bluetooth PAN`, and `Tailscale` endpoints (with interface + IP labels) and clear empty/unavailable guidance when an alternate transport isn't active yet.
     - Crisp `QrWidget` + read-only selectable URL `QLineEdit` + one-click **Copy URL** button (`QGuiApplication.clipboard()`).
     - Manual **Refresh** button + periodic 2.5 s refresh `QTimer` active **only while the dialog is open** (stopped cleanly in `done()`).
     - Contextual connection tips box showing the copyable `ufw` command for the selected transport (`172.20.10.0/28`, LAN subnet, or `tailscale0`) and, for USB/Bluetooth tethering, the concise `nmcli` `ipv4.never-default yes` tip to keep video calls on home Wi-Fi while Subvoz talks over USB/Bluetooth.
3. **App, Settings, i18n & Docs (`src/subvoz/app.py`, `src/subvoz/settings.py`, `src/subvoz/i18n.py`, `README*.md`, `CONTRIBUTING.md`, `CHANGELOG.md`):**
   - `MainWindow`: add `action.remote` toolbar entry (appended after existing actions so `self._actions[0]` stays `action.start`), `open_remote_dialog()`, and sync `conf["remote_transport"]` + `self.remote_url` + status bar when selection changes.
   - `SettingsDialog`: add compact `remote_transport` combo (`auto`/`lan`/`usb`/`bluetooth`/`tailscale`) synced with `conf["remote_transport"]` plus a button to open `RemoteDialog` (or jump directly from the toolbar).
   - `i18n.py`: add full Spanish/English strings with verified `{placeholder}` parity.
   - Update `README.md`, `README.en.md`, `CONTRIBUTING.md` (module table including `interview_ui.py`, `interview_hud.py`, `remote_transports.py`, `qr.py`, `remote_dialog.py`), and `CHANGELOG.md`.

### UI-01: Compact Scrollable Settings Dialog (`SettingsDialog`)
- [x] Wrap `SettingsDialog` form content in a `QScrollArea` (`self.scroll_area`, `self._content`) with `_ScrollWheelGuard`, `_scaled_font()`, compact paired rows, screen-bounded `_fit_to_screen()` (with `None`-screen fallback), pinned `QDialogButtonBox`, and `ensureWidgetVisible(self.calib_msg)` (`src/subvoz/settings.py`) (#39).
- [x] Add offscreen Qt regression test `test_settings_dialog_compact_and_scrollable_on_small_screens` in `tests/test_gui_smoke.py` covering 800×480 clamping, wheel-guard behavior, calibration message non-overflow, and `None`-screen fallback (`145/145` passing, `ruff check .` 0 errors).
- [x] Re-verified all gates (`ruff check .` 0 errors, `QT_QPA_PLATFORM=offscreen pytest -v` `145 passed`, `PYTHONPATH="src" pytest -v` `90 passed, 3 skipped`, Qt-free 8/8, `desktop-file-validate`, `appstreamcli validate --no-net`), recorded in `CHANGELOG.md`, updated `SPEC.md`/`PROGRESS.md`, and committed cleanly on branch `feat/UI-01-compact-scrollable-settings`.

### REMOTE-01: Qt-Free Multi-Transport Discovery (`LAN` / `USB` / `Bluetooth PAN` / `Tailscale`) & Pure-Python QR Encoder
- [ ] Add `"remote_transport": "auto"` (`REMOTE_TRANSPORTS = ("auto", "lan", "usb", "bluetooth", "tailscale")`) to `src/subvoz/config.py` with validation tests in `tests/test_config.py`.
- [ ] Implement Qt-free `src/subvoz/remote_transports.py` (`RemoteEndpoint`, `probe_linux_iface_meta()`, `classify_interface()`, `discover_endpoints()`, `select_endpoint()`, `is_lan()`, `pick_lan_ip()`, `ufw_command_for()`, `needs_keep_wifi_hint()`) and delegate/re-export `is_lan()` / `pick_lan_ip()` from `src/subvoz/remote.py` (#37).
- [ ] Implement Qt-free, dependency-free ISO/IEC 18004 Byte-mode QR encoder `src/subvoz/qr.py` (`encode_qr()`, `QUIET_ZONE = 4`, Versions 1–10 Level M) (#38).
- [ ] Add pure-Python unit test suites `tests/test_remote_transports.py` (Wi-Fi, Ubuntu `enx*` iPhone `ipheth` USB tether, Android `rndis_host` USB tether, `bnep0` Bluetooth PAN, `tailscale0`/`utun*` CGNAT, Docker/virtual bridge exclusion, UFW/interface sanitization) and `tests/test_qr.py` (ISO structural checks, reference test vectors, realistic tokenized Subvoz URLs, invalid/oversized error handling).
- [ ] Verify all gates (`ruff check .`, offscreen + pure-Python `pytest`, Qt-free 10/10 import check, `desktop-file-validate`, `appstreamcli validate --no-net`), update `SPEC.md`/`PROGRESS.md`, and commit on `feat/REMOTE-01-transports-and-qr-core`.

### REMOTE-02: Multi-Transport Remote Connection Dialog, QR Renderer, Live Refresh & Firewall/Dual-Link Guidance
- [ ] Extend `RemoteBridge` (`src/subvoz/remote.py`) to capture interface prefix lengths, expose `endpoints()` and `url_for()`, and honor `transport` preference in `start()` while keeping port-conflict error honesty and backward-compatible signatures (#37).
- [ ] Implement `QrWidget` (integer-scaled `QPainter` QR renderer with 4-module white quiet zone) and `RemoteDialog` (transport picker, URL copy, live 2.5 s refresh while open with clean stop on close, contextual `ufw` + dual-link Wi-Fi tips) in `src/subvoz/remote_dialog.py` (#37, #38).
- [ ] Wire `action.remote` / `open_remote_dialog()` into `MainWindow` (`src/subvoz/app.py`, preserving `_actions[0]` as `action.start`), add `remote_transport` selector to `SettingsDialog` (`src/subvoz/settings.py`), and add full bilingual `es`/`en` translations in `src/subvoz/i18n.py`.
- [ ] Add offscreen Qt tests in `tests/test_remote.py` and `tests/test_gui_smoke.py` verifying `QrWidget` white quiet-zone & dark module pixels, `RemoteDialog` transport switching, clipboard copy, port-error honesty (no QR/URL on bind failure), refresh timer stop on close, and `MainWindow` toolbar/status/config persistence.
- [ ] Update `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SPEC.md`, and `PROGRESS.md`; verify all gates (`ruff check .`, offscreen + pure-Python `pytest`, Qt-free 10/10, `node --check`, `desktop-file-validate`, `appstreamcli validate --no-net`) and commit on `feat/REMOTE-02-remote-dialog-qr-ui`.
