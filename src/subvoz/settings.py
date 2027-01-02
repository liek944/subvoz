"""Diálogo de ajustes."""
from __future__ import annotations

import threading

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from .audio import AUDIO_OK, CALIBRATION_SECONDS, VoiceMeter, calibrate, input_devices
from .config import APP_MODES, INTERVIEW_VIEWS, RANGES, REMOTE_TRANSPORTS, SPEECH_LANGS, VOICE_MODES
from .geometry import CAMERA_PRESETS, top_panel_height
from .i18n import LANGUAGES, tr
from .prompter import rect_tuple, target_screen
from .speech import SPEECH_OK
from .speech_models import (
    MODELS,
    DownloadCancelled,
    delete_model,
    download_model,
    is_model_installed,
    resolve_speech_lang,
)


def screen_label(s, lang: str = "es") -> str:
    g = s.geometry()
    model = " ".join(x for x in (s.manufacturer(), s.model()) if x).strip()
    extra = f" — {model}" if model else ""
    primary = tr(lang, "settings.screen_primary") if s is QGuiApplication.primaryScreen() else ""
    return f"{s.name()}{extra} · {g.width()}×{g.height()}{primary}"


def _scaled_font(base: QFont, factor: float, min_pt: float, min_px: int) -> QFont:
    font = QFont(base)
    if font.pointSizeF() > 0:
        font.setPointSizeF(max(min_pt, round(font.pointSizeF() * factor, 1)))
    elif font.pixelSize() > 0:
        font.setPixelSize(max(min_px, int(round(font.pixelSize() * factor))))
    return font


class _ScrollWheelGuard(QObject):
    """Redirige la rueda del mouse al área con scroll para evitar cambios accidentales."""

    def __init__(self, scroll_area: QScrollArea):
        super().__init__(scroll_area)
        self._scroll_area = scroll_area

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel and isinstance(obj, QWidget):
            if isinstance(obj, QComboBox) or not obj.hasFocus():
                self._scroll_area.wheelEvent(event)
                return True
        return super().eventFilter(obj, event)


