import json
import stat

from subvoz import config
from subvoz.config import DEFAULTS, parse_sections, reading_minutes, sanitize


def test_sanitize_defaults_for_garbage():
    for raw in (None, [], "x", 3):
        conf = sanitize(raw)
        assert {k: v for k, v in conf.items() if k != "remote_token"} == \
               {k: v for k, v in DEFAULTS.items() if k != "remote_token"}


def test_sanitize_drops_wrong_types_and_unknown_keys():
    conf = sanitize({"font_size": "grande", "voice": 1, "mode": "raro", "zzz": 1,
                     "float_geometry": [1, 2, 3]})
    assert conf["font_size"] == DEFAULTS["font_size"]
    assert conf["voice"] is DEFAULTS["voice"]
    assert conf["mode"] == "notch"
    assert conf["float_geometry"] == DEFAULTS["float_geometry"]
    assert "zzz" not in conf


def test_sanitize_clamps_ranges():
    conf = sanitize({"speed": 10_000, "font_size": 1, "remote_port": 80, "sensitivity": 55.7})
    assert conf["speed"] == 300
    assert conf["font_size"] == 10
    assert conf["remote_port"] == 1024
    assert conf["sensitivity"] == 55


def test_short_token_is_replaced():
    assert len(sanitize({"remote_token": "abc"})["remote_token"]) >= 16
    tok = "x" * 22
    assert sanitize({"remote_token": tok})["remote_token"] == tok


def test_defaults_not_shared_between_calls():
    a = sanitize({})
    a["float_geometry"][0] = 999
    assert sanitize({})["float_geometry"][0] == DEFAULTS["float_geometry"][0]


def test_load_and_save_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config.load_conf()["mode"] == "notch"          # sin archivo
    conf = config.load_conf()
    conf["speed"] = 77
    config.save_conf(conf)
    assert json.loads((tmp_path / "subvoz" / "config.json").read_text())["speed"] == 77
    assert config.load_conf()["speed"] == 77


def test_load_corrupt_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "subvoz").mkdir()
    (tmp_path / "subvoz" / "config.json").write_text("{no es json")
    assert config.load_conf()["speed"] == DEFAULTS["speed"]


def test_parse_sections():
    text = "# Uno\nhola\n\n## Dos\n#\nfin"
    assert parse_sections(text) == [("Uno", 0), ("Dos", 3), ("Sección 3", 4)]
    assert parse_sections("") == []


def test_reading_minutes():
    assert reading_minutes("palabra " * 140) == 1.0


def test_new_layout_options_validated():
    conf = sanitize({"panel_mode": "raro", "camera_x_pct": 150, "notch_width_pct": 3, "screen": 5})
    assert conf["panel_mode"] == "below"
    assert conf["camera_x_pct"] == 100
    assert conf["notch_width_pct"] == 15
    assert conf["screen"] == ""


def test_old_pixel_width_is_ignored():
    conf = sanitize({"notch_width": 620})
    assert "notch_width" not in conf
    assert conf["notch_width_pct"] == DEFAULTS["notch_width_pct"]


def test_language_option_and_translations():
    from string import Formatter

    from subvoz.i18n import TEXTS, tr

    assert sanitize({"language": "en"})["language"] == "en"
    assert sanitize({"language": "fr"})["language"] == "es"
    assert sanitize({"language": 123})["language"] == "es"
    assert parse_sections("#\n", lang="en") == [("Section 1", 0)]
    assert tr("unknown", "action.settings") == "Ajustes"

    fmt = Formatter()
    for key, (es, en) in TEXTS.items():
        assert es and en, key
        es_fields = {f for _, f, _, _ in fmt.parse(es) if f is not None}
        en_fields = {f for _, f, _, _ in fmt.parse(en) if f is not None}
        assert es_fields == en_fields, key


def test_sanitize_validates_hex_colors():
    valid = sanitize({"text_color": "#AbCdEf", "accent_color": "#001122"})
    assert valid["text_color"] == "#AbCdEf"
    assert valid["accent_color"] == "#001122"

    for bad in ("red", "#fff", "#12345g", "#123456\n", '#fff"><b>x</b>', 123, None):
        conf = sanitize({"text_color": bad, "accent_color": bad})
        assert conf["text_color"] == DEFAULTS["text_color"]
        assert conf["accent_color"] == DEFAULTS["accent_color"]


