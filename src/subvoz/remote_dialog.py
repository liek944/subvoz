"""Diálogo de conexión remota con código QR, selector de transporte y guía de red."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr
from .qr import QUIET_ZONE, encode_qr
from .remote import RemoteBridge
from .remote_transports import RemoteEndpoint, needs_keep_wifi_hint, select_endpoint, ufw_command_for


def _endpoint_label(ep: RemoteEndpoint, lang: str) -> str:
    kind_label = tr(lang, f"remote.transport_{ep.kind}")
    iface = f" — {ep.interface}" if ep.interface else ""
    extra = f" · {tr(lang, 'remote_dlg.hotspot_badge')}" if ep.kind == "lan" and ep.is_hotspot else ""
    return f"{kind_label}{iface} ({ep.ip}){extra}"


class QrWidget(QWidget):
    """Dibuja un código QR alineado a píxel con zona tranquila blanca de 4 módulos."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._matrix: tuple[tuple[bool, ...], ...] | None = None
        self._placeholder = ""
        self.setMinimumSize(180, 180)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @property
    def matrix(self) -> tuple[tuple[bool, ...], ...] | None:
        return self._matrix

    def sizeHint(self) -> QSize:
        return QSize(210, 210)

    def set_text(self, text: str, placeholder: str = "") -> None:
        self._placeholder = placeholder
        if not text:
            self._matrix = None
        else:
            try:
                self._matrix = encode_qr(text)
            except ValueError:
                self._matrix = None
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if self._matrix is not None:
            p.fillRect(self.rect(), QColor("#ffffff"))
            n = len(self._matrix)
            total = n + 2 * QUIET_ZONE
            side = min(self.width(), self.height())
            cell = max(1, side // total)
            qr_px = total * cell
            ox = (self.width() - qr_px) // 2
            oy = (self.height() - qr_px) // 2
            black = QColor("#000000")
            for r, row in enumerate(self._matrix):
                y = oy + (QUIET_ZONE + r) * cell
                for c, dark in enumerate(row):
                    if dark:
                        p.fillRect(ox + (QUIET_ZONE + c) * cell, y, cell, cell, black)
            return

        rect = self.rect().adjusted(1, 1, -2, -2)
        p.fillRect(rect, self.palette().alternateBase())
        p.setPen(QPen(self.palette().mid().color(), 1))
        p.drawRect(rect)
        if self._placeholder:
            p.setPen(self.palette().placeholderText().color())
            p.drawText(rect.adjusted(10, 10, -10, -10), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self._placeholder)


class RemoteDialog(QDialog):
    """Muestra QR, selector de transporte en vivo, copia de URL y guía de firewall."""

    REFRESH_MS = 2500

    def __init__(
        self,
        remote: RemoteBridge,
        conf: dict,
        *,
        on_enable: Callable[[], None] | None = None,
        on_selection_changed: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.remote = remote
        self.conf = conf
        self._lang = conf.get("language", "es")
        self._on_enable = on_enable
        self._on_selection_changed = on_selection_changed
        self._endpoints: list[RemoteEndpoint] = []
        self._user_selected_key: tuple[str, str] | None = None
        self._last_sig: object = None
        self._copy_reset_btn: QPushButton | None = None
        self._copy_reset_label = ""

        self.setWindowTitle(self._t("remote_dlg.title"))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(6)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        self._content = QWidget(self.scroll_area)
        lay = QVBoxLayout(self._content)
        lay.setContentsMargins(2, 2, 6, 2)
        lay.setSpacing(8)

        # Estado del servidor + botón de activación cuando está apagado
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(8)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        status_row.addWidget(self.status_label, 1)
        self.enable_btn = QPushButton(self._t("remote_dlg.enable"))
        self.enable_btn.clicked.connect(self._enable_remote)
        self.enable_btn.hide()
        status_row.addWidget(self.enable_btn)
        lay.addLayout(status_row)

        # Selector de transporte + botón actualizar
        trans_row = QHBoxLayout()
        trans_row.setContentsMargins(0, 0, 0, 0)
        trans_row.setSpacing(6)
        trans_row.addWidget(QLabel(self._t("remote_dlg.transport")))
        self.transport_box = QComboBox()
        self.transport_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.transport_box.setMinimumContentsLength(22)
        self.transport_box.currentIndexChanged.connect(self._on_transport_chosen)
        trans_row.addWidget(self.transport_box, 1)
        self.refresh_btn = QPushButton(self._t("remote_dlg.refresh"))
        self.refresh_btn.clicked.connect(self.refresh)
        trans_row.addWidget(self.refresh_btn)
        lay.addLayout(trans_row)

        self.fallback_label = QLabel()
        self.fallback_label.setWordWrap(True)
        self.fallback_label.setStyleSheet("color: gray")
        self.fallback_label.hide()
        lay.addWidget(self.fallback_label)

        # Código QR centrado
        qr_row = QHBoxLayout()
        qr_row.setContentsMargins(0, 2, 0, 2)
        qr_row.addStretch(1)
        self.qr_widget = QrWidget(self._content)
        qr_row.addWidget(self.qr_widget)
        qr_row.addStretch(1)
        lay.addLayout(qr_row)

        # URL de solo lectura + copiar
        mono = QFont("monospace")
        mono.setStyleHint(QFont.StyleHint.Monospace)

        url_row = QHBoxLayout()
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.setSpacing(6)
        url_row.addWidget(QLabel(self._t("remote_dlg.url")))
        self.url_edit = QLineEdit()
        self.url_edit.setReadOnly(True)
        self.url_edit.setFont(mono)
        url_row.addWidget(self.url_edit, 1)
        self.copy_url_btn = QPushButton(self._t("remote_dlg.copy_url"))
        self.copy_url_btn.clicked.connect(self._copy_url)
        url_row.addWidget(self.copy_url_btn)
        lay.addLayout(url_row)

        # Comando ufw copiable (nunca ejecutado automáticamente)
        self.ufw_row_widget = QWidget(self._content)
        ufw_lay = QHBoxLayout(self.ufw_row_widget)
        ufw_lay.setContentsMargins(0, 0, 0, 0)
        ufw_lay.setSpacing(6)
        ufw_lay.addWidget(QLabel(self._t("remote_dlg.firewall")))
        self.ufw_edit = QLineEdit()
        self.ufw_edit.setReadOnly(True)
        self.ufw_edit.setFont(mono)
        ufw_lay.addWidget(self.ufw_edit, 1)
        self.copy_ufw_btn = QPushButton(self._t("remote_dlg.copy_cmd"))
        self.copy_ufw_btn.clicked.connect(self._copy_ufw)
        ufw_lay.addWidget(self.copy_ufw_btn)
        lay.addWidget(self.ufw_row_widget)

        # Guía contextual (AP isolation / punto de acceso / doble enlace Wi-Fi / Tailscale)
        self.tips_label = QLabel()
        self.tips_label.setWordWrap(True)
        self.tips_label.setStyleSheet("color: gray")
        self.tips_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.tips_label)
        lay.addStretch(1)

        self.scroll_area.setWidget(self._content)
        outer.addWidget(self.scroll_area, 1)

        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        outer.addWidget(sep)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self._buttons.button(QDialogButtonBox.StandardButton.Close).setText(self._t("remote_dlg.close"))
        self._buttons.rejected.connect(self.reject)
        outer.addWidget(self._buttons)

        # Temporizador activo únicamente mientras el diálogo permanece visible.
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(self.REFRESH_MS)
        self.refresh_timer.timeout.connect(self.refresh)

        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.setInterval(1500)
        self._copy_timer.timeout.connect(self._restore_copy_label)

        self.refresh()
        self._fit_to_screen()

    def _t(self, key: str, **kw: object) -> str:
        return tr(self._lang, key, **kw)

    def _dialog_screen(self):
        parent = self.parentWidget()
        scr = parent.screen() if parent is not None else None
        return scr if scr is not None else QGuiApplication.primaryScreen()

    def _fit_to_screen(self) -> None:
        self._content.adjustSize()
        content_hint = self._content.sizeHint()
        buttons_hint = self._buttons.sizeHint()
        sb_w = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent) + 8
        ideal_w = max(460, content_hint.width() + sb_w + 20, buttons_hint.width() + 20)
        ideal_h = content_hint.height() + buttons_hint.height() + 40

        scr = self._dialog_screen()
        if scr is not None:
            avail = scr.availableGeometry()
            max_w = max(340, min(int(avail.width() * 0.90), avail.width() - 40, 620))
            max_h = max(260, min(int(avail.height() * 0.85), avail.height() - 70, 620))
        else:
            max_w, max_h = 540, 560

        pref = QSize(min(ideal_w, max_w), min(ideal_h, max_h))
        self.setMinimumSize(min(340, pref.width()), min(260, pref.height()))
        self.resize(pref)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if not self.refresh_timer.isActive():
            self.refresh_timer.start()

    def hideEvent(self, e) -> None:
        self.refresh_timer.stop()
        super().hideEvent(e)

    def closeEvent(self, e) -> None:
        self.refresh_timer.stop()
        self._copy_timer.stop()
        super().closeEvent(e)

    def done(self, r: int) -> None:
        self.refresh_timer.stop()
        self._copy_timer.stop()
        super().done(r)

    def _enable_remote(self) -> None:
        if self._on_enable is not None:
            self._on_enable()
        self._last_sig = None
        self.refresh()

    def _copy_text(self, text: str, btn: QPushButton, default_label: str) -> None:
        if not text:
            return
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(text)
        self._restore_copy_label()
        self._copy_reset_btn = btn
        self._copy_reset_label = default_label
        btn.setText(self._t("remote_dlg.copied"))
        self._copy_timer.start()

    def _restore_copy_label(self) -> None:
        if self._copy_reset_btn is not None:
            self._copy_reset_btn.setText(self._copy_reset_label)
            self._copy_reset_btn = None
            self._copy_reset_label = ""

    def _copy_url(self) -> None:
        self._copy_text(self.url_edit.text(), self.copy_url_btn, self._t("remote_dlg.copy_url"))

    def _copy_ufw(self) -> None:
        self._copy_text(self.ufw_edit.text(), self.copy_ufw_btn, self._t("remote_dlg.copy_cmd"))

    def _choose_endpoint(self, endpoints: list[RemoteEndpoint]) -> RemoteEndpoint | None:
        if not endpoints:
            self._user_selected_key = None
            return None
        if self._user_selected_key is not None:
            for ep in endpoints:
                if (ep.kind, ep.ip) == self._user_selected_key:
                    return ep
            self._user_selected_key = None
        return select_endpoint(endpoints, self.conf.get("remote_transport", "auto"))

    def _apply_endpoint_ui(self, ep: RemoteEndpoint | None) -> None:
        preferred = self.conf.get("remote_transport", "auto")
        if ep is None:
            self.fallback_label.hide()
            self.qr_widget.set_text("", self._t("remote_dlg.qr_placeholder_none"))
            self.url_edit.setText("")
            self.copy_url_btn.setEnabled(False)
            self.ufw_row_widget.hide()
            self.ufw_edit.setText("")
            self.tips_label.setText(self._t("remote_dlg.tip_no_iface"))
            self.tips_label.show()
            return

        if preferred != "auto" and ep.kind != preferred:
            self.fallback_label.setText(
                self._t(
                    "remote_dlg.preferred_fallback",
                    preferred=self._t(f"remote.transport_{preferred}"),
                    active=self._t(f"remote.transport_{ep.kind}"),
                )
            )
            self.fallback_label.show()
        else:
            self.fallback_label.hide()

        url = self.remote.url_for(ep.ip)
        self.qr_widget.set_text(url, self._t("remote_dlg.qr_placeholder_none"))
        self.url_edit.setText(url)
        self.copy_url_btn.setEnabled(bool(url))

        try:
            ufw_cmd = ufw_command_for(ep, self.remote.port)
        except ValueError:
            ufw_cmd = ""
        self.ufw_edit.setText(ufw_cmd)
        self.ufw_row_widget.setVisible(bool(ufw_cmd))

        if ep.kind == "tailscale":
            tip = self._t("remote_dlg.tip_tailscale", iface=ep.interface or "tailscale0")
        elif needs_keep_wifi_hint(ep):
            tip = self._t("remote_dlg.tip_dual_link", transport=self._t(f"remote.transport_{ep.kind}"))
        elif ep.is_hotspot:
            tip = self._t("remote_dlg.tip_hotspot", subnet=ep.subnet)
        else:
            tip = self._t("remote_dlg.tip_lan")
        self.tips_label.setText(tip)
        self.tips_label.show()

    def _on_transport_chosen(self, index: int) -> None:
        if self.remote.server is None or not (0 <= index < len(self._endpoints)):
            return
        ep = self._endpoints[index]
        self._user_selected_key = (ep.kind, ep.ip)
        self.conf["remote_transport"] = ep.kind
        self._apply_endpoint_ui(ep)
        self._last_sig = (
            "active",
            self.remote.port,
            self.remote.token,
            tuple(self._endpoints),
            self._user_selected_key,
            self.conf.get("remote_transport", "auto"),
        )
        if self._on_selection_changed is not None:
            self._on_selection_changed(self.remote.url_for(ep.ip))

    def refresh(self) -> None:
        """Actualiza estado del servidor, interfaces activas, QR y guía contextual."""
        if self.remote.server is None:
            err = self.remote.error
            sig = ("error", err) if err else ("disabled", self._on_enable is not None)
            if sig == self._last_sig:
                return
            self._last_sig = sig
            self._endpoints = []
            self._user_selected_key = None

            self.transport_box.blockSignals(True)
            try:
                self.transport_box.clear()
                self.transport_box.addItem(self._t("remote_dlg.no_interfaces"), None)
                self.transport_box.setEnabled(False)
            finally:
                self.transport_box.blockSignals(False)

            self.fallback_label.hide()
            self.url_edit.setText("")
            self.copy_url_btn.setEnabled(False)
            self.ufw_row_widget.hide()
            self.ufw_edit.setText("")

            if err:
                self.status_label.setText(self._t("remote_dlg.status_error", err=err))
                self.status_label.setStyleSheet("color: #c62828; font-weight: 600")
                self.enable_btn.hide()
                self.qr_widget.set_text("", self._t("remote_dlg.qr_placeholder_error"))
                self.tips_label.clear()
                self.tips_label.hide()
            else:
                self.status_label.setText(self._t("remote_dlg.status_disabled"))
                self.status_label.setStyleSheet("")
                self.enable_btn.setVisible(self._on_enable is not None)
                self.qr_widget.set_text("", self._t("remote_dlg.qr_placeholder_off"))
                self.tips_label.setText(self._t("remote_dlg.tip_disabled"))
                self.tips_label.show()
            return

        # Evitar reconstruir el combo mientras el usuario tiene el menú abierto.
        if self.transport_box.view().isVisible():
            return

        endpoints = self.remote.endpoints()
        selected = self._choose_endpoint(endpoints)
        selected_key = (selected.kind, selected.ip) if selected is not None else None
        sig = (
            "active",
            self.remote.port,
            self.remote.token,
            tuple(endpoints),
            selected_key,
            self.conf.get("remote_transport", "auto"),
        )
        if sig == self._last_sig:
            return
        self._last_sig = sig
        self._endpoints = list(endpoints)

        self.status_label.setText(self._t("remote_dlg.status_active", port=self.remote.port))
        self.status_label.setStyleSheet("font-weight: 600")
        self.enable_btn.hide()

        self.transport_box.blockSignals(True)
        try:
            self.transport_box.clear()
            if endpoints:
                sel_idx = 0
                for i, ep in enumerate(endpoints):
                    self.transport_box.addItem(_endpoint_label(ep, self._lang), ep)
                    if selected_key == (ep.kind, ep.ip):
                        sel_idx = i
                self.transport_box.setCurrentIndex(sel_idx)
                self.transport_box.setEnabled(True)
            else:
                self.transport_box.addItem(self._t("remote_dlg.no_interfaces"), None)
                self.transport_box.setEnabled(False)
        finally:
            self.transport_box.blockSignals(False)

        self._apply_endpoint_ui(selected)
        if self._on_selection_changed is not None and selected is not None:
            self._on_selection_changed(self.remote.url_for(selected.ip))
