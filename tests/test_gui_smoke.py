"""Arranca la interfaz sin pantalla (QT_QPA_PLATFORM=offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

QtWidgets = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_main_window_and_prompter(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from subvoz.app import MainWindow
    from subvoz.settings import SettingsDialog

    w = MainWindow()
    w.conf["voice"] = False
    w.start_prompter()
    p = w.prompter
    assert p is not None and len(p.section_y) == 3
    p.jump_section(2)
    assert p.current_section() == 2
    p.toggle_mode()
    assert w.conf["mode"] == "floating"
    p.grab()                                   # ejecuta paintEvent
    SettingsDialog(w.conf, w).apply()
    w.stop_prompter()
    w.close()
    assert (tmp_path / "subvoz" / "config.json").exists()


def test_camera_keys_and_battery_timer(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QGuiApplication, QKeyEvent

    from subvoz.app import MainWindow
    from subvoz.prompter import FPS_IDLE, FPS_MOVING

    w = MainWindow()
    w.conf.update(voice=False, mode="notch", camera_x_pct=50, countdown=0)
    w.start_prompter()
    p = w.prompter
    scr = QGuiApplication.primaryScreen().geometry()
    center = p.geometry().center().x()
    assert abs(center - scr.center().x()) <= 2

    def key(k, mod=Qt.KeyboardModifier.NoModifier):
        p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mod))

    key(Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert w.conf["camera_x_pct"] == 55
    assert p.geometry().center().x() > center
    key(Qt.Key.Key_Left)
    assert w.conf["camera_x_pct"] == 54

    # en pausa y sin voz, el temporizador baja de frecuencia
    p.paused = True
    p.countdown_end = 0
    p.tick()
    assert p.timer.interval() == FPS_IDLE
    key(Qt.Key.Key_Space)            # reanudar
    p.tick()
    assert p.timer.interval() == FPS_MOVING

    # el ajuste muestra la pantalla y no rompe al aplicar
    from subvoz.settings import SettingsDialog
    d = SettingsDialog(w.conf, w)
    assert d.screen_box.count() >= 2
    d.cam_preset.setCurrentIndex(d.cam_preset.findData("right"))
    d._preset_chosen(0)
    d.apply()
    assert w.conf["camera_x_pct"] == 85
    w.stop_prompter()
    w.close()


def test_calibration_flow(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from subvoz import settings as st
    from subvoz.config import load_conf

    def fake_start(self, device=""):
        self.stream = object()
        return True

    def tick_with_audio(ms, fn):
        # cada segundo simulado llegan bloques de audio con ruido de ventilador
        if d._calib_meter is not None:
            for _ in range(20):
                d._calib_meter.feed(0.36, now=0.0)
        fn()

    monkeypatch.setattr(st, "AUDIO_OK", True)
    monkeypatch.setattr(st.VoiceMeter, "start", fake_start)
    monkeypatch.setattr(st.VoiceMeter, "stop", lambda self: None)
    monkeypatch.setattr(st.QTimer, "singleShot", staticmethod(tick_with_audio))
    d = st.SettingsDialog(load_conf())
    d.sens.setValue(100)
    d.start_calibration()
    assert d.calib_btn.isEnabled()
    assert d.sens.value() < 60
    assert "Listo" in d.calib_msg.text()

    # cerrar el diálogo a mitad de la medición no debe fallar
    monkeypatch.setattr(st.QTimer, "singleShot", staticmethod(lambda ms, fn: None))
    d.start_calibration()
    d.reject()
    d._calib_tick()


def test_switch_language_to_english(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from subvoz.app import MainWindow
    from subvoz.settings import SettingsDialog

    w = MainWindow()
    w.conf["voice"] = False
    assert w._actions[0][0].text() == "▶ Iniciar prompter"

    d = SettingsDialog(w.conf, w)
    d.language.setCurrentIndex(d.language.findData("en"))
    d.apply()
    w.apply_language("es")

    assert w.conf["language"] == "en"
    assert w._actions[0][0].text() == "▶ Start prompter"
    assert "words" in w.status.currentMessage()
    assert "# Opening" in w.editor.toPlainText()

    # Reopening Settings shows English UI
    d_en = SettingsDialog(w.conf, w)
    assert d_en.windowTitle() == "Subvoz Settings"
    assert d_en.mode.itemText(1) == "Floating window"

    # Switching back does not overwrite user-edited text
    w.editor.setPlainText("# My custom script\nHello")
    w.conf["language"] = "es"
    w.apply_language("en")
    assert w.editor.toPlainText() == "# My custom script\nHello"

    w.close()


def test_prompter_disconnects_screen_signals_on_close(qapp, tmp_path, monkeypatch):
    import gc
    import warnings
    import weakref

    from PySide6.QtCore import QRect
    from PySide6.QtGui import QGuiApplication

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf["voice"] = False
    p = Prompter(conf, "# Uno\nTexto", VoiceMeter())
    ref = weakref.ref(p)
    p.show()
    assert len(p._watched_screens) >= 1
    p._schedule_apply()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        p.close()
        del p
        qapp.processEvents()
        gc.collect()
        scr = QGuiApplication.primaryScreen()
        assert scr is not None
        scr.geometryChanged.emit(QRect(0, 0, 800, 600))
        scr.availableGeometryChanged.emit(QRect(0, 0, 800, 560))
        qapp.primaryScreenChanged.emit(scr)
        qapp.processEvents()

    assert ref() is None
    assert not [w for w in caught if issubclass(w.category, RuntimeWarning)]


def test_prompter_build_doc_rejects_and_escapes_bad_colors(qapp, tmp_path, monkeypatch):
    from subvoz.audio import VoiceMeter
    from subvoz.config import DEFAULTS, load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf["voice"] = False
    conf["accent_color"] = '#000"><b>INJECT_HEAD</b><p style="'
    conf["text_color"] = '#fff"><b>INJECT_BODY</b><p style="'
    p = Prompter(conf, "# Title\nBody", VoiceMeter())
    plain = p.doc.toPlainText()
    assert "INJECT_HEAD" not in plain
    assert "INJECT_BODY" not in plain
    assert "Title" in plain and "Body" in plain
    html_out = p.doc.toHtml().lower()
    assert DEFAULTS["accent_color"] in html_out
    assert DEFAULTS["text_color"] in html_out
    p.close()
    qapp.processEvents()


def test_no_screen_guards_and_notch_height_range(qapp, tmp_path, monkeypatch):
    from subvoz import prompter as pr
    from subvoz import settings as st
    from subvoz.audio import VoiceMeter
    from subvoz.config import RANGES, load_conf

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf["voice"] = False
    conf["notch_height"] = 1200

    d = st.SettingsDialog(conf)
    assert d.nh.maximum() == RANGES["notch_height"][1] == 1200
    assert d.nh.value() == 1200
    d.apply()
    assert conf["notch_height"] == 1200

    monkeypatch.setattr(st, "target_screen", lambda _c: None)
    d.update_panel_hint()
    assert d.panel_hint.text() == ""
    d.close()

    p = pr.Prompter(conf, "# Uno\nHola", VoiceMeter())
    geom_before = p.geometry()
    monkeypatch.setattr(pr, "target_screen", lambda _c: None)
    p.apply_mode()
    assert p.geometry() == geom_before
    p.close()
    qapp.processEvents()


def test_atomic_dirty_autosave(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    from subvoz.app import MainWindow
    from subvoz.config import script_file

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    replaces: list[tuple[Path, Path]] = []
    real_replace = Path.replace

    def spy_replace(self, target):
        replaces.append((self, Path(target)))
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", spy_replace)
    w = MainWindow()
    assert not w._dirty
    w.save_internal()
    assert not script_file().exists()
    assert replaces == []

    w.editor.setPlainText("# Nuevo\nHola")
    assert w._dirty
    w.save_internal()
    assert not w._dirty
    assert script_file().read_text(encoding="utf-8") == "# Nuevo\nHola"
    assert not script_file().with_suffix(".md.tmp").exists()
    assert len(replaces) == 1
    assert replaces[0][0].name == "guion.md.tmp" and replaces[0][1] == script_file()

    # Sin cambios adicionales no vuelve a escribir en disco.
    w.save_internal()
    assert len(replaces) == 1

    # Si falla replace(), conserva _dirty y el guion anterior intacto.
    def fail_replace(self, target):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail_replace)
    w.editor.setPlainText("# Fallo\nTexto")
    w.save_internal()
    assert w._dirty
    assert script_file().read_text(encoding="utf-8") == "# Nuevo\nHola"

    monkeypatch.setattr(Path, "replace", real_replace)
    w.close()


def test_file_io_errors_show_localized_warning(qapp, tmp_path, monkeypatch):
    from subvoz import app as app_mod

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings_shown: list[tuple[str, str]] = []
    monkeypatch.setattr(app_mod.QMessageBox, "warning",
                        staticmethod(lambda _p, title, msg: warnings_shown.append((title, msg))))

    w = app_mod.MainWindow()
    orig_text = w.editor.toPlainText()
    orig_title = w.windowTitle()

    missing = tmp_path / "no-existe.md"
    monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a: (str(missing), "")))
    w.open_file()
    assert w.path is None
    assert w.editor.toPlainText() == orig_text
    assert len(warnings_shown) == 1 and "No se pudo abrir" in warnings_shown[0][1]
    assert "No se pudo abrir" in w.status.currentMessage()

    # Guardar en un directorio dispara OSError y no pisa self.path ni el título.
    monkeypatch.setattr(app_mod.QFileDialog, "getSaveFileName", staticmethod(lambda *a: (str(tmp_path), "")))
    assert w.save_as() is False
    assert w.path is None
    assert w.windowTitle() == orig_title
    assert len(warnings_shown) == 2 and "No se pudo guardar" in warnings_shown[1][1]

    w.conf["language"] = "en"
    w.path = tmp_path
    assert w.save_file() is False
    assert "Could not save" in warnings_shown[2][1]
    w.close()


def test_open_settings_updates_live_voice(qapp, tmp_path, monkeypatch):
    from subvoz import app as app_mod

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = app_mod.MainWindow()
    w.conf.update(voice=False, input_device="")
    w.start_prompter()

    events: list[tuple[str, str]] = []
    fail_next = False

    def fake_start(device=""):
        events.append(("start", device))
        if fail_next:
            w.voice.stream = None
            w.voice.error = "mic busy"
            return False
        w.voice.stream = object()
        w.voice.error = ""
        return True

    def fake_stop():
        events.append(("stop", ""))
        w.voice.stream = None

    monkeypatch.setattr(w.voice, "start", fake_start)
    monkeypatch.setattr(w.voice, "stop", fake_stop)
    monkeypatch.setattr(app_mod.SettingsDialog, "exec", lambda self: 1)

    def run_settings(**changes):
        monkeypatch.setattr(app_mod.SettingsDialog, "apply", lambda self: self.conf.update(changes))
        w.open_settings()

    run_settings(voice=True, input_device="")
    assert events == [("start", "")]

    # Mismo dispositivo y stream activo: no reinicia el micrófono.
    run_settings(font_size=28)
    assert events == [("start", "")]

    # Cambio de micrófono: reinicia con el nuevo dispositivo.
    run_settings(input_device="2")
    assert events == [("start", ""), ("start", "2")]

    # Desactivar voz: detiene el micrófono.
    run_settings(voice=False)
    assert events == [("start", ""), ("start", "2"), ("stop", "")]

    # Reactivar con fallo de micrófono: muestra aviso en la barra de estado.
    fail_next = True
    run_settings(voice=True, input_device="3")
    assert events[-1] == ("start", "3")
    assert "mic busy" in w.status.currentMessage()

    w.stop_prompter()
    w.close()


def test_prompter_scroll_clamped_to_max_offset(qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(voice=False, countdown=0)
    p = Prompter(conf, "# Uno\n" + ("Linea de prueba.\n" * 6), VoiceMeter())
    hi = p.max_offset()
    assert hi > 0.0

    for _ in range(int(hi / max(1.0, p.text_rect().height() * 0.5)) + 5):
        p.handle_remote("fwd", -1)
    assert p.offset == hi

    p.offset = hi - 1.0
    p._last -= 1.0
    p.tick()
    assert p.offset == hi

    for _ in range(int(hi / max(1.0, p.text_rect().height() * 0.5)) + 5):
        p.handle_remote("back", -1)
    assert p.offset == 0.0

    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -100000)))
    assert p.offset == hi
    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, 100000)))
    assert p.offset == 0.0

    p.close()
    qapp.processEvents()


def test_state_timer_gated_by_remote(qapp, tmp_path, monkeypatch):
    from subvoz.app import MainWindow

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = MainWindow()
    assert not w.state_timer.isActive()

    w.conf["remote"] = True
    w.conf["remote_port"] = 0
    w.apply_remote()
    assert w.remote.server is not None
    assert w.state_timer.isActive()
    assert len(w.remote.state["sections"]) == 3

    w.conf["remote"] = False
    w.apply_remote()
    assert w.remote.server is None
    assert not w.state_timer.isActive()

    # Si el servidor no pudo abrir el puerto, state_timer no se activa.
    w.conf["remote"] = True

    def fail_start(*a, **kw):
        w.remote.error = "port error"
        return ""

    monkeypatch.setattr(w.remote, "start", fail_start)
    w.apply_remote()
    assert w.remote.server is None
    assert w.remote_url == ""
    assert not w.state_timer.isActive()
    w.conf["remote"] = False
    w.close()


def test_remote_port_error_shown_as_error_not_url(qapp, tmp_path, monkeypatch):
    import socket

    from subvoz import app as app_mod

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    infos: list[tuple[str, str]] = []
    monkeypatch.setattr(app_mod.QMessageBox, "information",
                        staticmethod(lambda _p, title, txt: infos.append((title, txt))))

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("0.0.0.0", 0))
        busy.listen(1)
        busy_port = busy.getsockname()[1]

        w = app_mod.MainWindow()
        w.conf["remote"] = True
        w.conf["remote_port"] = busy_port
        w.apply_remote()

        assert w.remote.server is None
        assert w.remote_url == ""
        assert str(busy_port) in w.remote.error
        assert f"Error remoto: {w.remote.error}" in w.status.currentMessage()
        assert "Remoto: " not in w.status.currentMessage()

        w.show_help()
        assert "Control remoto no disponible:" in infos[-1][1]
        assert str(busy_port) in infos[-1][1]
        assert "abre en tu teléfono" not in infos[-1][1]

        w.conf["language"] = "en"
        w.apply_remote()
        assert f"Remote error: {w.remote.error}" in w.status.currentMessage()
        w.show_help()
        assert "Remote control unavailable:" in infos[-1][1]
        assert "open on your phone" not in infos[-1][1]

        w.conf["remote"] = False
        w.apply_remote()
        assert w.remote.error == ""
        assert "Remote error:" not in w.status.currentMessage()
        w.close()


def test_prompter_fade_clipped_to_rounded_corners(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for mode, height in (("notch", 60), ("notch", 150), ("floating", 200)):
        conf = load_conf()
        conf.update(voice=False, countdown=0, mode=mode, notch_height=height, float_geometry=[20, 20, 400, height])
        p = Prompter(conf, "# Uno\n" + ("Texto largo de prueba.\n" * 6), VoiceMeter())
        w, h = p.width(), p.height()
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p.render(img)

        assert img.pixelColor(0, h - 1).alpha() == 0
        assert img.pixelColor(w - 1, h - 1).alpha() == 0
        assert img.pixelColor(w // 2, h // 2).alpha() > 0
        if mode == "floating":
            assert img.pixelColor(0, 0).alpha() == 0
            assert img.pixelColor(w - 1, 0).alpha() == 0
        p.close()
    qapp.processEvents()


class _FakeWordTracker:
    def __init__(self, active: bool = True, word_index: int = -1) -> None:
        self.active = active
        self.word_index = word_index
        self.seeks: list[int] = []
        self.paused_calls: list[bool] = []

    def seek(self, word_index: int) -> None:
        self.seeks.append(word_index)
        self.word_index = word_index

    def set_paused(self, paused: bool) -> None:
        self.paused_calls.append(paused)


def test_prompter_word_tracking_eases_to_word_and_syncs_manual_seek(qapp, tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace

    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QEnterEvent, QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import FPS_MOVING, FPS_VOICE, Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(voice=True, voice_mode="words", countdown=0, hover_pause=True, notch_height=150)
    voice = VoiceMeter()
    voice.stream = object()
    tracker = _FakeWordTracker(active=True, word_index=-1)
    script = (
        "# Inicio\n"
        "Primera   linea   con   espacios multiples para probar el mapeo.\n"
        + ("Oracion de relleno para generar desplazamiento vertical suficiente.\n" * 6)
        + "# Final\n"
        + "Ultima palabra del guion completo.\n"
    )
    p = Prompter(conf, script, voice, tracker=tracker)
    assert p.using_word_tracking() is True
    assert len(p.words) > 10
    assert len(p.word_y) == len(p.words)
    assert p.word_y == sorted(p.word_y)
    assert tracker.seeks == [-1]

    # 1. Sin coincidencia (-1): no avanza y baja a FPS_VOICE
    p._last = time.monotonic() - 0.05
    p.tick()
    assert p.offset == 0.0
    assert p.timer.interval() == FPS_VOICE
    assert tracker.paused_calls[-1] is False

    # 2. Al avanzar word_index cerca del final, suaviza a FPS_MOVING y luego vuelve a FPS_VOICE
    target_idx = len(p.words) - 3
    expected_target = p.target_offset_for_word(target_idx)
    assert expected_target > 20.0
    tracker.word_index = target_idx
    p._last = time.monotonic() - 0.05
    p.tick()
    assert 0.0 < p.offset < expected_target
    assert p.timer.interval() == FPS_MOVING

    for _ in range(40):
        p._last = time.monotonic() - 0.1
        p.tick()
    assert p.offset == expected_target
    assert p.timer.interval() == FPS_VOICE

    # 3. Saltos manuales sincronizan _target_offset y tracker.seek(...)
    p.jump_section(1)
    expected_sec1 = next(i for i, w in enumerate(p.words) if w.block_index >= p.sections[1][1]) - 1
    assert tracker.seeks[-1] == expected_sec1
    assert p._target_offset == p.offset

    p.jump_section(0)
    assert tracker.seeks[-1] == -1
    assert p._target_offset == p.offset

    p.handle_remote("fwd", -1)
    assert p.offset > 0.0
    assert p._target_offset == p.offset
    assert tracker.seeks[-1] == p.word_index_for_offset(p.offset)

    p.handle_remote("back", -1)
    assert p.offset == 0.0
    assert p._target_offset == 0.0
    assert tracker.seeks[-1] == -1

    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -240)))
    assert p.offset > 0.0
    assert p._target_offset == p.offset
    assert tracker.seeks[-1] == p.word_index_for_offset(p.offset)

    # Desplazamiento horizontal (dy == 0) no debe reiniciar el tracker ni alterar offset/_target_offset
    offset_before = p.offset
    target_before = p._target_offset
    seeks_before = len(tracker.seeks)
    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(120, 0)))
    assert p.offset == offset_before
    assert p._target_offset == target_before
    assert len(tracker.seeks) == seeks_before

    p.restart()
    assert p.offset == 0.0
    assert p._target_offset == 0.0
    assert tracker.seeks[-1] == -1

    # 4. Pausa con Espacio o hover llama a set_paused(True) y detiene el suavizado
    tracker.word_index = target_idx
    p._last = time.monotonic() - 0.05
    p.tick()
    paused_offset = p.offset
    assert 0.0 < paused_offset < expected_target

    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    p._last = time.monotonic() - 0.05
    p.tick()
    assert p.paused is True
    assert tracker.paused_calls[-1] is True
    assert p.offset == paused_offset
    assert p.timer.interval() == FPS_VOICE

    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    p.enterEvent(QEnterEvent(QPointF(10, 10), QPointF(10, 10), QPointF(10, 10)))
    p._last = time.monotonic() - 0.05
    p.tick()
    assert tracker.paused_calls[-1] is True
    assert p.offset == paused_offset
    assert p.timer.interval() == FPS_VOICE

    p.leaveEvent(QEvent(QEvent.Type.Leave))
    p._last = time.monotonic() - 0.05
    p.tick()
    assert tracker.paused_calls[-1] is False
    assert p.offset > paused_offset

    # 5. Tecla V emite voice_toggled y delega cuando hay tracker; en modo autónomo arranca VoiceMeter
    toggled: list[bool] = []
    p.voice_toggled.connect(lambda: toggled.append(bool(p.conf["voice"])))
    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert toggled == [False]
    assert p.using_word_tracking() is False
    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert toggled == [False, True]
    assert p.using_word_tracking() is True

    # 6. Pintado limpio sin errores con etiqueta de palabras (+ hover si aplica)
    keys_drawn: list[str] = []
    orig_t = p._t

    def spy_t(key: str, **kw: object) -> str:
        keys_drawn.append(key)
        return orig_t(key, **kw)

    monkeypatch.setattr(p, "_t", spy_t)
    assert not p.grab().isNull()
    assert "prompter.status_words" in keys_drawn
    assert "prompter.status_voice" not in keys_drawn
    keys_drawn.clear()
    p.conf["language"] = "en"
    p.hovering = True
    assert not p.grab().isNull()
    assert "prompter.status_words" in keys_drawn
    assert "prompter.status_hover" in keys_drawn
    p.hovering = False

    # 7. Cambio de fuente (relayout) actualiza _target_offset cuando hay palabra activa
    tracker.word_index = target_idx
    p._last = time.monotonic() - 0.05
    p.tick()
    old_target = p._target_offset
    p.change_font(6)
    assert p._target_offset == p.target_offset_for_word(target_idx)
    assert p._target_offset != old_target
    p.close()

    # 8. Sección final sin palabras posteriores busca el último índice hablado
    trailing_conf = load_conf()
    trailing_conf.update(voice=True, voice_mode="words", countdown=0)
    trailing_voice = VoiceMeter()
    trailing_voice.stream = object()
    trailing_tracker = _FakeWordTracker(active=True, word_index=-1)
    p_trailing = Prompter(trailing_conf, "Uno dos tres\n# Cierre sin texto", trailing_voice, tracker=trailing_tracker)
    p_trailing.jump_section(0)
    assert trailing_tracker.seeks[-1] == len(p_trailing.words) - 1 == 2
    p_trailing.close()

    standalone_conf = load_conf()
    standalone_conf.update(voice=False, countdown=0)
    standalone_voice = VoiceMeter()
    started: list[str] = []
    monkeypatch.setattr(standalone_voice, "start", lambda dev="": started.append(dev) or True)
    p_standalone = Prompter(standalone_conf, "Hola mundo", standalone_voice)
    standalone_toggled: list[bool] = []
    p_standalone.voice_toggled.connect(lambda: standalone_toggled.append(bool(p_standalone.conf["voice"])))
    p_standalone.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert standalone_toggled == [True]
    assert started == [""]
    p_standalone.close()
    qapp.processEvents()


def test_prompter_word_tracking_handles_empty_and_heading_only_scripts(qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for script in ("", "# Only heading\n\n# Two"):
        conf = load_conf()
        conf.update(voice=True, voice_mode="words", countdown=0)
        voice = VoiceMeter()
        voice.stream = object()
        tracker = _FakeWordTracker(active=True, word_index=-1)
        p = Prompter(conf, script, voice, tracker=tracker)
        assert p.words == []
        assert p.word_y == []
        assert p.target_offset_for_word(0) == 0.0
        assert p.target_offset_for_word(-1) == 0.0
        assert p.word_index_for_offset(0.0) == -1
        assert p.word_index_for_offset(100.0) == -1
        p.tick()
        p.restart()
        p.jump_section(0)
        p.handle_remote("fwd", -1)
        p.handle_remote("back", -1)
        p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -120)))
        assert not p.grab().isNull()
        p.close()
    qapp.processEvents()


def test_prompter_word_tracking_key_v_resyncs_after_fixed_scroll(qapp, tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(voice=True, voice_mode="words", countdown=0, speed=200, notch_height=120)
    voice = VoiceMeter()
    voice.stream = object()
    tracker = _FakeWordTracker(active=True, word_index=-1)
    script = "# Inicio\n" + ("Linea de texto con varias palabras para avanzar.\n" * 12)
    p = Prompter(conf, script, voice, tracker=tracker)

    def on_voice_toggled():
        tracker.active = bool(p.conf["voice"])
        if tracker.active:
            tracker.word_index = -1

    p.voice_toggled.connect(on_voice_toggled)

    # Avanza primero por palabras a una posición intermedia
    start_word = 15
    tracker.word_index = start_word
    for _ in range(40):
        p._last = time.monotonic() - 0.1
        p.tick()
    settled_offset = p.offset
    assert settled_offset > 0.0

    # Desactiva voz con V y deja avanzar a velocidad fija
    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert p.conf["voice"] is False
    for _ in range(10):
        p._last = time.monotonic() - 0.1
        p.tick()
    scrolled_offset = p.offset
    assert scrolled_offset > settled_offset + 20.0
    expected_seek = p.word_index_for_offset(scrolled_offset)
    assert expected_seek > start_word

    # Reactiva voz con V: debe sincronizar _target_offset y llamar tracker.seek para el viewport actual
    seeks_before = len(tracker.seeks)
    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert p.conf["voice"] is True
    assert p.using_word_tracking() is True
    assert len(tracker.seeks) == seeks_before + 1
    assert tracker.seeks[-1] == expected_seek
    assert p._target_offset == scrolled_offset

    # Los ticks siguientes no deben retroceder el offset
    for _ in range(5):
        p._last = time.monotonic() - 0.1
        p.tick()
        assert p.offset == scrolled_offset

    p.close()
    qapp.processEvents()


def test_words_mode_missing_model_falls_back_honestly_and_live_switches(qapp, tmp_path, monkeypatch):
    import time

    from subvoz import app as app_mod

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = app_mod.MainWindow()
    w.conf.update(voice=True, voice_mode="words", speech_lang="en", language="en", countdown=0)
    w.editor.setPlainText("# Intro\n" + ("Palabra uno dos tres cuatro cinco.\n" * 8))

    voice_events: list[tuple[str, str]] = []

    def fake_voice_start(device=""):
        voice_events.append(("start", device))
        w.voice.stream = object()
        w.voice.error = ""
        return True

    def fake_voice_stop():
        voice_events.append(("stop", ""))
        w.voice.stream = None

    monkeypatch.setattr(w.voice, "start", fake_voice_start)
    monkeypatch.setattr(w.voice, "stop", fake_voice_stop)

    tracker_calls: list[tuple[str, object]] = []
    tracker_succeeds = False
    tracker_fail_code = "no_model"

    def fake_tracker_start(script_text: str, lang: str) -> bool:
        tracker_calls.append(("start", (script_text, lang)))
        if not tracker_succeeds:
            w.word_tracker.active = False
            w.word_tracker.lang = ""
            w.word_tracker.error_code = tracker_fail_code
            w.word_tracker.error = f"missing {lang}"
            return False
        w.word_tracker.active = True
        w.word_tracker.lang = lang
        w.word_tracker.error_code = ""
        w.word_tracker.error = ""
        return True

    def fake_tracker_stop():
        tracker_calls.append(("stop", None))
        w.word_tracker.active = False
        w.word_tracker.lang = ""

    def fake_tracker_seek(idx: int):
        tracker_calls.append(("seek", idx))
        w.word_tracker.word_index = idx

    def fake_tracker_shutdown():
        tracker_calls.append(("shutdown", None))
        w.word_tracker.active = False

    monkeypatch.setattr(w.word_tracker, "start", fake_tracker_start)
    monkeypatch.setattr(w.word_tracker, "stop", fake_tracker_stop)
    monkeypatch.setattr(w.word_tracker, "seek", fake_tracker_seek)
    monkeypatch.setattr(w.word_tracker, "shutdown", fake_tracker_shutdown)

    # 1. Con modelo ausente, inicia el micrófono pero cae limpiamente a volumen con mensaje honesto.
    w.start_prompter()
    assert voice_events == [("start", "")]
    assert w.voice._audio_sink is None
    assert w.prompter is not None
    assert w.prompter.using_word_tracking() is False
    assert "Word tracking unavailable" in w.status.currentMessage()
    w.stop_prompter()
    qapp.processEvents()

    # 2. Cuando word_tracker.start() tiene éxito, conecta el sumidero de audio y activa seguimiento.
    tracker_succeeds = True
    w.start_prompter()
    assert w.voice._audio_sink == w.word_tracker.push_audio
    assert w.prompter is not None
    assert w.prompter.using_word_tracking() is True

    # 3. Ajustes en vivo: words -> volume detiene el tracker y limpia el sumidero.
    monkeypatch.setattr(app_mod.SettingsDialog, "exec", lambda self: 1)

    def apply_changes(**changes):
        monkeypatch.setattr(app_mod.SettingsDialog, "apply", lambda self: self.conf.update(changes))
        w.open_settings()

    apply_changes(voice_mode="volume")
    assert w.word_tracker.active is False
    assert w.voice._audio_sink is None
    assert w.prompter.using_word_tracking() is False

    # Desplazar manualmente y volver a words -> debe arrancar tracker, conectar sumidero y hacer seek.
    w.prompter.offset = 120.0
    expected_seek = w.prompter.word_index_for_offset(w.prompter.offset)
    tracker_calls.clear()
    apply_changes(voice_mode="words")
    assert w.word_tracker.active is True
    assert w.voice._audio_sink == w.word_tracker.push_audio
    assert w.prompter.using_word_tracking() is True
    assert ("seek", expected_seek) in tracker_calls
    assert w.prompter._target_offset == w.prompter.offset
    assert w.prompter._last_word_idx == expected_seek

    # Editar ajustes no relacionados (p. ej. bg_opacity / font_size) NO debe hacer seek ni borrar _last_word_idx.
    advanced_idx = len(w.prompter.words) - 3
    assert advanced_idx > expected_seek
    w.word_tracker.word_index = advanced_idx
    w.prompter._last = time.monotonic() - 0.02
    w.prompter.tick()
    assert w.prompter._last_word_idx == advanced_idx
    tracker_calls.clear()
    apply_changes(bg_opacity=180, font_size=34)
    assert [c[0] for c in tracker_calls] == []
    assert w.prompter._last_word_idx == advanced_idx
    assert w.prompter._target_offset == w.prompter.target_offset_for_word(advanced_idx)

    # Cambio en vivo de idioma de voz (en -> es) reinicia word_tracker con el nuevo idioma.
    tracker_calls.clear()
    apply_changes(speech_lang="es")
    assert w.word_tracker.lang == "es"
    assert tracker_calls[0][0] == "start" and tracker_calls[0][1][1] == "es"

    # Tecla V en prompter delega a MainWindow._on_prompter_voice_toggled.
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    w.prompter.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert w.conf["voice"] is False
    assert w.word_tracker.active is False
    assert w.voice._audio_sink is None

    tracker_calls.clear()
    w.prompter.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert w.conf["voice"] is True
    assert w.word_tracker.active is True
    assert w.voice._audio_sink == w.word_tracker.push_audio
    assert [c[0] for c in tracker_calls].count("seek") == 1

    # Fallo de motor (no_engine) muestra el error localizado en status.words_fallback.
    tracker_succeeds = False
    tracker_fail_code = "no_engine"
    apply_changes(speech_lang="en")
    assert w.voice._audio_sink is None
    assert "sherpa-onnx" in w.status.currentMessage()

    # Fallo de micrófono en modo words limpia el sumidero, detiene el tracker y muestra status.no_mic.
    def fail_voice_start(device=""):
        w.voice.stream = None
        w.voice.error = "mic unplugged"
        return False

    monkeypatch.setattr(w.voice, "start", fail_voice_start)
    w.stop_prompter()
    qapp.processEvents()
    w.start_prompter()
    assert w.voice._audio_sink is None
    assert w.word_tracker.active is False
    assert "mic unplugged" in w.status.currentMessage()

    # Al cerrar prompter se detiene el tracker y se limpia el sumidero; al cerrar MainWindow llama shutdown().
    w.stop_prompter()
    qapp.processEvents()
    assert w.word_tracker.active is False
    assert w.voice._audio_sink is None

    w.close()
    assert ("shutdown", None) in tracker_calls


def test_settings_dialog_voice_mode_and_cancels_download_on_close(qapp, tmp_path, monkeypatch):
    import threading
    import time

    from subvoz import settings as st
    from subvoz.config import load_conf
    from subvoz.speech_models import DownloadCancelled

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(st, "AUDIO_OK", True)
    monkeypatch.setattr(st, "SPEECH_OK", True)

    installed: set[str] = set()
    monkeypatch.setattr(st, "is_model_installed", lambda lang: lang in installed)
    monkeypatch.setattr(st, "delete_model", lambda lang: installed.discard(lang))

    entered = threading.Event()
    finished = threading.Event()
    allow_finish = threading.Event()

    def fake_download(lang, on_progress=None, cancel=None):
        entered.set()
        if on_progress is not None:
            on_progress(50, 100)
        if allow_finish.is_set():
            installed.add(lang)
            finished.set()
            return tmp_path / lang
        cancel.wait(timeout=2.0)
        finished.set()
        if cancel.is_set():
            raise DownloadCancelled()
        installed.add(lang)
        return tmp_path / lang

    monkeypatch.setattr(st, "download_model", fake_download)

    conf = load_conf()
    conf.update(language="en", voice=True, voice_mode="volume", speech_lang="auto", sensitivity=64)
    d = st.SettingsDialog(conf)

    # 1. Cambiar a words deshabilita sensibilidad y calibración preservando el valor; volver a volume rehabilita.
    assert d.sens.isEnabled() is True
    assert d.calib_btn.isEnabled() is True
    d.voice_mode.setCurrentIndex(d.voice_mode.findData("words"))
    assert d.sens.isEnabled() is False
    assert d.calib_btn.isEnabled() is False
    assert d.sens.value() == 64

    d.voice_mode.setCurrentIndex(d.voice_mode.findData("volume"))
    assert d.sens.isEnabled() is True
    assert d.calib_btn.isEnabled() is True

    # Si había calibración activa al cambiar a words, se detiene limpiamente y no rehabilita calib_btn.
    monkeypatch.setattr(st.VoiceMeter, "start", lambda self, dev="": True)
    monkeypatch.setattr(st.VoiceMeter, "stop", lambda self: None)
    monkeypatch.setattr(st.QTimer, "singleShot", staticmethod(lambda ms, fn: None))
    d.start_calibration()
    assert d._calib_meter is not None
    d.voice_mode.setCurrentIndex(d.voice_mode.findData("words"))
    assert d._calib_meter is None
    d._calib_tick()
    assert d.calib_btn.isEnabled() is False

    # Con speech_lang="auto", cambiar language actualiza el modelo objetivo manteniendo _lang fijo.
    d.speech_lang.setCurrentIndex(d.speech_lang.findData("auto"))
    d.language.setCurrentIndex(d.language.findData("es"))
    assert "119 MB" in d.model_btn.text()
    assert d._lang == "en"
    d.language.setCurrentIndex(d.language.findData("en"))

    # 2. Aplicar voice_mode="words" y speech_lang="en" guarda ambas claves.
    d.voice_mode.setCurrentIndex(d.voice_mode.findData("words"))
    d.speech_lang.setCurrentIndex(d.speech_lang.findData("en"))
    d.apply()
    assert conf["voice_mode"] == "words"
    assert conf["speech_lang"] == "en"

    # 3. Clic en model_btn inicia descarga, emite progreso, deshabilita selectores de idioma y cancela al cerrar.
    d.model_btn.click()
    assert entered.wait(timeout=2.0)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        qapp.processEvents()
        if "50 %" in d.model_status.text():
            break
        time.sleep(0.005)
    assert "50 %" in d.model_status.text()
    assert d.speech_lang.isEnabled() is False
    assert d.language.isEnabled() is False

    d.reject()
    assert d._dl_cancel.is_set()
    d.deleteLater()
    qapp.processEvents()
    assert finished.wait(timeout=2.0)
    qapp.processEvents()

    # 4. Cuando la descarga termina con éxito, model_btn permite eliminar el modelo instalado.
    entered.clear()
    finished.clear()
    allow_finish.set()
    d2 = st.SettingsDialog(conf)
    d2.model_btn.click()
    assert entered.wait(timeout=2.0)
    assert finished.wait(timeout=2.0)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        qapp.processEvents()
        if "en" in installed and "Delete" in d2.model_btn.text():
            break
        time.sleep(0.005)
    assert "Installed" in d2.model_status.text()
    assert d2.model_btn.text() == "Delete"

    d2.model_btn.click()
    assert "en" not in installed
    assert "Not downloaded" in d2.model_status.text()
    assert "Download" in d2.model_btn.text()
    d2.close()

    # 5. Sin sherpa-onnx (SPEECH_OK=False), model_btn queda deshabilitado con estado honesto.
    monkeypatch.setattr(st, "SPEECH_OK", False)
    d3 = st.SettingsDialog(conf)
    assert d3.model_btn.isEnabled() is False
    assert "sherpa-onnx" in d3.model_status.text()
    d3.close()
    qapp.processEvents()


def test_calibration_cancel_and_restart_ignores_stale_singleshot(qapp, tmp_path, monkeypatch):
    from subvoz import settings as st
    from subvoz.config import load_conf

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(st, "AUDIO_OK", True)
    monkeypatch.setattr(st.VoiceMeter, "start", lambda self, dev="": True)
    monkeypatch.setattr(st.VoiceMeter, "stop", lambda self: None)

    scheduled: list = []
    monkeypatch.setattr(st.QTimer, "singleShot", staticmethod(lambda ms, fn: scheduled.append(fn)))

    conf = load_conf()
    conf.update(voice=True, voice_mode="volume")
    d = st.SettingsDialog(conf)

    d.start_calibration()
    assert len(scheduled) == 1
    left_after_start = d._calib_left

    # Cambiar a words cancela la calibración pendiente; volver a volume y reiniciar crea nueva generación
    d.voice_mode.setCurrentIndex(d.voice_mode.findData("words"))
    assert d._calib_meter is None
    d.voice_mode.setCurrentIndex(d.voice_mode.findData("volume"))
    d.start_calibration()
    assert len(scheduled) == 2
    assert d._calib_left == left_after_start

    # Disparar el timer obsoleto de la primera calibración no debe descontar ni re-programar
    scheduled[0]()
    assert d._calib_left == left_after_start
    assert len(scheduled) == 2

    # El timer activo sí avanza normalmente
    scheduled[1]()
    assert d._calib_left == left_after_start - 1
    assert len(scheduled) == 3

    # Al cerrar el diálogo, el timer pendiente también queda invalidado
    d.reject()
    scheduled[2]()
    assert len(scheduled) == 3
    qapp.processEvents()


def test_prompter_manual_jump_and_scroll_survive_relayout(qapp, tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(voice=True, voice_mode="words", countdown=0, mode="notch", notch_height=140, camera_x_pct=50)
    voice = VoiceMeter()
    voice.stream = object()
    tracker = _FakeWordTracker(active=True, word_index=-1)
    script = (
        "# Uno\n"
        + ("Primera seccion con varias palabras largas para rellenar.\n" * 8)
        + "# Dos\n"
        + ("Segunda seccion donde debemos permanecer tras remaquetar.\n" * 8)
    )
    p = Prompter(conf, script, voice, tracker=tracker)
    p.jump_section(1)
    sec1_offset = p.offset
    sec1_seek = tracker.seeks[-1]
    assert sec1_offset > 100.0 and sec1_seek >= 0

    # Mover la cámara (relayout) no debe devolver el prompter hacia la sección anterior
    p.move_camera(1)
    assert p.offset == sec1_offset
    assert p._target_offset == sec1_offset
    for _ in range(5):
        p._last = time.monotonic() - 0.1
        p.tick()
    assert p.offset == sec1_offset

    # Cambiar el tamaño de fuente tras un salto manual mantiene la sección destino
    p.change_font(4)
    expected_after_font = max(0.0, p.section_y[1] - 4)
    assert p.offset == pytest.approx(expected_after_font)
    assert p._target_offset == p.offset
    p._last = time.monotonic() - 0.1
    p.tick()
    assert p.offset == pytest.approx(expected_after_font)

    # Desplazamiento manual con rueda tampoco retrocede tras relayout
    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -180)))
    scrolled_offset = p.offset
    p.move_camera(-1)
    assert p._target_offset == scrolled_offset
    p._last = time.monotonic() - 0.1
    p.tick()
    assert p.offset == scrolled_offset

    # Una vez que avanza una palabra hablada, relayout sí recalcula _target_offset para esa palabra
    spoken_idx = sec1_seek + 2
    tracker.word_index = spoken_idx
    p._last = time.monotonic() - 0.05
    p.tick()
    p.change_font(-4)
    assert p._target_offset == p.target_offset_for_word(spoken_idx)

    p.close()
    qapp.processEvents()


def test_prompter_word_y_handles_collapsed_spaces_tabs_and_emojis(qapp, tmp_path, monkeypatch):
    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(voice=False, countdown=0, mode="floating", float_geometry=[20, 20, 320, 200], font_size=24)
    spaced_para = "  \t  ".join(f"espacio{i:02d}" for i in range(28))
    emoji_para = " ".join(f"😀🚀🎉 emoji{i:02d} 🔥" for i in range(18))
    p = Prompter(conf, f"{spaced_para}\n{emoji_para}\n", VoiceMeter())

    lay = p.doc.documentLayout()
    blocks: dict[int, tuple[float, object, str]] = {}
    blk = p.doc.begin()
    idx = 0
    while blk.isValid():
        blocks[idx] = (lay.blockBoundingRect(blk).top(), blk.layout(), blk.text())
        blk = blk.next()
        idx += 1

    # Cada word_y debe coincidir con la línea visual real que renderiza w.raw
    per_block_y: dict[int, set[float]] = {0: set(), 1: set()}
    for w, wy in zip(p.words, p.word_y, strict=True):
        top, blk_layout, blk_text = blocks[w.block_index]
        raw_u16 = blk_text.encode("utf-16-le")
        matched_lines = [
            top + blk_layout.lineAt(li).y()
            for li in range(blk_layout.lineCount())
            if w.raw in raw_u16[
                2 * blk_layout.lineAt(li).textStart():
                2 * (blk_layout.lineAt(li).textStart() + blk_layout.lineAt(li).textLength())
            ].decode("utf-16-le")
        ]
        assert matched_lines == [wy], f"word {w.raw!r} mapped to {wy}, rendered on {matched_lines}"
        per_block_y[w.block_index].add(wy)

    # Confirmar que ambos párrafos efectivamente se envolvieron en múltiples líneas
    assert len(per_block_y[0]) >= 3
    assert len(per_block_y[1]) >= 3

    p.close()
    qapp.processEvents()


def test_interview_prompter_isolated_cards_hotkeys_and_stealth_blank(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QImage, QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.interview import InterviewDeck, InterviewTab
    from subvoz.prompter import FPS_IDLE, Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(language="en", app_mode="interview", voice=False, countdown=3, notch_height=160)
    deck = InterviewDeck(
        tabs=[
            InterviewTab(
                "STAR <script>x</script>",
                "# Conflict <img src=x> [conflict, <b>lead</b>]\n"
                "S: Product wanted a rush.\n"
                "R: Zero downtime.\n\n"
                "# Second Story [ownership]\n"
                "S: Outage on Friday.\n",
            ),
            InterviewTab("Questions", "# Hiring Manager [team]\n- What does 90-day success look like?\n"),
        ],
        active_tab=0,
        active_card=0,
    )
    p = Prompter(conf, "", VoiceMeter(), deck=deck, active_tab=0, active_card=0)
    positions: list[tuple[int, int]] = []
    p.deck_position_changed.connect(lambda t, c: positions.append((t, c)))

    assert p.interview_mode is True
    assert p.countdown_end == 0.0
    assert p.moving() is False
    p.tick()
    assert p.offset == 0.0
    assert p.timer.interval() == FPS_IDLE

    # Solo muestra la tarjeta activa, escapando HTML peligroso y sin mezclar la tarjeta 2.
    plain = p.doc.toPlainText()
    assert "Conflict <img src=x>" in plain
    assert "Product wanted a rush." in plain
    assert "Zero downtime." in plain
    assert "Second Story" not in plain
    assert "Outage on Friday." not in plain
    assert "<img src=x>" not in p.doc.toHtml()

    def key(k):
        p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    # Cambiar de tarjeta con PgDn / 1-9 y de pestaña con ] / [ / Tab sin cuenta regresiva.
    key(Qt.Key.Key_PageDown)
    assert deck.active_card == 1
    assert p.countdown_end == 0.0
    assert "Outage on Friday." in p.doc.toPlainText()
    assert "Product wanted a rush." not in p.doc.toPlainText()

    key(Qt.Key.Key_1)
    assert deck.active_card == 0

    key(Qt.Key.Key_BracketRight)
    assert deck.active_tab == 1 and deck.active_card == 0
    assert "Hiring Manager" in p.doc.toPlainText()

    assert p.focusNextPrevChild(False) is False
    assert deck.active_tab == 0
    assert positions[-2:] == [(1, 0), (0, 0)]

    # Ocultar al instante (H) deja el lienzo completamente transparente sin perder geometría.
    geom = p.geometry()
    key(Qt.Key.Key_H)
    assert p.blanked is True
    img_blank = QImage(p.width(), p.height(), QImage.Format.Format_ARGB32_Premultiplied)
    img_blank.fill(Qt.GlobalColor.transparent)
    p.render(img_blank)
    assert img_blank.pixelColor(p.width() // 2, p.height() // 2).alpha() == 0
    assert p.geometry() == geom

    p.handle_remote("hide", -1)
    assert p.blanked is False
    img_vis = QImage(p.width(), p.height(), QImage.Format.Format_ARGB32_Premultiplied)
    img_vis.fill(Qt.GlobalColor.transparent)
    p.render(img_vis)
    assert img_vis.pixelColor(p.width() // 2, p.height() // 2).alpha() > 0

    p.close()
    qapp.processEvents()


def test_mainwindow_dual_mode_tabs_remote_and_persistence(qapp, tmp_path, monkeypatch):
    import json

    from subvoz import app as app_mod
    from subvoz.config import interview_deck_file
    from subvoz.settings import SettingsDialog

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = app_mod.MainWindow()
    assert w.conf["app_mode"] == "teleprompter"
    assert w.stack.currentIndex() == 0
    assert w._actions[0][0].text() == "▶ Iniciar prompter"

    # Cambiar a modo Entrevista desde la barra de herramientas.
    w.set_app_mode("interview")
    assert w.stack.currentIndex() == 1
    assert w._actions[0][0].text() == "▶ Iniciar HUD"
    assert "Entrevista" in w.status.currentMessage()

    # Añadir, renombrar y eliminar pestañas.
    initial_tabs = w.deck_tabs.count()
    assert w.add_interview_tab("Empresa X") is True
    assert w.deck_tabs.count() == initial_tabs + 1
    w._tab_editors[-1].setPlainText("# Cultura [fit]\n- Equipo pequeño y autónomo.\n")
    assert w.rename_interview_tab("Empresa ACME") is True
    assert w.deck_tabs.tabText(w.deck_tabs.currentIndex()) == "Empresa ACME"
    assert w._deck_dirty is True

    # Guardar atómicamente en interview_deck.json y verificar persistencia.
    w.save_internal()
    assert w._deck_dirty is False
    assert interview_deck_file().exists()
    saved = json.loads(interview_deck_file().read_text(encoding="utf-8"))
    assert saved["tabs"][-1]["title"] == "Empresa ACME"

    # Remoto abre el HUD directamente en la pestaña/tarjeta solicitada y sincroniza estado.
    w.conf["remote"] = True
    w.conf["remote_port"] = 0
    w.apply_remote()
    assert w.remote.state["app_mode"] == "interview"
    assert len(w.remote.state["tabs"]) == initial_tabs + 1

    w.on_remote("tab", 1)
    assert w.prompter is not None and w.prompter.interview_mode is True
    assert w.deck.active_tab == 1
    assert w.deck_tabs.currentIndex() == 1
    assert w.remote.state["open"] is True
    assert w.remote.state["active_tab"] == 1

    w.on_remote("card", 1)
    assert w.deck.active_card == 1
    assert w.remote.state["active_card"] == 1

    w.on_remote("hide", -1)
    assert w.prompter.blanked is True
    assert w.remote.state["hidden"] is True

    # Eliminar pestaña recién creada; no permite eliminar la última pestaña.
    w.deck_tabs.setCurrentIndex(w.deck_tabs.count() - 1)
    assert w.delete_interview_tab() is True
    assert w.deck_tabs.count() == initial_tabs

    # Cambiar idioma NO sobrescribe un mazo editado por el usuario.
    w._tab_editors[0].setPlainText("# Custom Card\nKept intact")
    d = SettingsDialog(w.conf, w)
    assert d.app_mode.currentData() == "interview"
    d.language.setCurrentIndex(d.language.findData("en"))
    d.apply()
    w.apply_language("es")
    assert "Kept intact" in w._tab_editors[0].toPlainText()

    # Importar un .md en modo entrevista lo agrega como nueva pestaña; .json inválido avisa.
    md_path = tmp_path / "extra.md"
    md_path.write_text("# Imported [demo]\n- Bullet 1\n", encoding="utf-8")
    monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a: (str(md_path), "")))
    tabs_before = w.deck_tabs.count()
    w.open_file()
    assert w.deck_tabs.count() == tabs_before + 1
    assert w.deck.tabs[-1].title == "extra"

    warnings_shown: list[tuple[str, str]] = []
    monkeypatch.setattr(app_mod.QMessageBox, "warning",
                        staticmethod(lambda _p, title, msg: warnings_shown.append((title, msg))))
    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a: (str(bad_json), "")))
    w.open_file()
    assert len(warnings_shown) == 1

    # Exportar a archivo .json explícito.
    out_json = tmp_path / "exported.json"
    monkeypatch.setattr(app_mod.QFileDialog, "getSaveFileName", staticmethod(lambda *a: (str(out_json), "")))
    assert w.save_as() is True
    assert json.loads(out_json.read_text(encoding="utf-8"))["tabs"][-1]["title"] == "extra"

    w.conf["remote"] = False
    w.stop_prompter()
    w.close()
    qapp.processEvents()


def test_interview_stepper_and_answer_timer_prompter(qapp, tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.interview import InterviewDeck, InterviewTab
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(
        language="en",
        app_mode="interview",
        interview_view="stepper",
        interview_target_sec=100,
        voice=False,
        countdown=0,
        notch_height=160,
    )
    deck = InterviewDeck(
        tabs=[
            InterviewTab(
                "STAR",
                "# Scope Clash <script>x</script> [conflict, leadership]\n"
                "S: Rush request from PM.\n"
                "T: Keep checkout reliable.\n"
                "A: Shipped behind feature flag.\n"
                "R: Zero downtime and +28% adoption.\n\n"
                "# Prose Only [notes]\n"
                "Plain paragraph without bullets.\n",
            ),
            InterviewTab("Questions", "# Hiring Manager [leadership]\n- First 90 days?\n"),
        ],
        active_tab=0,
        active_card=0,
    )
    p = Prompter(conf, "", VoiceMeter(), deck=deck, active_tab=0, active_card=0)

    # En modo paso a paso solo aparece el punto activo (S), sin mezclar T/A/R ni HTML sin escapar.
    assert p.active_beat == 0
    plain = p.doc.toPlainText()
    assert "Rush request from PM." in plain
    assert "Keep checkout reliable." not in plain
    assert "Zero downtime" not in plain
    assert "<script>x</script>" not in p.doc.toHtml()

    def key(k, mod=Qt.KeyboardModifier.NoModifier):
        p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mod))

    # Espacio avanza, Shift+Espacio / Backspace retroceden, y se acotan a los extremos.
    key(Qt.Key.Key_Space)
    assert p.active_beat == 1
    assert "Keep checkout reliable." in p.doc.toPlainText()
    assert "Rush request from PM." not in p.doc.toPlainText()

    p.handle_remote("beat_next", -1)
    p.handle_remote("beat_next", -1)
    p.handle_remote("beat_next", -1)
    assert p.active_beat == 3
    assert "Zero downtime" in p.doc.toPlainText()

    key(Qt.Key.Key_Space, Qt.KeyboardModifier.ShiftModifier)
    assert p.active_beat == 2
    p.handle_remote("beat_prev", -1)
    assert p.active_beat == 1

    # Tecla S alterna entre vista completa y paso a paso.
    key(Qt.Key.Key_S)
    assert p.interview_view() == "card"
    assert "Rush request from PM." in p.doc.toPlainText()
    assert "Zero downtime" in p.doc.toPlainText()
    key(Qt.Key.Key_S)
    assert p.interview_view() == "stepper"
    assert "Keep checkout reliable." in p.doc.toPlainText()

    # Temporizador de respuesta: zonas <75 %, 75-99 %, >=100 %, reinicio con T / remoto y al cambiar tarjeta.
    p._timer_start = time.monotonic() - 10.0
    assert p.answer_timer_zone() == "ok"
    assert not p.grab().isNull()

    p._timer_start = time.monotonic() - 80.0
    assert p.answer_timer_zone() == "warn"
    assert not p.grab().isNull()

    p._timer_start = time.monotonic() - 110.0
    assert p.answer_timer_zone() == "over"
    assert not p.grab().isNull()

    key(Qt.Key.Key_T)
    assert p.answer_elapsed() < 2.0
    assert p.answer_timer_zone() == "ok"

    p._timer_start = time.monotonic() - 110.0
    p.handle_remote("timer_reset", -1)
    assert p.answer_elapsed() < 2.0

    # Cambiar a tarjeta sin puntos (solo prosa) reinicia temporizador/punto y muestra la prosa completa.
    p._timer_start = time.monotonic() - 95.0
    p.select_card(1)
    assert p.active_beat == 0
    assert p.answer_elapsed() < 2.0
    assert "Plain paragraph without bullets." in p.doc.toPlainText()

    # Salto directo entre pestañas por índice plano (card_jump) reinicia temporizador y cambia pestaña.
    p._timer_start = time.monotonic() - 95.0
    p.handle_remote("card_jump", 2)
    assert deck.active_tab == 1 and deck.active_card == 0
    assert p.answer_elapsed() < 2.0
    assert "First 90 days?" in p.doc.toPlainText()

    p.close()
    qapp.processEvents()


def test_mainwindow_star_builder_tag_matrix_and_remote_int02(qapp, tmp_path, monkeypatch):
    import time

    from subvoz import app as app_mod
    from subvoz.settings import SettingsDialog

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = app_mod.MainWindow()
    w.set_app_mode("interview")

    # Ajustes guarda interview_view e interview_target_sec y los aplica sin reiniciar el temporizador vivo.
    d = SettingsDialog(w.conf, w)
    d.interview_view.setCurrentIndex(d.interview_view.findData("stepper"))
    d.interview_target.setValue(90)
    d.apply()
    assert w.conf["interview_view"] == "stepper"
    assert w.conf["interview_target_sec"] == 90

    # Constructor STAR (diálogo + inserción en la pestaña activa) refresca matriz de etiquetas.
    dlg = app_mod.StarCardDialog("en", w)
    dlg.title_edit.setText("Migration Rollout")
    dlg.tags_edit.setText("leadership, reliability")
    dlg.s_edit.setText("Legacy DB hit limits.")
    dlg.t_edit.setText("Migrate with zero downtime.")
    dlg.a_edit.setText("Dual-write with shadow reads.")
    dlg.r_edit.setText("Cut p99 by 60%.")
    vals = dlg.values()
    dlg.close()

    w.deck_tabs.setCurrentIndex(0)
    assert w.add_star_card(**vals) is True
    assert "# Migration Rollout [leadership, reliability]" in w._tab_editors[0].toPlainText()
    assert w._deck_dirty is True

    # Etiqueta compartida entre pestañas lista tarjetas de varias pestañas y salta a la elegida.
    w.deck_tabs.setCurrentIndex(1)
    assert w.add_star_card(
        title="Team Mentoring",
        tags="leadership",
        situation="Junior onboarding slow.",
        task="Halve ramp time.",
        action="Built pairing playbook.",
        result="Ramp cut from 6 to 3 weeks.",
    ) is True

    idx = w.tag_box.findData("leadership")
    assert idx >= 0
    w.tag_box.setCurrentIndex(idx)
    targets = [w.tag_cards_box.itemData(i) for i in range(w.tag_cards_box.count())]
    assert len(targets) >= 2
    assert len({t for t, _ in targets}) >= 2

    # Iniciar HUD y saltar vía matriz de etiquetas y vía remoto (card_jump / beat_next / timer_reset).
    w.conf["remote"] = True
    w.conf["remote_port"] = 0
    w.apply_remote()
    w.start_prompter()
    assert w.prompter is not None and w.prompter.interview_view() == "stepper"

    # Aplicar ajustes en vivo preserva el temporizador en curso.
    w.prompter._timer_start = time.monotonic() - 40.0
    monkeypatch.setattr(app_mod.SettingsDialog, "exec", lambda self: 1)
    monkeypatch.setattr(app_mod.SettingsDialog, "apply", lambda self: self.conf.update(interview_target_sec=150))
    w.open_settings()
    assert w.prompter.answer_elapsed() >= 39.0
    assert w.remote.state["timer_target"] == 150

    target_tab, target_card = targets[0]
    w.tag_cards_box.setCurrentIndex(0)
    w._jump_selected_tag_card()
    assert w.deck.active_tab == target_tab and w.deck.active_card == target_card

    # Salto entre pestañas vía comando remoto card_jump.
    last_flat = len(w.remote.state["all_cards"]) - 1
    assert last_flat > 0
    w.on_remote("card_jump", last_flat)
    expected_last = w.remote.state["all_cards"][last_flat]
    assert w.deck.active_tab == expected_last["tab"]
    assert w.deck.active_card == expected_last["card"]

    # Avanzar/retroceder punto y reiniciar temporizador vía remoto.
    w.on_remote("tab", 1)
    w.on_remote("beat_next", -1)
    assert w.prompter.active_beat == 1
    assert w.remote.state["active_beat"] == 1
    assert w.remote.state["beat_count"] == 4

    w.on_remote("beat_prev", -1)
    assert w.prompter.active_beat == 0
    assert w.remote.state["active_beat"] == 0

    w.prompter._timer_start = time.monotonic() - 160.0
    w.push_state()
    assert w.remote.state["timer_zone"] == "over"
    w.on_remote("timer_reset", -1)
    assert w.remote.state["timer_zone"] == "ok"
    assert w.remote.state["timer_elapsed"] < 2

    w.conf["remote"] = False
    w.stop_prompter()
    w.close()
    qapp.processEvents()


def test_interview_prompter_voice_beat_tracking_hud_and_card_switch(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.interview import BeatMatcher, InterviewDeck, InterviewTab
    from subvoz.prompter import FPS_IDLE, FPS_VOICE, Prompter

    class _FakeBeatTracker:
        def __init__(self) -> None:
            self.active = True
            self.word_index = -1
            self.paused_calls: list[bool] = []
            self.seeks: list[int] = []
            self.aligners: list[BeatMatcher] = []

        def set_paused(self, paused: bool) -> None:
            self.paused_calls.append(paused)

        def seek(self, idx: int) -> None:
            self.seeks.append(idx)
            self.word_index = idx

        def set_aligner(self, aligner: BeatMatcher) -> None:
            self.aligners.append(aligner)
            self.word_index = aligner.cursor

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(
        language="en",
        app_mode="interview",
        interview_view="card",
        voice=True,
        voice_mode="words",
        countdown=0,
        notch_height=160,
    )
    deck = InterviewDeck(
        tabs=[
            InterviewTab(
                "STAR",
                "# Conflict [conflict]\n"
                "S: Product wanted a rush launch.\n"
                "T: Keep checkout reliable.\n"
                "A: Shipped behind a feature flag.\n"
                "R: Zero downtime.\n\n"
                "# Prose Only [notes]\n"
                "Paragraph with no structured beats.\n",
            ),
        ],
        active_tab=0,
        active_card=0,
    )
    voice = VoiceMeter()
    voice.stream = object()
    tracker = _FakeBeatTracker()
    p = Prompter(conf, "", voice, tracker=tracker, deck=deck, active_tab=0, active_card=0)
    beat_events = 0

    def on_beat():
        nonlocal beat_events
        beat_events += 1

    p.beat_changed.connect(on_beat)
    assert p.using_beat_tracking() is True
    assert p.completed_beat == -1
    assert p.active_beat == 0
    assert len(tracker.aligners) == 1
    assert "✓" not in p.doc.toPlainText()

    # Avance por voz marca S cubierto en vista completa y enfoca T.
    tracker.word_index = 0
    p.tick()
    assert p.completed_beat == 0
    assert p.active_beat == 1
    assert beat_events == 1
    assert p.timer.interval() == FPS_VOICE
    assert "✓ S:" in p.doc.toPlainText()
    assert not p.grab().isNull()

    # En vista paso a paso, cubrir T avanza foco a A, reinicia offset y muestra ✓ en migas.
    p.toggle_interview_view()
    assert p.interview_view() == "stepper"
    p.offset = 30.0
    tracker.word_index = 1
    p.tick()
    assert p.completed_beat == 1
    assert p.active_beat == 2
    assert p.offset == 0.0
    assert "✓ S" in p.doc.toPlainText() and "✓ T" in p.doc.toPlainText()
    assert "Shipped behind a feature flag." in p.doc.toPlainText()
    assert not p.grab().isNull()

    # Retroceso manual desmarca el punto y sincroniza tracker.seek().
    p.step_beat(-1)
    assert p.active_beat == 1
    assert p.completed_beat == 0
    assert tracker.seeks[-1] == 0

    # Ocultar con H pausa el tracker y pasa a FPS_IDLE; volver a mostrar reanuda.
    p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_H, Qt.KeyboardModifier.NoModifier))
    p.tick()
    assert tracker.paused_calls[-1] is True
    assert p.timer.interval() == FPS_IDLE
    p.toggle_blank(False)
    p.tick()
    assert tracker.paused_calls[-1] is False
    assert p.timer.interval() == FPS_VOICE

    # Cambiar a tarjeta sin puntos reemplaza el BeatMatcher, limpia ✓ y pausa ASR.
    aligners_before = len(tracker.aligners)
    p.select_card(1)
    assert len(tracker.aligners) == aligners_before + 1
    assert len(tracker.aligners[-1].beats) == 0
    assert p.completed_beat == -1
    p.tick()
    assert tracker.paused_calls[-1] is True

    p.close()
    qapp.processEvents()


def test_mainwindow_interview_voice_beat_lifecycle_fallback_and_remote(qapp, tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from subvoz import app as app_mod
    from subvoz.interview import BeatMatcher

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = app_mod.MainWindow()
    w.conf.update(
        language="en",
        app_mode="interview",
        voice=True,
        voice_mode="words",
        speech_lang="en",
        remote=True,
        remote_port=0,
    )
    w.apply_language()
    w.apply_app_mode()
    w.apply_remote()
    w.deck_tabs.setCurrentIndex(1)  # STAR Stories (4 beats por tarjeta)

    voice_events: list[str] = []

    def fake_voice_start(device=""):
        voice_events.append(f"start:{device}")
        w.voice.stream = object()
        w.voice.error = ""
        return True

    def fake_voice_stop():
        voice_events.append("stop")
        w.voice.stream = None

    monkeypatch.setattr(w.voice, "start", fake_voice_start)
    monkeypatch.setattr(w.voice, "stop", fake_voice_stop)

    tracker_starts: list[tuple[str, BeatMatcher]] = []
    tracker_swaps: list[BeatMatcher] = []
    tracker_seeks: list[int] = []
    succeed = False

    def fake_start(script_text: str, lang: str, *, aligner=None, recognizer_factory=None) -> bool:
        assert isinstance(aligner, BeatMatcher)
        tracker_starts.append((lang, aligner))
        if not succeed:
            w.word_tracker.active = False
            w.word_tracker.lang = ""
            w.word_tracker.error_code = "no_model"
            w.word_tracker.error = "missing en"
            return False
        w.word_tracker.active = True
        w.word_tracker.lang = lang
        w.word_tracker.word_index = aligner.cursor
        w.word_tracker.error_code = ""
        w.word_tracker.error = ""
        return True

    def fake_stop():
        w.word_tracker.active = False
        w.word_tracker.lang = ""

    def fake_set_aligner(aligner: BeatMatcher):
        tracker_swaps.append(aligner)
        w.word_tracker.word_index = aligner.cursor

    def fake_seek(idx: int):
        tracker_seeks.append(idx)
        w.word_tracker.word_index = idx

    monkeypatch.setattr(w.word_tracker, "start", fake_start)
    monkeypatch.setattr(w.word_tracker, "stop", fake_stop)
    monkeypatch.setattr(w.word_tracker, "set_aligner", fake_set_aligner)
    monkeypatch.setattr(w.word_tracker, "seek", fake_seek)

    # 1. Sin modelo instalado: cae limpiamente a modo manual, detiene el mic y avisa en la barra de estado.
    w.start_prompter()
    assert w.prompter is not None and w.prompter.interview_mode is True
    assert w.prompter.using_beat_tracking() is False
    assert w.voice.stream is None
    assert w.voice._audio_sink is None
    assert "Voice beat tracking unavailable" in w.status.currentMessage()
    assert w.remote.state["voice_beats"] is False
    w.stop_prompter()
    qapp.processEvents()

    # 2. Con motor y modelo disponibles: arranca con BeatMatcher, conecta sumidero y publica estado remoto.
    succeed = True
    tracker_starts.clear()
    tracker_swaps.clear()
    w.start_prompter()
    assert len(tracker_starts) == 1 and tracker_starts[0][0] == "en"
    assert len(tracker_starts[0][1].beats) == 4
    assert w.voice._audio_sink == w.word_tracker.push_audio
    assert w.prompter.using_beat_tracking() is True
    assert w.remote.state["voice_beats"] is True
    assert w.remote.state["completed_beat"] == -1
    assert [b["label"] for b in w.remote.state["beats"]] == ["S", "T", "A", "R"]

    # 3. Al detectar un punto por voz, HUD y remoto reflejan el check-off al instante.
    w.word_tracker.word_index = 1
    w.prompter.tick()
    assert w.prompter.completed_beat == 1
    assert w.prompter.active_beat == 2
    assert w.remote.state["completed_beat"] == 1
    assert w.remote.state["active_beat"] == 2

    # 4. Tecla V desactiva y vuelve a activar voz preservando los puntos ya cubiertos.
    w.prompter.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert w.conf["voice"] is False
    assert w.word_tracker.active is False
    assert w.voice._audio_sink is None
    assert w.remote.state["voice_beats"] is False
    assert w.prompter.completed_beat == 1

    tracker_seeks.clear()
    w.prompter.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.NoModifier))
    assert w.conf["voice"] is True
    assert w.word_tracker.active is True
    assert tracker_seeks == [1]
    assert w.remote.state["voice_beats"] is True

    # 5. Cambiar de tarjeta vía remoto intercambia BeatMatcher sin recargar ni llamar start() de nuevo.
    starts_before_switch = len(tracker_starts)
    swaps_before_switch = len(tracker_swaps)
    w.on_remote("card", 1)
    assert len(tracker_starts) == starts_before_switch
    assert len(tracker_swaps) == swaps_before_switch + 1
    assert w.prompter.completed_beat == -1
    assert w.remote.state["completed_beat"] == -1

    # 6. Ajustes en vivo: cambiar parámetro no relacionado preserva temporizador y tracker; pasar a volume apaga voz.
    w.prompter._timer_start = time.monotonic() - 25.0
    monkeypatch.setattr(app_mod.SettingsDialog, "exec", lambda self: 1)
    monkeypatch.setattr(app_mod.SettingsDialog, "apply", lambda self: self.conf.update(interview_target_sec=150))
    starts_before_settings = len(tracker_starts)
    w.open_settings()
    assert len(tracker_starts) == starts_before_settings
    assert w.prompter.answer_elapsed() >= 24.0

    monkeypatch.setattr(app_mod.SettingsDialog, "apply", lambda self: self.conf.update(voice_mode="volume"))
    w.open_settings()
    assert w.word_tracker.active is False
    assert w.voice.stream is None
    assert w.remote.state["voice_beats"] is False

    w.conf["remote"] = False
    w.stop_prompter()
    w.close()
    qapp.processEvents()


def test_interview_prompter_wheel_and_boundary_navigation_preserve_state(qapp, tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace

    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtGui import QKeyEvent

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.interview import BeatMatcher, InterviewDeck, InterviewTab
    from subvoz.prompter import Prompter

    class _SpyBeatTracker:
        def __init__(self) -> None:
            self.active = True
            self.word_index = -1
            self.seeks: list[int] = []
            self.aligners: list[BeatMatcher] = []

        def set_paused(self, paused: bool) -> None:
            pass

        def seek(self, idx: int) -> None:
            self.seeks.append(idx)
            self.word_index = idx

        def set_aligner(self, aligner: BeatMatcher) -> None:
            self.aligners.append(aligner)
            self.word_index = aligner.cursor

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(
        language="en",
        app_mode="interview",
        interview_view="card",
        voice=True,
        voice_mode="words",
        countdown=0,
        notch_height=100,
    )
    long_line = "Detailed context with many words so the cue card scrolls vertically in the notch window. " * 3
    deck = InterviewDeck(
        tabs=[
            InterviewTab(
                "STAR",
                f"# Outage [crisis]\n"
                f"S: {long_line}\n"
                f"T: {long_line}\n"
                f"A: {long_line}\n"
                f"R: {long_line}\n\n"
                f"# Second Story [ownership]\n"
                f"S: {long_line}\n"
                f"R: {long_line}\n",
            ),
            InterviewTab("Questions", "# Hiring Manager [team]\n- What does 90-day success look like?\n"),
        ],
        active_tab=0,
        active_card=0,
    )
    voice = VoiceMeter()
    voice.stream = object()
    tracker = _SpyBeatTracker()
    p = Prompter(conf, "", voice, tracker=tracker, deck=deck, active_tab=0, active_card=0)
    positions: list[tuple[int, int]] = []
    p.deck_position_changed.connect(lambda t, c: positions.append((t, c)))

    def key(k):
        p.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    # 1. Rueda del ratón en modo Entrevista desplaza la tarjeta sin llamar tracker.seek(-1).
    tracker.word_index = 1
    p.tick()
    assert p.completed_beat == 1 and p.active_beat == 2
    p._timer_start = time.monotonic() - 75.0
    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -240)))
    scrolled_offset = p.offset
    assert scrolled_offset > 0.0
    assert p._target_offset == scrolled_offset
    assert tracker.seeks == []
    assert p.completed_beat == 1

    # El seguimiento de puntos por voz continúa con normalidad tras desplazar con la rueda.
    tracker.word_index = 2
    p.tick()
    assert p.completed_beat == 2 and p.active_beat == 3

    # 2. Pulsaciones en los bordes o a la misma tarjeta no borran temporizador, check-offs ni scroll.
    aligners_before = len(tracker.aligners)
    for k in (Qt.Key.Key_PageUp, Qt.Key.Key_1, Qt.Key.Key_5, Qt.Key.Key_BracketLeft):
        key(k)
    p.handle_remote("tab", 0)
    p.handle_remote("card", 0)
    p.handle_remote("card_jump", 0)
    assert (deck.active_tab, deck.active_card) == (0, 0)
    assert p.completed_beat == 2
    assert p.offset == scrolled_offset
    assert p.answer_elapsed() >= 74.0
    assert len(tracker.aligners) == aligners_before
    assert positions == []

    # 3. En la última tarjeta de la pestaña 0, PgDn / 5 / 2 / [ tampoco reinician ni regresan a tarjeta 0.
    key(Qt.Key.Key_PageDown)
    assert (deck.active_tab, deck.active_card) == (0, 1)
    assert positions == [(0, 1)]
    tracker.word_index = 0
    p.tick()
    assert p.completed_beat == 0
    p._timer_start = time.monotonic() - 75.0
    p.wheelEvent(SimpleNamespace(angleDelta=lambda: QPoint(0, -240)))
    card1_offset = p.offset
    assert card1_offset > 0.0
    aligners_before = len(tracker.aligners)
    for k in (Qt.Key.Key_PageDown, Qt.Key.Key_5, Qt.Key.Key_2, Qt.Key.Key_BracketLeft):
        key(k)
    assert (deck.active_tab, deck.active_card) == (0, 1)
    assert p.completed_beat == 0
    assert p.offset == card1_offset
    assert p.answer_elapsed() >= 74.0
    assert len(tracker.aligners) == aligners_before
    assert positions == [(0, 1)]

    # 4. En la última pestaña, ] y PgDn son no-op.
    key(Qt.Key.Key_BracketRight)
    assert (deck.active_tab, deck.active_card) == (1, 0)
    p._timer_start = time.monotonic() - 75.0
    aligners_before = len(tracker.aligners)
    key(Qt.Key.Key_BracketRight)
    key(Qt.Key.Key_PageDown)
    assert (deck.active_tab, deck.active_card) == (1, 0)
    assert p.answer_elapsed() >= 74.0
    assert len(tracker.aligners) == aligners_before

    # 5. Si MainWindow muta deck antes de llamar select_tab_card, el cambio real sí se aplica.
    deck.active_tab = 0
    deck.active_card = 0
    p.select_tab_card(0, 0)
    assert (deck.active_tab, deck.active_card) == (0, 0)
    assert p.answer_elapsed() < 2.0
    assert "Outage" in p.doc.toPlainText()

    p.close()
    qapp.processEvents()


def test_interview_open_rejects_non_deck_json_without_mutating_deck(qapp, tmp_path, monkeypatch):
    import json

    from subvoz import app as app_mod
    from subvoz.interview import InterviewDeck, InterviewTab, deck_to_dict

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings_shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        app_mod.QMessageBox,
        "warning",
        staticmethod(lambda _p, title, msg: warnings_shown.append((title, msg))),
    )

    w = app_mod.MainWindow()
    w.set_app_mode("interview")
    w.deck = InterviewDeck(tabs=[InterviewTab("Mine", "# Real Story\nS: Kept")], active_tab=0, active_card=0)
    w._rebuild_deck_tabs()
    w._deck_dirty = False
    orig_path = tmp_path / "original.json"
    w.deck_path = orig_path
    orig_title = w.windowTitle()

    for idx, payload in enumerate(
        (
            '{"speed": 45, "mode": "notch"}',
            "[1, 2, 3]",
            '{"tabs": []}',
            '{"tabs": ["not-a-dict", 123]}',
        )
    ):
        bad = tmp_path / f"foreign_{idx}.json"
        bad.write_text(payload, encoding="utf-8")
        monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a, p=bad: (str(p), "")))
        w.open_file()
        assert len(warnings_shown) == idx + 1
        assert [t.title for t in w.deck.tabs] == ["Mine"]
        assert "Real Story" in w._tab_editors[0].toPlainText()
        assert w.deck_path == orig_path
        assert w._deck_dirty is False
        assert w.windowTitle() == orig_title

    # Un mazo JSON válido sí carga y actualiza self.deck y self.deck_path.
    valid = tmp_path / "valid_deck.json"
    valid.write_text(
        json.dumps(deck_to_dict(InterviewDeck(tabs=[InterviewTab("Imported", "# OK\n- Item")]))),
        encoding="utf-8",
    )
    monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a: (str(valid), "")))
    w.open_file()
    assert [t.title for t in w.deck.tabs] == ["Imported"]
    assert w.deck_path == valid
    assert w._deck_dirty is True
    assert valid.name in w.windowTitle()
    w.close()
    qapp.processEvents()


def test_first_run_autosave_and_deck_export_permissions(qapp, tmp_path, monkeypatch):
    import stat

    from subvoz import app as app_mod
    from subvoz.config import config_dir, script_file

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert not config_dir().exists()

    w = app_mod.MainWindow()
    w.editor.setPlainText("# First Run\nPrivate script")
    w.save_internal()
    assert stat.S_IMODE(config_dir().stat().st_mode) == 0o700
    assert stat.S_IMODE(script_file().stat().st_mode) == 0o600
    assert not script_file().with_name("guion.md.tmp").exists()

    w.set_app_mode("interview")
    export_dir = tmp_path / "exports"
    export_dir.mkdir(mode=0o755)
    export_dir.chmod(0o755)
    out_json = export_dir / "exported.json"
    monkeypatch.setattr(app_mod.QFileDialog, "getSaveFileName", staticmethod(lambda *a: (str(out_json), "")))
    assert w.save_as() is True
    assert stat.S_IMODE(export_dir.stat().st_mode) == 0o755
    assert stat.S_IMODE(out_json.stat().st_mode) == 0o600
    assert not out_json.with_name("exported.json.tmp").exists()
    w.close()
    qapp.processEvents()


def test_setup_platform_wayland_fallback(monkeypatch):
    from subvoz.app import setup_platform

    # Wayland por defecto fuerza xcb.
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.delenv("SUBVOZ_WAYLAND", raising=False)
    setup_platform()
    assert os.environ.get("QT_QPA_PLATFORM") == "xcb"

    # SUBVOZ_WAYLAND=1 respeta Wayland nativo.
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("SUBVOZ_WAYLAND", "1")
    setup_platform()
    assert "QT_QPA_PLATFORM" not in os.environ

    # QT_QPA_PLATFORM explícito nunca se sobreescribe.
    monkeypatch.delenv("SUBVOZ_WAYLAND", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    setup_platform()
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"

    # Sin WAYLAND_DISPLAY no toca QT_QPA_PLATFORM.
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    setup_platform()
    assert "QT_QPA_PLATFORM" not in os.environ


def test_interview_parse_caching_in_prompter_and_mainwindow(qapp, tmp_path, monkeypatch):
    from subvoz import app as app_mod
    from subvoz import interview as iv_mod
    from subvoz.interview import InterviewDeck, InterviewTab
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert "moveEvent" not in Prompter.__dict__

    w = app_mod.MainWindow()
    w.conf.update(language="en", app_mode="interview", remote=True, remote_port=0, voice=False)
    w.apply_app_mode()
    w.apply_remote()
    w.deck = InterviewDeck(
        tabs=[
            InterviewTab(
                f"Tab {t}",
                "\n\n".join(
                    f"# Card {t}-{c} [tag{t}, shared]\nS: Situation {t}-{c}.\nR: Result {t}-{c}."
                    for c in range(6)
                ),
            )
            for t in range(8)
        ],
        active_tab=0,
        active_card=0,
    )
    w._rebuild_deck_tabs()
    w.start_prompter()
    p = w.prompter
    assert p is not None and p.interview_mode is True
    assert "interview_view" not in w.remote.state

    calls = 0
    orig_parse = iv_mod.parse_cards

    def counting_parse(content: str, lang: str = "es"):
        nonlocal calls
        calls += 1
        return orig_parse(content, lang)

    monkeypatch.setattr(iv_mod, "parse_cards", counting_parse)

    # En reposo: tick(), paintEvent() (grab) y push_state() hacen 0 parseos.
    for _ in range(10):
        p.tick()
    for _ in range(3):
        assert not p.grab().isNull()
    for _ in range(5):
        w.push_state()
    assert calls == 0

    # Editar una pestaña parsea exactamente esa pestaña una sola vez (antes 37).
    edited = w._tab_editors[0].toPlainText().replace("Card 0-0", "Edited 0-0")
    w._tab_editors[0].setPlainText(edited)
    assert calls == 1
    assert "Edited 0-0" in p.doc.toPlainText()
    assert w.remote.state["cards"][0]["title"] == "Edited 0-0"

    # Fotogramas y envíos remotos posteriores vuelven a hacer 0 parseos.
    p.tick()
    assert not p.grab().isNull()
    w.push_state()
    assert calls == 1

    w.conf["remote"] = False
    w.stop_prompter()
    w.close()
    qapp.processEvents()


def test_jump_section_clamps_to_max_offset_in_tall_window(qapp, tmp_path, monkeypatch):
    import time

    from subvoz.audio import VoiceMeter
    from subvoz.config import load_conf
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf.update(
        mode="floating",
        float_geometry=[50, 50, 620, 500],
        voice=False,
        countdown=0,
        speed=45,
        font_size=24,
    )
    script = (
        "# Opening\n"
        + ("Long paragraph to push the closing heading well past the viewport.\n" * 18)
        + "# Closing\nShort final line."
    )
    p = Prompter(conf, script, VoiceMeter())
    assert len(p.section_y) == 2
    assert p.section_y[1] - 4 > p.max_offset()

    p.jump_section(1)
    assert p.offset == pytest.approx(p.max_offset())
    before = p.offset
    p._last = time.monotonic() - 0.1
    p.tick()
    assert p.offset == pytest.approx(before)

    p.close()
    qapp.processEvents()


def test_settings_preserves_disconnected_input_device(qapp, tmp_path, monkeypatch):
    from subvoz import settings as st
    from subvoz.config import load_conf

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(st, "input_devices", lambda: [(1, "Built-in Mic")])

    # Micrófono desconectado guardado se conserva en español y en inglés al editar otro ajuste.
    for lang, label in (("es", "7 (no conectado)"), ("en", "7 (disconnected)")):
        conf = load_conf()
        conf.update(language=lang, input_device="7", speed=45)
        d = st.SettingsDialog(conf)
        assert d.device.currentData() == "7"
        assert d.device.currentText() == label
        d.speed.setValue(80)
        d.apply()
        assert conf["input_device"] == "7"
        assert conf["speed"] == 80
        d.close()

    # Micrófono conectado o predeterminado no añade elemento fantasma.
    conf_conn = load_conf()
    conf_conn.update(language="en", input_device="1")
    d_conn = st.SettingsDialog(conf_conn)
    assert d_conn.device.count() == 2
    assert d_conn.device.currentData() == "1"
    d_conn.close()

    conf_def = load_conf()
    conf_def.update(language="en", input_device="")
    d_def = st.SettingsDialog(conf_def)
    assert d_def.device.count() == 2
    assert d_def.device.currentData() == ""
    d_def.close()
    qapp.processEvents()


def test_modular_interview_ui_and_hud_separation(qapp, tmp_path, monkeypatch):
    from subvoz import app as app_mod
    from subvoz.audio import VoiceMeter
    from subvoz.interview_hud import InterviewHud
    from subvoz.interview_ui import InterviewWorkspace, StarCardDialog
    from subvoz.prompter import Prompter

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert app_mod.StarCardDialog is StarCardDialog

    w = app_mod.MainWindow()
    assert isinstance(w.interview_panel, InterviewWorkspace)

    p_tp = Prompter(w.conf, "# Uno\nHola", VoiceMeter())
    assert p_tp._interview is None
    assert p_tp.interview_mode is False
    p_tp.close()

    w.set_app_mode("interview")
    w.conf["voice"] = False
    w.start_prompter()
    assert w.prompter is not None
    assert isinstance(w.prompter._interview, InterviewHud)
    assert w.prompter.interview_mode is True

    w.stop_prompter()
    w.close()
    qapp.processEvents()


def test_settings_dialog_compact_and_scrollable_on_small_screens(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint, QPointF, QRect, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QDialog, QScrollArea

    from subvoz import settings as st
    from subvoz.config import load_conf

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    class _SmallScreen:
        def availableGeometry(self):
            return QRect(0, 0, 800, 480)

    monkeypatch.setattr(st.SettingsDialog, "_dialog_screen", lambda self: _SmallScreen())
    conf = load_conf()
    conf["language"] = "en"
    d = st.SettingsDialog(conf)
    d.show()
    qapp.processEvents()

    assert isinstance(d.scroll_area, QScrollArea)
    assert d.scroll_area.widgetResizable() is True
    assert d.scroll_area.widget() is d._content
    # Los botones Aceptar/Cancelar permanecen fuera del área con scroll, siempre visibles.
    assert not d.scroll_area.isAncestorOf(d._buttons)
    # El diálogo cabe cómodamente en una pantalla de 480 px de alto y se puede reducir aún más.
    assert d.height() <= 480 - 90
    assert d.sizeHint().height() <= 480 - 90
    assert d.minimumWidth() <= 320
    assert d.minimumHeight() <= 220
    # Fuente compacta respecto a la fuente base de la aplicación.
    app_pt = qapp.font().pointSizeF()
    dlg_pt = QDialog.font(d).pointSizeF()
    if app_pt > 0 and dlg_pt > 0:
        assert dlg_pt <= app_pt

    vbar = d.scroll_area.verticalScrollBar()
    assert vbar.maximum() > 0

    # La rueda sobre un QComboBox (incluso con foco) o QSpinBox sin foco desplaza el scroll sin alterar valores.
    d.language.setFocus()
    orig_lang_idx = d.language.currentIndex()
    ev = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(d.language, ev)
    qapp.processEvents()
    assert vbar.value() > 0
    assert d.language.currentIndex() == orig_lang_idx

    before_spin_scroll = vbar.value()
    orig_speed = d.speed.value()
    ev2 = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(d.speed, ev2)
    qapp.processEvents()
    assert vbar.value() > before_spin_scroll
    assert d.speed.value() == orig_speed

    # Mostrar calib_msg dentro del scroll no desborda el diálogo.
    h_before = d.height()
    d.show_calib("Done: background noise 10 %, sensitivity set to 70.")
    qapp.processEvents()
    assert d.calib_msg.isVisible()
    assert d.height() == h_before
    d.close()

    # Sin pantalla disponible (None), usa límites seguros sin fallar.
    monkeypatch.setattr(st.SettingsDialog, "_dialog_screen", lambda self: None)
    d_none = st.SettingsDialog(conf)
    assert d_none.height() <= 540
    assert d_none.width() <= 500
    d_none.close()
    qapp.processEvents()


def test_qr_widget_renders_white_quiet_zone_and_dark_modules(qapp):
    from subvoz.qr import QUIET_ZONE
    from subvoz.remote_dialog import QrWidget

    w = QrWidget()
    w.resize(220, 220)
    url = "http://192.168.1.20:8765/?t=abcdefghijklmnop123456"
    w.set_text(url)
    assert w.matrix is not None

    img = w.grab().toImage()
    n = len(w.matrix)
    total = n + 2 * QUIET_ZONE
    cell = max(1, min(w.width(), w.height()) // total)
    qr_px = total * cell
    ox = (w.width() - qr_px) // 2
    oy = (w.height() - qr_px) // 2

    white = (255, 255, 255)
    black = (0, 0, 0)
    # Zona tranquila blanca de 4 módulos en los 4 bordes.
    for x, y in (
        (ox + cell, oy + cell),
        (ox + qr_px - cell, oy + cell),
        (ox + cell, oy + qr_px - cell),
        (ox + qr_px - cell, oy + qr_px - cell),
    ):
        c = img.pixelColor(x, y)
        assert (c.red(), c.green(), c.blue()) == white

    # Módulos oscuros del patrón de búsqueda superior izquierdo (fila 0, col 0).
    fx = ox + QUIET_ZONE * cell + cell // 2
    fy = oy + QUIET_ZONE * cell + cell // 2
    fc = img.pixelColor(fx, fy)
    assert (fc.red(), fc.green(), fc.blue()) == black

    # Texto vacío o demasiado largo limpia la matriz sin lanzar excepción.
    w.set_text("", "No QR")
    assert w.matrix is None
    w.grab()
    w.set_text("x" * 400, "Too long")
    assert w.matrix is None
    w.close()
    qapp.processEvents()


def test_remote_dialog_transports_copy_refresh_and_error_honesty(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QGuiApplication

    from subvoz.config import load_conf
    from subvoz.remote import RemoteBridge
    from subvoz.remote_dialog import RemoteDialog
    from subvoz.remote_transports import RemoteEndpoint

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    conf = load_conf()
    conf["language"] = "en"

    lan_ep = RemoteEndpoint("lan", "wlp2s0", "192.168.1.20", "192.168.1.0/24", True)
    usb_ep = RemoteEndpoint("usb", "enx001122334455", "172.20.10.2", "172.20.10.0/28", False, "ipheth", True)
    ts_ep = RemoteEndpoint("tailscale", "tailscale0", "100.97.55.101", "100.64.0.0/10", False)

    current_eps: list[RemoteEndpoint] = [lan_ep, usb_ep, ts_ep]
    bridge = RemoteBridge()
    monkeypatch.setattr(bridge, "endpoints", lambda: list(current_eps))

    # 1. Estado desactivado: sin QR/URL, con botón para activar.
    enabled_urls: list[str] = []

    def do_enable():
        conf["remote"] = True
        bridge.start(0, conf["remote_token"], host="127.0.0.1", lang="en")

    d = RemoteDialog(
        bridge,
        conf,
        on_enable=do_enable,
        on_selection_changed=lambda u: enabled_urls.append(u),
    )
    assert d.qr_widget.matrix is None
    assert d.url_edit.text() == ""
    assert not d.copy_url_btn.isEnabled()
    assert not d.enable_btn.isHidden()
    assert not d.refresh_timer.isActive()

    try:
        # Mostrar activa el temporizador de actualización en vivo.
        d.show()
        qapp.processEvents()
        assert d.refresh_timer.isActive()

        # Activar desde el diálogo levanta el servidor y llena QR + transporte + ufw.
        d.enable_btn.click()
        qapp.processEvents()
        assert bridge.server is not None
        assert d.qr_widget.matrix is not None
        expected_lan = bridge.url_for("192.168.1.20")
        assert d.url_edit.text() == expected_lan
        assert d.copy_url_btn.isEnabled()
        assert "192.168.1.0/24" in d.ufw_edit.text()

        # Copiar URL y copiar comando ufw al portapapeles.
        d.copy_url_btn.click()
        assert QGuiApplication.clipboard().text() == expected_lan
        d.copy_ufw_btn.click()
        assert QGuiApplication.clipboard().text() == d.ufw_edit.text()

        # Cambiar a USB actualiza conf, QR, URL, ufw (172.20.10.0/28) y guía dual-link nmcli.
        d.transport_box.setCurrentIndex(1)
        qapp.processEvents()
        expected_usb = bridge.url_for("172.20.10.2")
        assert conf["remote_transport"] == "usb"
        assert d.url_edit.text() == expected_usb
        assert "172.20.10.0/28" in d.ufw_edit.text()
        assert "ipv4.never-default yes" in d.tips_label.text()
        assert enabled_urls[-1] == expected_usb

        # Cambiar a Tailscale usa regla `in on tailscale0`.
        d.transport_box.setCurrentIndex(2)
        qapp.processEvents()
        assert conf["remote_transport"] == "tailscale"
        assert f"in on tailscale0 to any port {bridge.port}" in d.ufw_edit.text()

        # Cerrar detiene el temporizador de actualización para no hacer polling en segundo plano.
        d.done(0)
        qapp.processEvents()
        assert not d.refresh_timer.isActive()

        # 2. Preferencia ausente inicialmente (usb) -> muestra aviso de respaldo y cambia al aparecer USB.
        conf["remote_transport"] = "usb"
        current_eps[:] = [lan_ep]
        d_live = RemoteDialog(bridge, conf)
        assert d_live.url_edit.text() == bridge.url_for("192.168.1.20")
        assert not d_live.fallback_label.isHidden()

        current_eps[:] = [lan_ep, usb_ep]
        d_live.refresh()
        assert d_live.url_edit.text() == bridge.url_for("172.20.10.2")
        assert d_live.fallback_label.isHidden()
        d_live.close()

        # 3. Error de puerto: jamás muestra el error como URL ni genera QR.
        bridge.stop()
        bridge.error = "Could not open port 8765: Address already in use"
        d_err = RemoteDialog(bridge, conf)
        assert "8765" in d_err.status_label.text()
        assert d_err.url_edit.text() == ""
        assert d_err.qr_widget.matrix is None
        assert not d_err.copy_url_btn.isEnabled()
        assert d_err.ufw_row_widget.isHidden()
        d_err.close()

        # 4. Ajuste en pantalla pequeña (800x480) y sin pantalla (None).
        class _SmallScreen:
            def availableGeometry(self):
                return QRect(0, 0, 800, 480)

        monkeypatch.setattr(RemoteDialog, "_dialog_screen", lambda self: _SmallScreen())
        d_small = RemoteDialog(bridge, conf)
        assert d_small.height() <= 480 - 70
        assert d_small.width() <= 800 - 40
        d_small.close()

        monkeypatch.setattr(RemoteDialog, "_dialog_screen", lambda self: None)
        d_none = RemoteDialog(bridge, conf)
        assert d_none.height() <= 560
        assert d_none.width() <= 540
        d_none.close()
    finally:
        bridge.stop()
        qapp.processEvents()


def test_mainwindow_remote_action_settings_transport_and_persistence(qapp, tmp_path, monkeypatch):
    from subvoz import app as app_mod
    from subvoz.config import REMOTE_TRANSPORTS, load_conf
    from subvoz.remote_dialog import RemoteDialog
    from subvoz.remote_transports import RemoteEndpoint
    from subvoz.settings import SettingsDialog

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    lan_ep = RemoteEndpoint("lan", "wlp2s0", "192.168.1.20", "192.168.1.0/24", True)
    usb_ep = RemoteEndpoint("usb", "enx001122334455", "172.20.10.2", "172.20.10.0/28", False, "ipheth", True)

    w = app_mod.MainWindow()
    monkeypatch.setattr(w.remote, "endpoints", lambda: [lan_ep, usb_ep])

    try:
        # _actions[0] sigue siendo action.start y action.remote existe y se traduce.
        assert w._actions[0][1] == "action.start"
        remote_act = next(a for a, k in w._actions if k == "action.remote")
        assert remote_act.text() == "Remoto"
        w.conf["language"] = "en"
        w.apply_language("es")
        assert remote_act.text() == "Remote"

        # SettingsDialog expone y guarda remote_transport.
        sd = SettingsDialog(w.conf, w)
        assert [sd.remote_transport.itemData(i) for i in range(sd.remote_transport.count())] == list(REMOTE_TRANSPORTS)
        sd.remote.setChecked(True)
        sd.port.setValue(w.conf["remote_port"])
        sd.remote_transport.setCurrentIndex(sd.remote_transport.findData("usb"))
        sd.apply()
        sd.close()
        assert w.conf["remote_transport"] == "usb"

        # apply_remote usa el transporte configurado.
        w.conf["remote_port"] = 0
        w.apply_remote()
        assert w.remote.server is not None
        assert w.remote_url == f"http://172.20.10.2:{w.remote.port}/?t={w.conf['remote_token']}"
        assert w.remote_url in w.status.currentMessage()

        # open_remote_dialog sincroniza cambios de transporte en vivo y persiste config.json.
        def fake_exec(dlg: RemoteDialog) -> int:
            dlg.transport_box.setCurrentIndex(0)  # cambia de USB a LAN
            return 0

        monkeypatch.setattr(RemoteDialog, "exec", fake_exec)
        w.open_remote_dialog()
        assert w.conf["remote_transport"] == "lan"
        assert w.remote_url == f"http://192.168.1.20:{w.remote.port}/?t={w.conf['remote_token']}"
        assert w.remote_url in w.status.currentMessage()
        assert load_conf()["remote_transport"] == "lan"
    finally:
        w.conf["remote"] = False
        w.apply_remote()
        w.close()
        qapp.processEvents()
