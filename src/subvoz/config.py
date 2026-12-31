"""Configuración persistente, guion de ejemplo y utilidades sin dependencias de Qt."""
from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

from .i18n import LANG_CODES, tr

APP = "Subvoz"

_LEGACY_FILES: tuple[str, ...] = ("config.json", "guion.md", "interview_deck.json")


def _xdg_config_base() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config"))


def config_dir() -> Path:
    return _xdg_config_base() / "subvoz"


def _legacy_config_dir() -> Path:
    return _xdg_config_base() / "mirada"


def migrate_legacy_config() -> bool:
    """Copia una sola vez (sin borrar) los archivos heredados de ~/.config/mirada."""
    dst = config_dir()
    if dst.exists():
        return False
    src = _legacy_config_dir()
    if not src.is_dir() or src.is_symlink():
        return False

    candidates = [name for name in _LEGACY_FILES if (src / name).is_file() and not (src / name).is_symlink()]
    if not candidates:
        return False

    copied = False
    try:
        dst.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(dst, 0o700)
    except OSError:
        return False

    for name in candidates:
        target = dst / name
        tmp = dst / f".{name}.migrate.tmp"
        try:
            data = (src / name).read_bytes()
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.fchmod(fd, 0o600)
                f = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with f:
                f.write(data)
            tmp.replace(target)
            copied = True
        except OSError:
            tmp.unlink(missing_ok=True)
    return copied


def config_file() -> Path:
    return config_dir() / "config.json"


def script_file() -> Path:
    return config_dir() / "guion.md"


def interview_deck_file() -> Path:
    return config_dir() / "interview_deck.json"


DEFAULTS: dict = {
    "language": "es",           # es | en
    "app_mode": "teleprompter", # teleprompter | interview
    "interview_view": "card",   # card | stepper
    "interview_target_sec": 120,# segundos objetivo por respuesta en entrevista
    "mode": "notch",            # notch | floating
    "notch_width_pct": 32,      # % del ancho de la pantalla
    "notch_height": 150,
    "screen": "",               # nombre de la pantalla; vacío = principal
    "camera_x_pct": 50,         # posición horizontal de la cámara, 0-100
    "panel_mode": "below",      # below | over (respecto de un panel superior)
    "float_geometry": [200, 200, 760, 300],
    "font_size": 26,
    "text_color": "#f2f2f2",
    "accent_color": "#ff7a59",
    "bg_opacity": 235,
    "speed": 45,                # píxeles por segundo
    "voice": True,
    "voice_mode": "volume",     # volume | words
    "speech_lang": "auto",      # auto | en | es
    "sensitivity": 55,          # 0-100
    "input_device": "",         # vacío = por defecto
    "mirror": False,
    "countdown": 3,
    "hover_pause": True,
    "remote": False,
    "remote_port": 8765,
    "remote_token": "",
}

# Rangos válidos para los valores numéricos (se recortan al cargar).
RANGES: dict[str, tuple[int, int]] = {
    "notch_width_pct": (15, 100),
    "camera_x_pct": (0, 100),
    "notch_height": (60, 1200),
    "font_size": (10, 90),
    "bg_opacity": (80, 255),
    "speed": (5, 300),
    "sensitivity": (0, 100),
    "countdown": (0, 10),
    "interview_target_sec": (30, 600),
    "remote_port": (1024, 65535),
}

APP_MODES = ("teleprompter", "interview")
INTERVIEW_VIEWS = ("card", "stepper")
MODES = ("notch", "floating")
PANEL_MODES = ("below", "over")
VOICE_MODES = ("volume", "words")
SPEECH_LANGS = ("auto", "en", "es")
LANGUAGES = LANG_CODES
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def is_hex_color(val: object) -> bool:
    return isinstance(val, str) and bool(_HEX_COLOR.fullmatch(val))


def new_token() -> str:
    return secrets.token_urlsafe(16)


def sanitize(raw: object) -> dict:
    """Combina `raw` con los valores por defecto, descartando claves
    desconocidas y valores de tipo incorrecto o fuera de rango."""
    conf = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    if not isinstance(raw, dict):
        raw = {}
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        val = raw[key]
        if isinstance(default, bool):
            if isinstance(val, bool):
                conf[key] = val
        elif isinstance(default, int):
            if isinstance(val, int | float) and not isinstance(val, bool):
                lo, hi = RANGES.get(key, (-(10**9), 10**9))
                conf[key] = max(lo, min(hi, int(val)))
        elif isinstance(default, str):
            if isinstance(val, str):
                conf[key] = val
        elif isinstance(default, list):
            if (isinstance(val, list) and len(val) == len(default)
                    and all(isinstance(x, int | float) and not isinstance(x, bool) for x in val)):
                conf[key] = [int(x) for x in val]
    if conf["language"] not in LANGUAGES:
        conf["language"] = DEFAULTS["language"]
    if conf["app_mode"] not in APP_MODES:
        conf["app_mode"] = DEFAULTS["app_mode"]
    if conf["interview_view"] not in INTERVIEW_VIEWS:
        conf["interview_view"] = DEFAULTS["interview_view"]
    if conf["mode"] not in MODES:
        conf["mode"] = DEFAULTS["mode"]
    if conf["panel_mode"] not in PANEL_MODES:
        conf["panel_mode"] = DEFAULTS["panel_mode"]
    if conf["voice_mode"] not in VOICE_MODES:
        conf["voice_mode"] = DEFAULTS["voice_mode"]
    if conf["speech_lang"] not in SPEECH_LANGS:
        conf["speech_lang"] = DEFAULTS["speech_lang"]
    for key in ("text_color", "accent_color"):
        if not is_hex_color(conf[key]):
            conf[key] = DEFAULTS[key]
    # Códigos antiguos (cortos) se reemplazan por uno más largo.
    if len(conf["remote_token"]) < 16:
        conf["remote_token"] = new_token()
    return conf


def load_conf() -> dict:
    migrate_legacy_config()
    try:
        raw = json.loads(config_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return sanitize(raw)


def save_conf(conf: dict) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        f = os.fdopen(fd, "w", encoding="utf-8")
    except BaseException:
        os.close(fd)
        raise
    with f:
        f.write(json.dumps(conf, indent=2, ensure_ascii=False))
    tmp.replace(path)


def parse_sections(text: str, lang: str = "es") -> list[tuple[str, int]]:
    """Devuelve [(título, índice_de_línea)] para líneas que empiezan con #."""
    out: list[tuple[str, int]] = []
    for i, line in enumerate(text.splitlines()):
        s = line.strip()
        if s.startswith("#"):
            out.append((s.lstrip("#").strip() or tr(lang, "section.default", n=len(out) + 1), i))
    return out


def reading_minutes(text: str, wpm: int = 140) -> float:
    return len(text.split()) / float(wpm)
