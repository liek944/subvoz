# Subvoz

**An under-webcam teleprompter & interview cue-card HUD for Linux** (and macOS, [experimental](#macos-experimental)). Subvoz sits in a strip at the top edge of your screen, right under the webcam, so you keep natural eye contact while speaking — 100% local and offline.

[Español](README.md) · [MIT](LICENSE) license · Evolved from [Mirada](https://github.com/jleiva831/mirada)

![Subvoz under the webcam](docs/img/hero.png)

![Demo: offline voice-following Teleprompter and Interview STAR cue-card beat tracking](docs/img/demo.gif)

## Features

- **Notch mode:** a strip centered under the webcam, always on top of other windows.
- **Floating mode:** a window you can move and resize.
- **Offline voice tracking:** scrolls only while you speak — by volume (default) or offline word recognition (`sherpa-onnx`, EN/ES), never sending audio anywhere.
- **Sections:** lines starting with `#` become sections you can jump to with `1-9` or `PgUp`/`PgDn`.
- **Interview Mode (dual-mode):** switch between *Teleprompter* and *Interview* in the toolbar or Settings for multi-tab isolated cue-cards (STAR `S:`/`T:`/`A:`/`R:` story builder, cross-tab `[tag]` competency filter, full-card or beat-stepper `S` view, answer pacing timer with 75%/100% cues, optional offline voice beat check-off `V` with `sherpa-onnx`), instant stealth hide (`H`), and phone remote with tabs, cross-tab tag chips, live beat check-offs, and beat stepping.
- **Remote control** from your phone over Wi-Fi/LAN, USB Tethering, Bluetooth PAN, or Tailscale with a scannable QR code, one-click URL copy, and contextual firewall guidance (optional, token-authenticated, off by default).
- **Language:** bilingual Spanish and English interface (configurable in **Settings**).
- **Automatic one-time migration from Mirada:** if you already have files in `~/.config/mirada` or models in `~/.local/share/mirada/models`, Subvoz copies them once on first run without deleting the originals.
- Mirror mode, countdown, text color and size, background opacity, color emoji fallback.

## Install

### .deb or AppImage (recommended)

Download the file from the [latest release](https://github.com/liek944/subvoz/releases/latest) (once one is published). Both ship their own Python and Qt, so no `pip` is needed. Tested on Debian 12 and 13 and Ubuntu 22.04 and 24.04 (the AppImage should run on any distribution with a recent glibc). `apt` only fetches missing system libraries (e.g. `libxcb-cursor0`), so it needs access to your distribution's package mirrors.

```bash
# Debian 12+ / Ubuntu 22.04+ / Mint / Pop!_OS
sudo apt install ./subvoz_VERSION_amd64.deb

# any x86_64 distribution
chmod +x Subvoz-VERSION-x86_64.AppImage
./Subvoz-VERSION-x86_64.AppImage
```

The `.deb` installs to `/opt/subvoz` and provides the `subvoz` command; remove it with `sudo apt remove subvoz`. The AppImage already contains `xcb-cursor` and PortAudio; voice tracking additionally needs ALSA on the system (`libasound2`, plus `libjack-jackd2-0` on minimal systems), which any regular desktop already has; without FUSE run it with `--appimage-extract-and-run`. To update the AppImage without downloading it all again, use [AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate) or [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever). To verify a download: `sha256sum --check --ignore-missing SHA256SUMS`, with the `SHA256SUMS` from the same release. To build them yourself: `bash packaging/build-deb.sh` and `bash packaging/build-appimage.sh` (output in `dist/`, see `packaging/`).

### From source

```bash
git clone https://github.com/liek944/subvoz.git
cd subvoz
bash install.sh
```

The installer puts everything in `~/.local` (no sudo) and adds Subvoz to your app menu. You can also run `pipx install git+https://github.com/liek944/subvoz.git`.

For optional offline word and interview beat tracking (`sherpa-onnx`), install with the `speech` extra:

```bash
bash install.sh --speech
# or with pip:
pip install 'subvoz[speech]'
```

Then open **Settings → Voice mode**, select *By words (offline)*, and download the English or Spanish model directly in Settings (models are stored on demand in `~/.local/share/subvoz/models/`).

System libraries: PortAudio (for voice tracking) and `xcb-cursor` (for Qt).

- Debian/Ubuntu: `sudo apt install python3-venv libportaudio2 libxcb-cursor0`
- Fedora: `sudo dnf install portaudio xcb-util-cursor`
- Arch: `sudo pacman -S portaudio xcb-util-cursor`

Uninstall with `bash uninstall.sh`. Add `--purge` to also delete `~/.config/subvoz`.

### macOS (experimental)

Subvoz runs on macOS from source; there's no `.app` yet. To install it:

```bash
brew install uv
uv tool install git+https://github.com/liek944/subvoz.git
subvoz
```

`pipx install git+https://github.com/liek944/subvoz.git` works too. You don't need to install PortAudio: the macOS build of `sounddevice` already bundles it.

- **Microphone:** the first time, macOS asks the app you launched Subvoz from (Terminal, iTerm…) for microphone access. If you denied it, turn it on in *System Settings → Privacy & Security → Microphone*.
- **Remote control:** if the macOS firewall is on, turning on the remote control shows *Do you want the application “Python” to accept incoming network connections?* Choose *Allow*, or your phone won't be able to connect.
- **Menu bar:** with *Over panel*, the notch sits on top of the menu bar, as close to the camera as possible. With *Below top panel* it sits just under it.
- The menu bar shows the app as “Python”.

## Usage

Open **Subvoz** from the menu or run `subvoz`. Switch between **Teleprompter** and **Interview** in the toolbar, write your script or cue-card tabs, and press **▶ Start prompter** (Ctrl+Enter).

| Key | Action |
|---|---|
| Space | Pause / resume (Teleprompter) · Next beat (Interview; Shift+Space: previous) |
| ↑ / ↓ | Faster / slower |
| PgUp / PgDn | Previous / next section or card |
| 1-9 | Jump to section / card N |
| Home | Back to the start |
| [ / ] or Tab | Previous / next tab (Interview) |
| S | Toggle full card / beat stepper view (Interview) |
| T | Reset answer timer (Interview) |
| H | Instantly hide / show notch (Interview) |
| V | Toggle voice tracking |
| N | Toggle notch / floating mode |
| ← / → | Move the notch to line it up with the camera (Shift: faster) |
| M | Mirror mode |
| + / − | Font size |
| Esc | Close the prompter |

The interface is available in Spanish and English (switch in **Settings → Language**). Additional translations are welcome.

### Screens, camera and panels

In **Settings** you can pick the interface language, which monitor the prompter uses, where your camera is (center, left, right or an exact percentage) and whether the notch goes below a top panel (default) or over it (for auto-hiding panels). The notch width is a percentage of the screen, so it looks right on a 1366 px laptop and on a 4K monitor. Subvoz repositions itself when the resolution, panel or monitors change, and redraws less often while paused to save battery.

### Phone remote control

Enable **Remote** in **Settings** or click **Remote** in the toolbar to open the connection dialog with a scannable **QR code**, one-click URL copy, live interface refresh, and transport switching across **LAN / Wi-Fi**, **USB Tethering** (iPhone/Android), **Bluetooth PAN**, and **Tailscale** (helpful when an ISP router enables Wi-Fi AP/Client isolation). The dialog also displays copyable `ufw` rules scoped to the active subnet or interface (`192.168.1.0/24`, `172.20.10.0/28`, or `tailscale0`) and a dual-link `nmcli` tip (`ipv4.never-default yes`) so video calls stay on Wi-Fi while Subvoz uses USB/Bluetooth tethering.

## Limitations on Linux

- **Wayland:** Subvoz runs through XWayland so it can stay pinned on top. Set `SUBVOZ_WAYLAND=1` to force native Wayland, which may lose always-on-top.
- **Screen sharing:** Linux has no standard way to hide a window from captures. Share a single window instead of the whole screen.
- **Voice:** **By volume** mode (default) detects speech from microphone loudness; in a noisy room, use **Settings → Calibrate with 3 s of silence** or a headset. With the optional `speech` extra and **By words (offline)** mode, Subvoz follows your actual spoken words or interview card beats in English or Spanish using local models stored in `~/.local/share/subvoz/models/` so background noise and off-script chatter won't advance the script.

Configuration, autosaved script (`guion.md`), and interview deck (`interview_deck.json`) live in `~/.config/subvoz/`. Crash logs are written to `~/.local/state/subvoz/crash.log`.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
ruff check . && pytest
python -m subvoz
```

## License & Attribution

[MIT](LICENSE). Subvoz started as a fork of [Mirada](https://github.com/jleiva831/mirada) (MIT) and evolved into a bilingual dual-mode teleprompter and offline interview cue-card HUD. Subvoz uses [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/) (LGPL-3.0) and bundles Noto Color Emoji ([OFL-1.1](src/subvoz/fonts/OFL.txt)) as a fallback font.