def test_save_conf_sets_0600_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = config.load_conf()
    config.save_conf(conf)

    cfg = tmp_path / "subvoz" / "config.json"
    assert stat.S_IMODE(cfg.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600

    # Incluso si existían permisos laxos en config.json o .tmp, save_conf los restringe a 0600.
    cfg.chmod(0o644)
    tmp = cfg.with_suffix(".json.tmp")
    tmp.write_text("{}", encoding="utf-8")
    tmp.chmod(0o644)
    config.save_conf(conf)
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
    assert not tmp.exists()


def test_voice_mode_and_speech_lang_validated():
    from subvoz.config import SPEECH_LANGS, VOICE_MODES

    assert VOICE_MODES == ("volume", "words")
    assert SPEECH_LANGS == ("auto", "en", "es")
    assert sanitize({})["voice_mode"] == "volume"
    assert sanitize({})["speech_lang"] == "auto"
    assert sanitize({"voice_mode": "words", "speech_lang": "en"})["voice_mode"] == "words"
    assert sanitize({"voice_mode": "words", "speech_lang": "es"})["speech_lang"] == "es"
    for bad in ("magic", 123, None, True):
        c = sanitize({"voice_mode": bad, "speech_lang": bad})
        assert c["voice_mode"] == "volume"
        assert c["speech_lang"] == "auto"


def test_remote_transport_validated():
    from subvoz.config import REMOTE_TRANSPORTS

    assert REMOTE_TRANSPORTS == ("auto", "lan", "usb", "bluetooth", "tailscale")
    assert sanitize({})["remote_transport"] == "auto"
    for valid in REMOTE_TRANSPORTS:
        assert sanitize({"remote_transport": valid})["remote_transport"] == valid
    for bad in ("wifi", "hotspot", 42, None, True):
        assert sanitize({"remote_transport": bad})["remote_transport"] == "auto"


def test_app_mode_validated_and_deck_path(tmp_path, monkeypatch):
    from subvoz.config import APP_MODES, interview_deck_file

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert APP_MODES == ("teleprompter", "interview")
    assert sanitize({})["app_mode"] == "teleprompter"
    assert sanitize({"app_mode": "interview"})["app_mode"] == "interview"
    for bad in ("cards", 42, None, False):
        assert sanitize({"app_mode": bad})["app_mode"] == "teleprompter"
    assert interview_deck_file() == tmp_path / "subvoz" / "interview_deck.json"


def test_interview_view_and_target_sec_validated():
    from subvoz.config import INTERVIEW_VIEWS, RANGES

    assert INTERVIEW_VIEWS == ("card", "stepper")
    assert RANGES["interview_target_sec"] == (30, 600)
    assert sanitize({})["interview_view"] == "card"
    assert sanitize({})["interview_target_sec"] == 120
    assert sanitize({"interview_view": "stepper", "interview_target_sec": 90})["interview_view"] == "stepper"
    assert sanitize({"interview_target_sec": 90})["interview_target_sec"] == 90
    assert sanitize({"interview_target_sec": 5})["interview_target_sec"] == 30
    assert sanitize({"interview_target_sec": 9999})["interview_target_sec"] == 600
    for bad in ("full", 42, None, True):
        c = sanitize({"interview_view": bad, "interview_target_sec": bad})
        assert c["interview_view"] == "card"
        expected_target = 42 if isinstance(bad, int) and not isinstance(bad, bool) else 120
        assert c["interview_target_sec"] == expected_target


def test_migrate_legacy_config_once_non_destructive(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    legacy = tmp_path / "mirada"
    legacy.mkdir()
    (legacy / "config.json").write_text(json.dumps({"speed": 88, "language": "en"}), encoding="utf-8")
    (legacy / "guion.md").write_text("# Heredado\nHola", encoding="utf-8")
    (legacy / "interview_deck.json").write_text(
        json.dumps({"version": 1, "active_tab": 0, "active_card": 0, "tabs": [{"title": "T", "content": "# C\n- B"}]}),
        encoding="utf-8",
    )
    (legacy / "extra.txt").write_text("ignored", encoding="utf-8")

    # Primera carga: copia los archivos conocidos sin borrar el directorio heredado.
    conf = config.load_conf()
    assert conf["speed"] == 88
    assert conf["language"] == "en"

    dst = tmp_path / "subvoz"
    assert stat.S_IMODE(dst.stat().st_mode) == 0o700
    for name in ("config.json", "guion.md", "interview_deck.json"):
        assert (dst / name).is_file()
        assert stat.S_IMODE((dst / name).stat().st_mode) == 0o600
    assert not (dst / "extra.txt").exists()
    assert (legacy / "config.json").is_file()

    # Segunda ejecución: si ~/.config/subvoz ya existe, nunca sobrescribe cambios nuevos.
    conf["speed"] = 123
    config.save_conf(conf)
    (legacy / "config.json").write_text(json.dumps({"speed": 50}), encoding="utf-8")
    assert config.migrate_legacy_config() is False
    assert config.load_conf()["speed"] == 123


def test_sanitize_and_load_reject_non_finite_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for bad in (float("nan"), float("inf"), float("-inf")):
        conf = sanitize(
            {
                "speed": bad,
                "interview_target_sec": bad,
                "float_geometry": [bad, 0, 100, 100],
            }
        )
        assert conf["speed"] == DEFAULTS["speed"]
        assert conf["interview_target_sec"] == DEFAULTS["interview_target_sec"]
        assert conf["float_geometry"] == DEFAULTS["float_geometry"]

    # Enteros gigantes no fallan con OverflowError en math.isfinite() y se recortan al máximo.
    assert sanitize({"speed": 10**400})["speed"] == config.RANGES["speed"][1]

    cfg_dir = tmp_path / "subvoz"
    cfg_dir.mkdir()
    (cfg_dir / "config.json").write_text(
        '{"speed": NaN, "font_size": 32, "float_geometry": [Infinity, 0, 100, 100]}',
        encoding="utf-8",
    )
    loaded = config.load_conf()
    assert loaded["speed"] == DEFAULTS["speed"]
    assert loaded["float_geometry"] == DEFAULTS["float_geometry"]
    assert loaded["font_size"] == 32


def test_atomic_write_private_permissions_and_cleanup(tmp_path, monkeypatch):
    from pathlib import Path

    import pytest

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg_dir = config.config_dir()
    cfg_dir.mkdir(mode=0o755)
    cfg_dir.chmod(0o755)

    target = config.config_file()
    config.atomic_write_private(target, '{"speed": 60}')
    assert stat.S_IMODE(cfg_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert not target.with_name("config.json.tmp").exists()

    # Fuera de config_dir(), mantiene permisos del directorio externo y escribe archivo en 0600.
    ext_dir = tmp_path / "exports"
    ext_dir.mkdir(mode=0o755)
    ext_dir.chmod(0o755)
    ext_file = ext_dir / "out.json"
    config.atomic_write_private(ext_file, "{}")
    assert stat.S_IMODE(ext_dir.stat().st_mode) == 0o755
    assert stat.S_IMODE(ext_file.stat().st_mode) == 0o600

    # Si falla replace(), limpia el .tmp y preserva el archivo previo intacto.
    def fail_replace(self, _dst):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError):
        config.atomic_write_private(target, '{"speed": 99}')
    assert not target.with_name("config.json.tmp").exists()
    assert target.read_text(encoding="utf-8") == '{"speed": 60}'


def test_migrate_legacy_config_rejects_symlinks(tmp_path, monkeypatch):
    # 1. Directorio legado enlazado simbólicamente se rechaza por completo.
    xdg1 = tmp_path / "case1"
    xdg1.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg1))
    real_dir = tmp_path / "real_mirada"
    real_dir.mkdir()
    (real_dir / "config.json").write_text('{"speed": 77}', encoding="utf-8")
    (xdg1 / "mirada").symlink_to(real_dir)
    assert config.migrate_legacy_config() is False
    assert not (xdg1 / "subvoz").exists()

    # 2. Enlace simbólico individual se ignora mientras los archivos regulares sí se copian.
    xdg2 = tmp_path / "case2"
    (xdg2 / "mirada").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg2))
    secret = tmp_path / "secret.json"
    secret.write_text('{"speed": 99}', encoding="utf-8")
    (xdg2 / "mirada" / "config.json").symlink_to(secret)
    (xdg2 / "mirada" / "guion.md").write_text("# Regular\nOK", encoding="utf-8")
    assert config.migrate_legacy_config() is True
    assert not (xdg2 / "subvoz" / "config.json").exists()
    assert (xdg2 / "subvoz" / "guion.md").read_text(encoding="utf-8") == "# Regular\nOK"
    assert stat.S_IMODE((xdg2 / "subvoz").stat().st_mode) == 0o700
    assert stat.S_IMODE((xdg2 / "subvoz" / "guion.md").stat().st_mode) == 0o600

    # 3. Directorio legado que solo contiene enlaces simbólicos no crea subvoz/.
    xdg3 = tmp_path / "case3"
    (xdg3 / "mirada").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg3))
    (xdg3 / "mirada" / "config.json").symlink_to(secret)
    assert config.migrate_legacy_config() is False
    assert not (xdg3 / "subvoz").exists()

    # 4. Enlace roto en destino ~/.config/subvoz se omite sin fallar.
    xdg4 = tmp_path / "case4"
    (xdg4 / "mirada").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg4))
    (xdg4 / "mirada" / "config.json").write_text('{"speed": 77}', encoding="utf-8")
    (xdg4 / "subvoz").symlink_to(tmp_path / "does_not_exist")
    assert config.migrate_legacy_config() is False