class SettingsDialog(QDialog):
    _dl_progress = Signal(int, int)
    _dl_done = Signal(bool, str)

    def __init__(self, conf: dict, parent=None):
        super().__init__(parent)
        self.conf = conf
        self._lang = conf.get("language", "es")  # idioma fijo durante el diálogo; aplica al aceptar
        self._dl_cancel = threading.Event()
        self._dl_lang = ""
        self._downloading = False
        self._dl_progress.connect(self._on_dl_progress)
        self._dl_done.connect(self._on_dl_done)
        self.setWindowTitle(self._t("settings.title"))

        ui_font = _scaled_font(QDialog.font(self), 0.85, 8.0, 10)
        hint_font = _scaled_font(ui_font, 0.90, 7.5, 9)
        self.setFont(ui_font)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._wheel_guard = _ScrollWheelGuard(self.scroll_area)

        self._content = QWidget(self.scroll_area)
        self._content.setFont(ui_font)
        f = QFormLayout(self._content)
        f.setContentsMargins(2, 2, 6, 2)
        f.setHorizontalSpacing(8)
        f.setVerticalSpacing(3)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        def _compact_combo(cb: QComboBox, min_chars: int = 12) -> QComboBox:
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(min_chars)
            cb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            return cb

        def _hint_label() -> QLabel:
            lbl = QLabel()
            lbl.setFont(hint_font)
            lbl.setStyleSheet("color: gray")
            lbl.setWordWrap(True)
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            return lbl

        self.language = _compact_combo(QComboBox(), 8)
        for code, label in LANGUAGES:
            self.language.addItem(label, code)
        self.language.setCurrentIndex(max(0, self.language.findData(self._lang)))

        self.app_mode = _compact_combo(QComboBox(), 10)
        for app_mode in APP_MODES:
            self.app_mode.addItem(self._t(f"mode.{app_mode}"), app_mode)
        self.app_mode.setCurrentIndex(max(0, self.app_mode.findData(conf.get("app_mode", "teleprompter"))))
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.language, 1)
        row.addSpacing(4)
        row.addWidget(QLabel(self._t("settings.app_mode")))
        row.addWidget(self.app_mode, 1)
        f.addRow(self._t("settings.language"), row)

        self.interview_view = _compact_combo(QComboBox(), 14)
        for view in INTERVIEW_VIEWS:
            self.interview_view.addItem(self._t(f"settings.interview_view_{view}"), view)
        self.interview_view.setCurrentIndex(max(0, self.interview_view.findData(conf.get("interview_view", "card"))))
        f.addRow(self._t("settings.interview_view"), self.interview_view)

        self.interview_target = QSpinBox()
        self.interview_target.setRange(*RANGES["interview_target_sec"])
        self.interview_target.setSingleStep(15)
        self.interview_target.setSuffix(" s")
        self.interview_target.setValue(int(conf.get("interview_target_sec", 120)))
        f.addRow(self._t("settings.interview_target"), self.interview_target)

        self.mode = _compact_combo(QComboBox(), 14)
        self.mode.addItem(self._t("settings.mode_notch"), "notch")
        self.mode.addItem(self._t("settings.mode_floating"), "floating")
        self.mode.setCurrentIndex(0 if conf["mode"] == "notch" else 1)
        f.addRow(self._t("settings.mode"), self.mode)

        # --- pantalla ---
        self.screen_box = _compact_combo(QComboBox(), 14)
        self.screen_box.addItem(self._t("settings.screen_auto"), "")
        for s in QGuiApplication.screens():
            self.screen_box.addItem(screen_label(s, self._lang), s.name())
        idx = self.screen_box.findData(conf["screen"])
        if idx < 0 and conf["screen"]:
            self.screen_box.addItem(self._t("settings.screen_disconnected", name=conf["screen"]), conf["screen"])
            idx = self.screen_box.count() - 1
        self.screen_box.setCurrentIndex(max(0, idx))
        self.screen_box.currentIndexChanged.connect(self.update_panel_hint)
        f.addRow(self._t("settings.screen"), self.screen_box)

        # --- posición de la cámara ---
        self.cam_preset = _compact_combo(QComboBox(), 10)
        for label_key, key in (("settings.cam_center", "center"), ("settings.cam_left", "left"),
                               ("settings.cam_right", "right"), ("settings.cam_custom", "custom")):
            self.cam_preset.addItem(self._t(label_key), key)
        self.cam_pct = QSpinBox(); self.cam_pct.setRange(0, 100); self.cam_pct.setSuffix(" %")
        self.cam_pct.setValue(conf["camera_x_pct"])
        self.cam_pct.setToolTip(self._t("settings.cam_tooltip"))
        self._sync_preset(conf["camera_x_pct"])
        self.cam_preset.activated.connect(self._preset_chosen)
        self.cam_pct.valueChanged.connect(self._sync_preset)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.cam_preset, 1); row.addWidget(self.cam_pct)
        f.addRow(self._t("settings.camera"), row)

        # --- panel superior ---
        self.panel = _compact_combo(QComboBox(), 14)
        self.panel.addItem(self._t("settings.panel_below"), "below")
        self.panel.addItem(self._t("settings.panel_over"), "over")
        self.panel.setCurrentIndex(max(0, self.panel.findData(conf["panel_mode"])))
        self.panel_hint = _hint_label()
        panel_box = QVBoxLayout(); panel_box.setContentsMargins(0, 0, 0, 0); panel_box.setSpacing(2)
        panel_box.addWidget(self.panel)
        panel_box.addWidget(self.panel_hint)
        f.addRow(self._t("settings.panel"), panel_box)
        self.update_panel_hint()

        # --- tamaño ---
        self.nw = QSpinBox(); self.nw.setRange(15, 100); self.nw.setSuffix(self._t("settings.notch_w_suffix"))
        self.nw.setValue(conf["notch_width_pct"])
        self.nh = QSpinBox()
        self.nh.setRange(*RANGES["notch_height"])
        self.nh.setSuffix(self._t("settings.notch_h_suffix"))
        self.nh.setValue(conf["notch_height"])
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.nw, 1); row.addWidget(self.nh, 1)
        f.addRow(self._t("settings.notch_size"), row)

        self.font = QSpinBox(); self.font.setRange(10, 90); self.font.setValue(conf["font_size"])
        self.text_color = conf["text_color"]
        self.btn_color = QPushButton(self.text_color)
        self.btn_color.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.btn_color.clicked.connect(self.pick_color)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.font)
        row.addSpacing(4)
        row.addWidget(QLabel(self._t("settings.text_color")))
        row.addWidget(self.btn_color)
        row.addStretch(1)
        f.addRow(self._t("settings.font_size"), row)

        self.opacity = QSlider(Qt.Orientation.Horizontal); self.opacity.setRange(80, 255)
        self.opacity.setValue(conf["bg_opacity"])
        f.addRow(self._t("settings.bg_opacity"), self.opacity)

        self.speed = QSpinBox(); self.speed.setRange(5, 300); self.speed.setValue(conf["speed"])
        self.speed.setSuffix(" px/s")
        self.countdown = QSpinBox(); self.countdown.setRange(0, 10); self.countdown.setValue(conf["countdown"])
        self.countdown.setSuffix(" s")
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.speed)
        row.addSpacing(4)
        row.addWidget(QLabel(self._t("settings.countdown")))
        row.addWidget(self.countdown)
        row.addStretch(1)
        f.addRow(self._t("settings.speed"), row)

        self.voice = QCheckBox(self._t("settings.voice_check"))
        self.voice.setChecked(conf["voice"])
        if not AUDIO_OK:
            self.voice.setText(self._t("settings.voice_unavail"))
            self.voice.setEnabled(False)
        f.addRow(self._t("settings.voice"), self.voice)

        self.voice_mode = _compact_combo(QComboBox(), 14)
        for mode in VOICE_MODES:
            self.voice_mode.addItem(self._t(f"settings.voice_mode_{mode}"), mode)
        idx = self.voice_mode.findData(conf.get("voice_mode", "volume"))
        self.voice_mode.setCurrentIndex(max(0, idx))
        f.addRow(self._t("settings.voice_mode"), self.voice_mode)

        self.speech_lang = _compact_combo(QComboBox(), 14)
        self.speech_lang.addItem(self._t("settings.speech_lang_auto"), "auto")
        for code, label in LANGUAGES:
            if code in SPEECH_LANGS:
                self.speech_lang.addItem(label, code)
        idx = self.speech_lang.findData(conf.get("speech_lang", "auto"))
        self.speech_lang.setCurrentIndex(max(0, idx))
        f.addRow(self._t("settings.speech_lang"), self.speech_lang)

        self.model_status = _hint_label()
        self.model_btn = QPushButton()
        self.model_btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.model_btn.clicked.connect(self._toggle_model_action)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.model_status, 1); row.addWidget(self.model_btn)
        f.addRow(self._t("settings.model"), row)

        self.sens = QSlider(Qt.Orientation.Horizontal); self.sens.setRange(0, 100)
        self.sens.setValue(conf["sensitivity"])
        self.calib_btn = QPushButton(self._t("settings.calib_btn"))
        self.calib_btn.setToolTip(self._t("settings.calib_tooltip"))
        self.calib_btn.clicked.connect(self.start_calibration)
        self.calib_btn.setEnabled(AUDIO_OK)
        self.calib_msg = _hint_label()
        self.calib_msg.hide()
        sens_box = QVBoxLayout(); sens_box.setContentsMargins(0, 0, 0, 0); sens_box.setSpacing(2)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.sens, 1); row.addWidget(self.calib_btn)
        sens_box.addLayout(row)
        sens_box.addWidget(self.calib_msg)
        f.addRow(self._t("settings.sensitivity"), sens_box)
        self._calib_meter: VoiceMeter | None = None
        self._calib_left = 0
        self._calib_gen = 0

        self.voice.toggled.connect(self._update_voice_controls)
        self.voice_mode.currentIndexChanged.connect(self._update_voice_controls)
        self.speech_lang.currentIndexChanged.connect(self._update_voice_controls)
        self.language.currentIndexChanged.connect(self._update_voice_controls)
        self._update_voice_controls()

        self.device = _compact_combo(QComboBox(), 14)
        self.device.addItem(self._t("settings.mic_default"), "")
        for i, name in input_devices():
            self.device.addItem(f"{i}: {name}", str(i))
        idx = self.device.findData(conf["input_device"])
        if idx < 0 and conf["input_device"]:
            self.device.addItem(
                self._t("settings.mic_disconnected", name=conf["input_device"]),
                conf["input_device"],
            )
            idx = self.device.count() - 1
        self.device.setCurrentIndex(max(0, idx))
        f.addRow(self._t("settings.mic"), self.device)

        self.hover = QCheckBox(self._t("settings.hover")); self.hover.setChecked(conf["hover_pause"])
        self.mirror = QCheckBox(self._t("settings.mirror")); self.mirror.setChecked(conf["mirror"])
        opts_box = QVBoxLayout(); opts_box.setContentsMargins(0, 0, 0, 0); opts_box.setSpacing(2)
        opts_box.addWidget(self.hover)
        opts_box.addWidget(self.mirror)
        f.addRow("", opts_box)

        self.remote = QCheckBox(self._t("settings.remote_check"))
        self.remote.setChecked(conf["remote"])
        f.addRow(self._t("settings.remote"), self.remote)
        self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setValue(conf["remote_port"])
        self.remote_transport = _compact_combo(QComboBox(), 10)
        for transport in REMOTE_TRANSPORTS:
            self.remote_transport.addItem(self._t(f"remote.transport_{transport}"), transport)
        idx = self.remote_transport.findData(conf.get("remote_transport", "auto"))
        self.remote_transport.setCurrentIndex(max(0, idx))
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        row.addWidget(self.port)
        row.addSpacing(4)
        row.addWidget(QLabel(self._t("settings.remote_transport")))
        row.addWidget(self.remote_transport, 1)
        f.addRow(self._t("settings.port"), row)

        for cls in (QComboBox, QSpinBox, QSlider):
            for widget in self._content.findChildren(cls):
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                widget.installEventFilter(self._wheel_guard)

        self.scroll_area.setWidget(self._content)
        outer.addWidget(self.scroll_area, 1)

        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        outer.addWidget(sep)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self._t("btn.ok"))
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self._t("btn.cancel"))
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        outer.addWidget(self._buttons)

        self._fit_to_screen()

    def _dialog_screen(self):
        parent = self.parentWidget()
        scr = parent.screen() if parent is not None else None
        return scr if scr is not None else QGuiApplication.primaryScreen()

    def _compute_preferred_size(self) -> QSize:
        self._content.adjustSize()
        content_hint = self._content.sizeHint()
        buttons_hint = self._buttons.sizeHint()
        sb_w = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent) + 8
        margins = self.layout().contentsMargins() if self.layout() is not None else None
        mw = (margins.left() + margins.right()) if margins is not None else 16
        mh = (margins.top() + margins.bottom()) if margins is not None else 16

        ideal_w = max(content_hint.width() + sb_w + mw, buttons_hint.width() + mw)
        ideal_h = content_hint.height() + buttons_hint.height() + mh + 22

        scr = self._dialog_screen()
        if scr is not None:
            avail = scr.availableGeometry()
            max_w = max(300, min(int(avail.width() * 0.90), avail.width() - 40))
            max_h = max(220, min(int(avail.height() * 0.78), avail.height() - 90, 580))
        else:
            max_w, max_h = 500, 540

        return QSize(min(ideal_w, max_w), min(ideal_h, max_h))

    def _fit_to_screen(self) -> None:
        self._pref_size = self._compute_preferred_size()
        self.setMinimumSize(min(320, self._pref_size.width()), min(220, self._pref_size.height()))
        self.resize(self._pref_size)

    def sizeHint(self) -> QSize:
        return self._pref_size

    def _t(self, key: str, **kw: object) -> str:
        return tr(self._lang, key, **kw)

    def _sync_preset(self, pct: int):
        key = next((k for k, v in CAMERA_PRESETS.items() if v == pct), "custom")
        self.cam_preset.setCurrentIndex(self.cam_preset.findData(key))

    def _preset_chosen(self, _i: int):
        key = self.cam_preset.currentData()
        if key in CAMERA_PRESETS:
            self.cam_pct.setValue(CAMERA_PRESETS[key])

    def update_panel_hint(self, *_):
        s = target_screen({"screen": self.screen_box.currentData()})
        if s is None:
            self.panel_hint.clear()
            return
        h = top_panel_height(rect_tuple(s.geometry()), rect_tuple(s.availableGeometry()))
        self.panel_hint.setText(self._t("settings.panel_detected", h=h) if h else self._t("settings.panel_none"))

    # ---------- calibración ----------
    def start_calibration(self):
        meter = VoiceMeter()
        if not meter.start(self.device.currentData() or ""):
            self.show_calib(self._t("settings.calib_err", err=meter.error))
            return
        self._calib_gen += 1
        self._calib_meter = meter
        meter.begin_capture()
        self._calib_left = int(CALIBRATION_SECONDS)
        self.calib_btn.setEnabled(False)
        self.show_calib(self._t("settings.calib_silence"))
        self._calib_tick(self._calib_gen)

    def _calib_tick(self, gen: int | None = None):
        if self._calib_meter is None or (gen is not None and gen != self._calib_gen):
            return
        if self._calib_left > 0:
            self.calib_btn.setText(self._t("settings.calib_measuring", left=self._calib_left))
            self._calib_left -= 1
            tick_gen = self._calib_gen if gen is None else gen
            QTimer.singleShot(1000, lambda g=tick_gen: self._calib_tick(g))
            return
        meter, self._calib_meter = self._calib_meter, None
        levels = meter.end_capture()
        meter.stop()
        self.calib_btn.setText(self._t("settings.calib_btn"))
        self._update_voice_controls()
        if not levels:
            self.show_calib(self._t("settings.calib_no_audio"))
            return
        sens, noise, too_noisy = calibrate(levels)
        self.sens.setValue(sens)
        if too_noisy:
            self.show_calib(self._t("settings.calib_noisy"))
        else:
            self.show_calib(self._t("settings.calib_done", noise=round(noise * 100), sens=sens))

    def show_calib(self, msg: str):
        self.calib_msg.setText(msg)
        self.calib_msg.show()
        self.scroll_area.ensureWidgetVisible(self.calib_msg)

    # ---------- voz y modelos ----------
    def _target_speech_lang(self) -> str:
        return resolve_speech_lang(self.speech_lang.currentData() or "auto", self.language.currentData() or self._lang)

    def _update_voice_controls(self, *_):
        voice_on = self.voice.isChecked() and AUDIO_OK
        vol_active = voice_on and self.voice_mode.currentData() == "volume"
        if not vol_active and self._calib_meter is not None:
            self._calib_gen += 1
            self._calib_meter.stop()
            self._calib_meter = None
            self.calib_btn.setText(self._t("settings.calib_btn"))
            self.calib_msg.hide()
        self.sens.setEnabled(vol_active)
        self.calib_btn.setEnabled(vol_active and self._calib_meter is None)

        self.speech_lang.setEnabled(not self._downloading)
        self.language.setEnabled(not self._downloading)

        lang = self._dl_lang if self._downloading and self._dl_lang else self._target_speech_lang()
        spec = MODELS.get(lang)
        size_mb = spec.size_mb if spec is not None else 0
        name = spec.name if spec is not None else lang

        if not SPEECH_OK:
            self.model_status.setText(self._t("settings.model_no_engine"))
            self.model_btn.setText(self._t("settings.model_download", size=size_mb))
            self.model_btn.setEnabled(False)
        elif self._downloading:
            self.model_btn.setText(self._t("settings.model_cancel"))
            self.model_btn.setEnabled(not self._dl_cancel.is_set())
        elif is_model_installed(lang):
            self.model_status.setText(self._t("settings.model_ready", name=name))
            self.model_btn.setText(self._t("settings.model_delete"))
            self.model_btn.setEnabled(True)
        else:
            self.model_status.setText(self._t("settings.model_missing", name=name))
            self.model_btn.setText(self._t("settings.model_download", size=size_mb))
            self.model_btn.setEnabled(True)

    def _toggle_model_action(self):
        if self._downloading:
            self._dl_cancel.set()
            self.model_btn.setEnabled(False)
            return
        if not SPEECH_OK:
            return
        lang = self._target_speech_lang()
        if is_model_installed(lang):
            try:
                delete_model(lang)
            except OSError as e:
                self._update_voice_controls()
                self.model_status.setText(self._t("settings.model_error", err=e))
                return
            self._update_voice_controls()
            return

        cancel = threading.Event()
        self._dl_cancel = cancel
        self._dl_lang = lang
        self._downloading = True
        self._update_voice_controls()
        self.model_status.setText(self._t("settings.model_downloading", progress="0 %"))
        threading.Thread(
            target=self._run_download,
            args=(lang, cancel),
            daemon=True,
            name="subvoz-model-download",
        ).start()

    def _run_download(self, lang: str, cancel: threading.Event) -> None:
        def on_progress(downloaded: int, total: int) -> None:
            if cancel.is_set():
                return
            try:
                self._dl_progress.emit(int(downloaded), int(total))
            except RuntimeError:
                pass

        ok = False
        err = ""
        try:
            download_model(lang, on_progress=on_progress, cancel=cancel)
            ok = True
        except DownloadCancelled:
            cancel.set()
        except Exception as e:
            err = str(e) or type(e).__name__
        try:
            self._dl_done.emit(ok, err)
        except RuntimeError:
            pass

    def _on_dl_progress(self, downloaded: int, total: int) -> None:
        if not self._downloading or self._dl_cancel.is_set():
            return
        if total > 0:
            progress = f"{min(100, int(downloaded * 100 / total))} %"
        else:
            progress = f"{downloaded / (1024 * 1024):.1f} MB"
        self.model_status.setText(self._t("settings.model_downloading", progress=progress))

    def _on_dl_done(self, ok: bool, err: str) -> None:
        cancelled = self._dl_cancel.is_set()
        self._downloading = False
        self._dl_lang = ""
        self._update_voice_controls()
        if not ok:
            if cancelled or not err:
                self.model_status.setText(self._t("settings.model_cancelled"))
            else:
                self.model_status.setText(self._t("settings.model_error", err=err))

    def done(self, r):
        self._calib_gen += 1
        if self._calib_meter is not None:
            self._calib_meter.stop()
            self._calib_meter = None
        if self._downloading:
            self._dl_cancel.set()
            self._downloading = False
        for sig, slot in (
            (self._dl_progress, self._on_dl_progress),
            (self._dl_done, self._on_dl_done),
        ):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        super().done(r)

    def pick_color(self):
        col = QColorDialog.getColor(QColor(self.text_color), self)
        if col.isValid():
            self.text_color = col.name()
            self.btn_color.setText(self.text_color)

    def apply(self):
        c = self.conf
        c["language"] = self.language.currentData()
        c["app_mode"] = self.app_mode.currentData()
        c["interview_view"] = self.interview_view.currentData()
        c["interview_target_sec"] = self.interview_target.value()
        c["mode"] = self.mode.currentData()
        c["notch_width_pct"] = self.nw.value()
        c["screen"] = self.screen_box.currentData()
        c["camera_x_pct"] = self.cam_pct.value()
        c["panel_mode"] = self.panel.currentData()
        c["notch_height"] = self.nh.value()
        c["font_size"] = self.font.value()
        c["text_color"] = self.text_color
        c["bg_opacity"] = self.opacity.value()
        c["speed"] = self.speed.value()
        c["voice"] = self.voice.isChecked()
        c["voice_mode"] = self.voice_mode.currentData()
        c["speech_lang"] = self.speech_lang.currentData()
        c["sensitivity"] = self.sens.value()
        c["input_device"] = self.device.currentData()
        c["countdown"] = self.countdown.value()
        c["hover_pause"] = self.hover.isChecked()
        c["mirror"] = self.mirror.isChecked()
        c["remote"] = self.remote.isChecked()
        c["remote_port"] = self.port.value()
        c["remote_transport"] = self.remote_transport.currentData()