def test_uninstall_script_preserves_models_unless_purge(tmp_path):
    import shutil
    import subprocess
    from pathlib import Path

    import pytest

    script = Path(__file__).resolve().parents[1] / "uninstall.sh"
    bash = shutil.which("bash")
    if not script.is_file() or not bash:
        pytest.skip("uninstall.sh or bash unavailable")

    def setup_tree(root: Path) -> dict[str, str]:
        home = root / "home"
        data = root / "data"
        cfg = root / "config"
        state = root / "state"
        for p in (
            home / ".local" / "bin",
            data / "subvoz" / "venv" / "bin",
            data / "subvoz" / "models" / "en",
            data / "applications",
            data / "icons" / "hicolor" / "scalable" / "apps",
            cfg / "subvoz",
            state / "subvoz",
        ):
            p.mkdir(parents=True, exist_ok=True)
        (home / ".local" / "bin" / "subvoz").write_text("#!/bin/sh\n", encoding="utf-8")
        (data / "subvoz" / "venv" / "bin" / "subvoz").write_text("", encoding="utf-8")
        (data / "subvoz" / "models" / "en" / "tokens.txt").write_text("a\n", encoding="utf-8")
        (data / "applications" / "subvoz.desktop").write_text("", encoding="utf-8")
        (data / "icons" / "hicolor" / "scalable" / "apps" / "subvoz.svg").write_text("", encoding="utf-8")
        (cfg / "subvoz" / "config.json").write_text("{}", encoding="utf-8")
        (state / "subvoz" / "crash.log").write_text("log\n", encoding="utf-8")
        return {
            "PATH": "/usr/bin:/bin",
            "HOME": str(home),
            "XDG_DATA_HOME": str(data),
            "XDG_CONFIG_HOME": str(cfg),
            "XDG_STATE_HOME": str(state),
        }

    # 1. Por defecto borra venv y accesos, pero conserva modelos, config y state.
    r1 = tmp_path / "default"
    env1 = setup_tree(r1)
    subprocess.run([bash, str(script)], env=env1, check=True, capture_output=True, text=True)
    assert not (r1 / "data" / "subvoz" / "venv").exists()
    assert not (r1 / "home" / ".local" / "bin" / "subvoz").exists()
    assert (r1 / "data" / "subvoz" / "models" / "en" / "tokens.txt").is_file()
    assert (r1 / "config" / "subvoz" / "config.json").is_file()
    assert (r1 / "state" / "subvoz" / "crash.log").is_file()

    # 2. Sin modelos, rmdir limpia $DATA/subvoz vacío por defecto.
    r2 = tmp_path / "no_models"
    env2 = setup_tree(r2)
    shutil.rmtree(r2 / "data" / "subvoz" / "models")
    subprocess.run([bash, str(script)], env=env2, check=True, capture_output=True, text=True)
    assert not (r2 / "data" / "subvoz").exists()

    # 3. Con --purge borra también models/, config/subvoz y state/subvoz.
    r3 = tmp_path / "purge"
    env3 = setup_tree(r3)
    subprocess.run([bash, str(script), "--purge"], env=env3, check=True, capture_output=True, text=True)
    assert not (r3 / "data" / "subvoz").exists()
    assert not (r3 / "config" / "subvoz").exists()
    assert not (r3 / "state" / "subvoz").exists()
