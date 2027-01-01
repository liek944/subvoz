"""Ventana del prompter: franja bajo la cámara (notch) o ventana flotante."""
from __future__ import annotations

import html
import math
import sys
import time
from bisect import bisect_left

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QTextDocument,
    QTextOption,
)
from PySide6.QtWidgets import QMenu, QSizeGrip, QWidget

from .aligner import ScriptWord, tokenize_script, word_index_for_block
from .audio import VoiceMeter
from .config import APP, DEFAULTS, is_hex_color, parse_sections
from .geometry import fit_floating, notch_rect
from .i18n import tr
from .interview import InterviewBeat, InterviewDeck
from .interview_hud import InterviewHud
from .macos import float_above_menu_bar
from .speech import WordTracker

# Intervalos del temporizador (ms): fluido al avanzar, más lento en reposo para
# ahorrar batería.
FPS_MOVING = 16
FPS_VOICE = 50        # quieto, pero la barra de volumen sigue animándose
FPS_IDLE = 250


def rect_tuple(r) -> tuple[int, int, int, int]:
    return (r.x(), r.y(), r.width(), r.height())


def target_screen(conf: dict):
    """Pantalla elegida en Ajustes; si no existe (monitor desconectado), la principal."""
    name = conf.get("screen") or ""
    if name:
        for s in QGuiApplication.screens():
            if s.name() == name:
                return s
    return QGuiApplication.primaryScreen()


class Prompter(QWidget):
    closed = Signal()
    voice_toggled = Signal()
    deck_position_changed = Signal(int, int)
    beat_changed = Signal()

    def __init__(
        self,
        conf: dict,
        text: str,
        voice: VoiceMeter,
        tracker: WordTracker | None = None,
        *,
        deck: InterviewDeck | None = None,
        active_tab: int = 0,
        active_card: int = 0,
    ):
        super().__init__(None)
        self.conf = conf
        self.voice = voice
        self.tracker = tracker
        self.text = text
        self.blanked = False
        self._interview: InterviewHud | None = (
            InterviewHud(conf, deck, active_tab=active_tab, active_card=active_card)
            if deck is not None
            else None
        )
        self.sections = [] if self.interview_mode else parse_sections(text, conf.get("language", "es"))
        self.offset = 0.0
        self._target_offset = 0.0
        self._last_word_idx = -1
        self._following_word = False
        self.words: list[ScriptWord] = []
        self.word_y: list[float] = []
        self.paused = False
        self.hovering = False
        self.countdown_end = 0.0
        self._drag: QPoint | None = None
        self._last = time.monotonic()

        self.setWindowTitle(f"{APP} — prompter")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.grip = QSizeGrip(self)
        self.grip.resize(18, 18)

        self.doc = QTextDocument()
        self.doc.setDocumentMargin(0)
        self.build_doc()
        self.apply_mode()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(FPS_MOVING)
        self.restart()

        # Reubicar si cambia un panel, la resolución o se conecta/desconecta un monitor.
        self._relayout_timer = QTimer(self)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.setInterval(150)
        self._relayout_timer.timeout.connect(self._delayed_apply)
        self._watched_screens: list = []
        self._app_connected = False
        app = QGuiApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._on_screen_added)
            app.screenRemoved.connect(self._on_screen_removed)
            app.primaryScreenChanged.connect(self._on_screen_changed)
            self._app_connected = True
        for s in QGuiApplication.screens():
            self._watch(s)

    @property
    def interview_mode(self) -> bool:
        return self._interview is not None

    @property
    def deck(self) -> InterviewDeck | None:
        return self._interview.deck if self._interview is not None else None

    @property
    def active_beat(self) -> int:
        return self._interview.active_beat if self._interview is not None else 0

    @active_beat.setter
    def active_beat(self, value: int) -> None:
        if self._interview is not None:
            self._interview.active_beat = value

    @property
    def completed_beat(self) -> int:
        return self._interview.completed_beat if self._interview is not None else -1

    @completed_beat.setter
    def completed_beat(self, value: int) -> None:
        if self._interview is not None:
            self._interview.completed_beat = value

    @property
    def _timer_start(self) -> float:
        return self._interview.timer_start if self._interview is not None else 0.0

    @_timer_start.setter
    def _timer_start(self, value: float) -> None:
        if self._interview is not None:
            self._interview.timer_start = value

    def _watch(self, s):
        if s is None or s in self._watched_screens:
            return
        s.geometryChanged.connect(self._on_screen_changed)
        s.availableGeometryChanged.connect(self._on_screen_changed)
        self._watched_screens.append(s)

    def _unwatch(self, s):
        for attr in ("geometryChanged", "availableGeometryChanged"):
            try:
                getattr(s, attr).disconnect(self._on_screen_changed)
            except (RuntimeError, TypeError):
                pass

    def _on_screen_added(self, s):
        self._watch(s)
        self._schedule_apply()

    def _on_screen_removed(self, s):
        if s in self._watched_screens:
            self._watched_screens.remove(s)
            self._unwatch(s)
        self._schedule_apply()

    def _on_screen_changed(self, *_):
        self._schedule_apply()

    def _disconnect_screen_signals(self):
        if self._app_connected:
            self._app_connected = False
            app = QGuiApplication.instance()
            if app is not None:
                for sig, slot in (
                    (app.screenAdded, self._on_screen_added),
                    (app.screenRemoved, self._on_screen_removed),
                    (app.primaryScreenChanged, self._on_screen_changed),
                ):
                    try:
                        sig.disconnect(slot)
                    except (RuntimeError, TypeError):
                        pass
        screens, self._watched_screens = self._watched_screens, []
        for s in screens:
            self._unwatch(s)

    def _schedule_apply(self):
        if not self._relayout_timer.isActive():
            self._relayout_timer.start()

    def _delayed_apply(self):
        if self.isVisible():
            self.remember_geometry()
            self.apply_mode()

    # ---------- documento ----------
    def build_doc(self):
        c = self.conf
        f = QFont()
        f.setPointSize(int(c["font_size"]))
        f.setWeight(QFont.Weight.Medium)
        self.doc.setDefaultFont(f)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WordWrap)
        self.doc.setDefaultTextOption(opt)
        accent = html.escape(c["accent_color"] if is_hex_color(c["accent_color"]) else DEFAULTS["accent_color"])
        text_color = html.escape(c["text_color"] if is_hex_color(c["text_color"]) else DEFAULTS["text_color"])
        if self._interview is not None:
            self.words = []
            self.sections = []
            self.doc.setHtml(self._interview.prepare_doc(accent, text_color, self.tracker))
            self.relayout()
            return
        parts = []
        for line in self.text.splitlines():
            s = line.strip()
            if s.startswith("#"):
                t = html.escape(s.lstrip("#").strip())
                parts.append(f'<p style="color:{accent};font-weight:700;'
                             f'font-size:{int(c["font_size"] * 0.8)}pt;margin-top:14px">{t}</p>')
            elif s:
                parts.append(f'<p style="color:{text_color};margin-bottom:6px">'
                             f'{html.escape(s)}</p>')
            else:
                parts.append('<p style="margin:0">&nbsp;</p>')
        self.words = tokenize_script(self.text)
        self.doc.setHtml("".join(parts))
        self.relayout()

    def text_rect(self) -> QRectF:
        pad_x = 28
        top = 26 if self.conf["mode"] == "notch" else 22
        return QRectF(pad_x, top, max(100, self.width() - 2 * pad_x), max(40, self.height() - top - 14))

    def relayout(self):
        # recordar la posición de lectura relativa a la sección actual
        old_h = self.doc.size().height()
        anchor = None
        if getattr(self, "section_y", None) and self.offset > 0:
            cur = self.current_section()
            if cur >= 0:
                anchor = (cur, self.offset - (self.section_y[cur] - 4))
        self.doc.setTextWidth(self.text_rect().width())
        new_h = self.doc.size().height()
        heading_idx = {idx for _, idx in self.sections}
        self.section_y = []
        block_map = {}
        block = self.doc.begin()
        i = 0
        lay = self.doc.documentLayout()
        while block.isValid():
            top = lay.blockBoundingRect(block).top()
            if i in heading_idx:
                self.section_y.append(top)
            block_map[i] = (block, top)
            block = block.next()
            i += 1
        word_y: list[float] = []
        last_blk = -1
        cursor = 0
        utf16_cursor = 0
        for w in self.words:
            entry = block_map.get(w.block_index)
            if entry is None:
                word_y.append(word_y[-1] if word_y else 0.0)
                continue
            blk, top = entry
            blk_layout = blk.layout()
            blk_text = blk.text()
            if w.block_index != last_blk:
                last_blk = w.block_index
                cursor = 0
                utf16_cursor = 0
            if blk_layout is not None and blk_text:
                # HTML <p> colapsa espacios y QTextLayout indexa en unidades UTF-16.
                pos = blk_text.find(w.raw, cursor)
                if pos >= 0:
                    utf16_pos = utf16_cursor + len(blk_text[cursor:pos].encode("utf-16-le", "surrogatepass")) // 2
                    cursor = pos + len(w.raw)
                    utf16_cursor = utf16_pos + len(w.raw.encode("utf-16-le", "surrogatepass")) // 2
                else:
                    fallback = min(w.char_start, len(blk_text) - 1)
                    utf16_pos = len(blk_text[:fallback].encode("utf-16-le", "surrogatepass")) // 2
                line = blk_layout.lineForTextPosition(utf16_pos)
                word_y.append(top + line.y() if line.isValid() else top)
            else:
                word_y.append(top)
        self.word_y = word_y
        scale = new_h / old_h if old_h > 0 else 1.0
        if anchor and anchor[0] < len(self.section_y):
            self.offset = max(0.0, self.section_y[anchor[0]] - 4 + anchor[1] * scale)
        elif self.offset > 0:
            self.offset *= scale
        if self.using_word_tracking() and self._following_word and self._last_word_idx >= 0:
            self._target_offset = self.target_offset_for_word(self._last_word_idx)
        else:
            self._target_offset = self.offset

    # ---------- modo / geometría ----------
    def apply_mode(self):
        c = self.conf
        scr = target_screen(c)
        if scr is None:
            return
        if c["mode"] == "notch":
            x, y, w, h = notch_rect(rect_tuple(scr.geometry()), rect_tuple(scr.availableGeometry()),
                                    int(c["notch_width_pct"]), int(c["notch_height"]),
                                    int(c["camera_x_pct"]), c["panel_mode"])
            self.grip.hide()
        else:
            avails = [rect_tuple(s.availableGeometry()) for s in QGuiApplication.screens()]
            x, y, w, h = fit_floating(tuple(int(v) for v in c["float_geometry"]), avails,
                                      rect_tuple(scr.availableGeometry()))
            self.grip.show()
        float_above_menu_bar(self)   # macOS: antes de setGeometry, o no deja y=0
        self.setGeometry(x, y, w, h)
        self.relayout()

    def move_camera(self, d: int):
        """Corre el notch a izquierda/derecha para alinearlo con la cámara."""
        if self.conf["mode"] != "notch":
            return
        self.conf["camera_x_pct"] = max(0, min(100, int(self.conf["camera_x_pct"]) + d))
        self.apply_mode()

    def resizeEvent(self, e):
        self.grip.move(self.width() - self.grip.width() - 4, self.height() - self.grip.height() - 4)
        self.relayout()
        super().resizeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if sys.platform == "darwin":
            # Qt recalcula el nivel de la ventana al mostrarla: volver a subirla.
            self.apply_mode()

    def remember_geometry(self):
        if self.conf["mode"] == "floating":
            g = self.geometry()
            self.conf["float_geometry"] = [g.x(), g.y(), g.width(), g.height()]

    # ---------- control ----------
    def reading_anchor(self) -> float:
        return self.text_rect().height() * 0.22

    def using_word_tracking(self) -> bool:
        if self._interview is not None:
            return False
        return (
            bool(self.conf.get("voice"))
            and self.conf.get("voice_mode") == "words"
            and self.voice.stream is not None
            and self.tracker is not None
            and self.tracker.active
        )

    def using_beat_tracking(self) -> bool:
        return self._interview is not None and self._interview.using_beat_tracking(self.voice, self.tracker)

    def target_offset_for_word(self, word_index: int) -> float:
        if not self.word_y or word_index < 0:
            return 0.0
        idx = min(word_index, len(self.word_y) - 1)
        return max(0.0, min(self.max_offset(), self.word_y[idx] - self.reading_anchor()))

    def word_index_for_offset(self, offset: float) -> int:
        if not self.word_y or offset <= 0.0:
            return -1
        idx = bisect_left(self.word_y, offset + self.reading_anchor() - 1e-3)
        return min(idx, len(self.word_y)) - 1

    def sync_to_offset(self, seek_index: int | None = None) -> None:
        idx = self.word_index_for_offset(self.offset) if seek_index is None else seek_index
        self._following_word = False
        self._target_offset = self.offset
        self._last_word_idx = idx
        if self.tracker is not None and self.tracker.active:
            self.tracker.seek(idx)

    def restart(self):
        self.offset = 0.0
        self.paused = False
        if self._interview is not None:
            self.countdown_end = 0.0
            self._target_offset = 0.0
            self._following_word = False
            self._interview.restart(self.tracker)
            self.build_doc()
            self.wake()
            return
        self.countdown_end = time.monotonic() + int(self.conf["countdown"])
        self.sync_to_offset(-1)

    # ---------- puente de entrevista ----------
    def interview_view(self) -> str:
        if self._interview is not None:
            return self._interview.view()
        return "stepper" if self.conf.get("interview_view") == "stepper" else "card"

    def current_card_beats(self) -> tuple[InterviewBeat, ...]:
        return self._interview.cached_beats if self._interview is not None else ()

    def clamp_beat(self) -> None:
        if self._interview is not None:
            self._interview.clamp_beat()

    def answer_target_sec(self) -> int:
        if self._interview is not None:
            return self._interview.target_sec()
        return max(30, min(600, int(self.conf.get("interview_target_sec", 120))))

    def answer_elapsed(self, now: float | None = None) -> float:
        return self._interview.elapsed(now) if self._interview is not None else 0.0

    def answer_timer_zone(self, elapsed: float | None = None) -> str:
        return self._interview.answer_timer_zone(elapsed) if self._interview is not None else "ok"

    def reset_answer_timer(self) -> None:
        if self._interview is not None:
            self._interview.reset_timer()
            self.wake()

    def toggle_interview_view(self) -> None:
        if self._interview is None:
            return
        self._interview.toggle_view()
        self.offset = 0.0
        self._target_offset = 0.0
        self.build_doc()
        self.wake()

    def step_beat(self, step: int) -> None:
        if self._interview is None or not self._interview.step_beat(step, self.tracker):
            return
        self.offset = 0.0
        self._target_offset = 0.0
        self.build_doc()
        self.beat_changed.emit()
        self.wake()

    def toggle_blank(self, blank: bool | None = None):
        self.blanked = (not self.blanked) if blank is None else bool(blank)
        self.wake()

    def set_deck(
        self,
        deck: InterviewDeck,
        *,
        active_tab: int | None = None,
        active_card: int | None = None,
        reset_timer: bool = True,
    ):
        if self._interview is None:
            self._interview = InterviewHud(
                self.conf,
                deck,
                active_tab=deck.active_tab if active_tab is None else active_tab,
                active_card=deck.active_card if active_card is None else active_card,
            )
            if reset_timer:
                self._interview.sync_tracker(self.tracker, reset_aligner=True)
            else:
                self._interview.clamp_beat()
        else:
            self._interview.set_deck(
                deck,
                active_tab=active_tab,
                active_card=active_card,
                reset_timer=reset_timer,
                tracker=self.tracker,
            )
        self.offset = 0.0
        self._target_offset = 0.0
        self.countdown_end = 0.0
        self.build_doc()
        self.wake()

    def _finish_interview_switch(self, changed: bool) -> None:
        if not changed or self._interview is None:
            return
        self.offset = 0.0
        self._target_offset = 0.0
        self.countdown_end = 0.0
        self.build_doc()
        self.deck_position_changed.emit(self._interview.deck.active_tab, self._interview.deck.active_card)
        self.wake()

    def select_tab_card(self, tab_idx: int, card_idx: int):
        if self._interview is not None:
            self._finish_interview_switch(self._interview.select_tab_card(tab_idx, card_idx, self.tracker))

    def select_tab(self, i: int):
        if self._interview is not None:
            self._finish_interview_switch(self._interview.select_tab(i, self.tracker))

    def next_tab(self, step: int):
        if self._interview is not None and self._interview.deck.tabs:
            self.select_tab(self._interview.deck.active_tab + step)

    def select_card(self, i: int):
        if self._interview is not None:
            self._finish_interview_switch(self._interview.select_card(i, self.tracker))

    def jump_deck_card(self, flat_index: int):
        if self._interview is not None:
            self._finish_interview_switch(self._interview.jump_deck_card(flat_index, self.tracker))

    def next_card(self, step: int):
        if self._interview is not None:
            cards = self._interview.deck.cards_for(self._interview.deck.active_tab, self._interview._lang())
            if cards:
                self.select_card(self._interview.deck.active_card + step)

    def toggle_pause(self):
        self.paused = not self.paused

    def toggle_mode(self):
        self.remember_geometry()
        self.conf["mode"] = "floating" if self.conf["mode"] == "notch" else "notch"
        self.apply_mode()

    def jump_section(self, i: int):
        if 0 <= i < len(self.section_y):
            self.offset = max(0.0, min(self.max_offset(), self.section_y[i] - 4))
            block_idx = self.sections[i][1] if i < len(self.sections) else 0
            self.sync_to_offset(word_index_for_block(self.words, block_idx))

    def current_section(self) -> int:
        cur = -1
        for i, y in enumerate(self.section_y):
            if y - 4 <= self.offset + 2:
                cur = i
        return cur

    def next_section(self, step: int):
        cur = self.current_section()
        self.jump_section(max(0, min(len(self.section_y) - 1, cur + step)))

    def change_speed(self, d: int):
        self.conf["speed"] = max(5, min(300, int(self.conf["speed"]) + d))

    def change_font(self, d: int):
        self.conf["font_size"] = max(10, min(90, int(self.conf["font_size"]) + d))
        self.build_doc()

    def max_offset(self) -> float:
        return max(0.0, self.doc.size().height() - self.text_rect().height() * 0.3)

    def handle_remote(self, cmd: str, i: int):
        self.wake()
        if cmd == "hide":
            self.toggle_blank()
            return
        if self._interview is not None:
            self._interview.handle_remote(self, cmd, i)
            return
        if cmd == "toggle":
            self.toggle_pause()
        elif cmd == "next":
            self.next_section(1)
        elif cmd == "prev":
            self.next_section(-1)
        elif cmd == "faster":
            self.change_speed(10)
        elif cmd == "slower":
            self.change_speed(-10)
        elif cmd == "fwd":
            self.offset = min(self.max_offset(), self.offset + self.text_rect().height() * 0.5)
            self.sync_to_offset()
        elif cmd == "back":
            self.offset = max(0.0, self.offset - self.text_rect().height() * 0.5)
            self.sync_to_offset()
        elif cmd == "restart":
            self.restart()
        elif cmd == "section":
            self.jump_section(i)

    def moving(self) -> bool:
        if self._interview is not None:
            return False
        if self.paused or time.monotonic() < self.countdown_end:
            return False
        if self.hovering and self.conf["hover_pause"]:
            return False
        if self.conf["voice"] and self.voice.stream is not None:
            return self.voice.speaking
        return True

    def tick(self):
        now = time.monotonic()
        dt = max(0.0, min(0.1, now - self._last))
        self._last = now
        if self._interview is not None:
            self._following_word = False
            self._target_offset = self.offset
            advanced, voice_active = self._interview.tick_beats(self.voice, self.tracker, blanked=self.blanked)
            if advanced:
                if self._interview.view() == "stepper":
                    self.offset = 0.0
                    self._target_offset = 0.0
                self.build_doc()
                self.beat_changed.emit()
            interval = FPS_VOICE if voice_active else FPS_IDLE
            if self.timer.interval() != interval:
                self.timer.setInterval(interval)
            self.update()
            return
        effective_paused = (
            self.paused
            or now < self.countdown_end
            or (self.hovering and bool(self.conf["hover_pause"]))
            or not bool(self.conf["voice"])
        )
        if self.tracker is not None and self.tracker.active:
            self.tracker.set_paused(effective_paused)

        if self.using_word_tracking():
            if not effective_paused:
                widx = self.tracker.word_index
                if widx != self._last_word_idx and widx >= 0:
                    self._last_word_idx = widx
                    self._following_word = True
                    self._target_offset = self.target_offset_for_word(widx)
                diff = self._target_offset - self.offset
                if abs(diff) <= 0.5:
                    self.offset = self._target_offset
                else:
                    self.offset += diff * min(1.0, 1.0 - math.exp(-8.0 * dt))
            easing = abs(self._target_offset - self.offset) > 0.5
            interval = FPS_MOVING if (not effective_paused and easing) or now < self.countdown_end else FPS_VOICE
        else:
            moving = self.moving()
            if moving:
                self.offset = min(self.max_offset(), self.offset + float(self.conf["speed"]) * dt)
            self._following_word = False
            self._target_offset = self.offset
            if moving or now < self.countdown_end:
                interval = FPS_MOVING
            elif self.conf["voice"] and self.voice.stream is not None:
                interval = FPS_VOICE
            else:
                interval = FPS_IDLE
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        self.update()

    def wake(self):
        """Vuelve a la frecuencia rápida tras una acción del usuario."""
        self._last = time.monotonic()
        self.timer.setInterval(FPS_MOVING)
        self.update()

    # ---------- eventos ----------
    def focusNextPrevChild(self, next_child: bool) -> bool:
        if self._interview is not None:
            self.next_tab(1 if next_child else -1)
            return False
        return super().focusNextPrevChild(next_child)

    def keyPressEvent(self, e):
        self.wake()
        k = e.key()
        K = Qt.Key
        step = 5 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        if k == K.Key_Left:
            self.move_camera(-step)
        elif k == K.Key_Right:
            self.move_camera(step)
        elif k == K.Key_M:
            self.conf["mirror"] = not self.conf["mirror"]
        elif k == K.Key_N:
            self.toggle_mode()
        elif k in (K.Key_Plus, K.Key_Equal):
            self.change_font(2)
        elif k == K.Key_Minus:
            self.change_font(-2)
        elif k == K.Key_Escape:
            self.close()
        elif self._interview is not None:
            if not self._interview.handle_key(self, k, e.modifiers()):
                super().keyPressEvent(e)
        elif k == K.Key_Space:
            self.toggle_pause()
        elif k == K.Key_Up:
            self.change_speed(5)
        elif k == K.Key_Down:
            self.change_speed(-5)
        elif k == K.Key_PageDown:
            self.next_section(1)
        elif k == K.Key_PageUp:
            self.next_section(-1)
        elif k == K.Key_Home:
            self.restart()
        elif k == K.Key_V:
            self.conf["voice"] = not self.conf["voice"]
            if self.tracker is None and self.conf["voice"] and self.voice.stream is None:
                self.voice.start(self.conf["input_device"])
            self.voice_toggled.emit()
            if self.conf["voice"]:
                self.sync_to_offset()
        elif K.Key_1 <= k <= K.Key_9:
            self.jump_section(k - K.Key_1)
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if dy == 0:
            return
        self.wake()
        self.offset = max(0.0, min(self.max_offset(), self.offset - dy * 0.4))
        if self._interview is not None:
            self._target_offset = self.offset
        else:
            self.sync_to_offset()

    def enterEvent(self, e):
        self.wake()
        self.hovering = True
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.wake()
        self.hovering = False
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self.wake()
        if e.button() == Qt.MouseButton.LeftButton:
            self.activateWindow()
            self.setFocus()
            # botón de pausa (esquina superior derecha, solo teleprompter)
            if self._interview is None and self.pause_rect().contains(e.position()):
                self.toggle_pause()
                return
            if self.conf["mode"] == "floating":
                self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def _t(self, key: str, **kw: object) -> str:
        return tr(self.conf.get("language", "es"), key, **kw)

    def contextMenuEvent(self, e):
        m = QMenu(self)
        if self._interview is not None:
            self._interview.populate_context_menu(m, self)
        else:
            m.addAction(self._t("prompter.menu_pause"), self.toggle_pause)
            m.addAction(self._t("prompter.menu_restart"), self.restart)
            if self.sections:
                sm = m.addMenu(self._t("prompter.menu_section"))
                for i, (name, _) in enumerate(self.sections):
                    sm.addAction(f"{i + 1}. {name}", lambda i=i: self.jump_section(i))
        m.addSeparator()
        m.addAction(self._t("prompter.menu_mode"), self.toggle_mode)
        m.addAction(self._t("prompter.menu_mirror"), lambda: self.conf.__setitem__("mirror", not self.conf["mirror"]))
        m.addAction(self._t("prompter.menu_close"), self.close)
        m.exec(e.globalPos())

    def closeEvent(self, e):
        self.remember_geometry()
        self.timer.stop()
        self._relayout_timer.stop()
        self._disconnect_screen_signals()
        self.closed.emit()
        super().closeEvent(e)

    # ---------- dibujo ----------
    def pause_rect(self) -> QRectF:
        return QRectF(self.width() - 34, 6, 26, 18)

    def paintEvent(self, e):
        if self.blanked:
            return
        c = self.conf
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # fondo: en modo notch, esquinas inferiores redondeadas pegado al borde superior
        path = QPainterPath()
        r = 22.0
        if c["mode"] == "notch":
            path.moveTo(0, 0)
            path.lineTo(w, 0)
            path.lineTo(w, h - r)
            path.quadTo(w, h, w - r, h)
            path.lineTo(r, h)
            path.quadTo(0, h, 0, h - r)
            path.closeSubpath()
        else:
            path.addRoundedRect(QRectF(0, 0, w, h), 16, 16)
        bg = QColor(8, 8, 10, int(c["bg_opacity"]))
        p.fillPath(path, bg)

        # haz de voz (teleprompter) o barra de ritmo de respuesta (entrevista)
        if self._interview is not None:
            self._interview.paint_progress_bar(p, path, w)
        elif c["voice"] and self.voice.stream is not None:
            lvl = self.voice.level
            bw = w * (0.08 + 0.84 * lvl)
            col = QColor(c["accent_color"])
            col.setAlpha(230 if self.voice.speaking else 90)
            p.fillRect(QRectF((w - bw) / 2, 0 if c["mode"] == "notch" else 6, bw, 3), col)

        # texto
        tr_rect = self.text_rect()
        p.save()
        p.setClipRect(tr_rect)
        if c["mirror"]:
            p.translate(w, 0)
            p.scale(-1, 1)
            tr2 = QRectF(w - tr_rect.right(), tr_rect.top(), tr_rect.width(), tr_rect.height())
        else:
            tr2 = tr_rect
        p.translate(tr2.left(), tr2.top() - self.offset)
        self.doc.drawContents(p, QRectF(0, self.offset, tr_rect.width(), tr_rect.height()))
        p.restore()

        # degradado inferior para suavizar el corte
        grad_h = min(30.0, tr_rect.height() / 3)
        grad = QLinearGradient(0, tr_rect.bottom() - grad_h, 0, tr_rect.bottom())
        grad.setColorAt(0.0, QColor(8, 8, 10, 0))
        grad.setColorAt(1.0, bg)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, tr_rect.bottom() - grad_h, w, grad_h), grad)
        p.restore()

        # icono de pausa / reproducción (solo teleprompter)
        if self._interview is None:
            pr = self.pause_rect()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 140 if self.hovering else 70))
            if self.paused:
                tri = QPainterPath()
                tri.moveTo(pr.left() + 8, pr.top() + 2)
                tri.lineTo(pr.left() + 20, pr.center().y())
                tri.lineTo(pr.left() + 8, pr.bottom() - 2)
                tri.closeSubpath()
                p.drawPath(tri)
            else:
                p.drawRect(QRectF(pr.left() + 7, pr.top() + 2, 4, pr.height() - 4))
                p.drawRect(QRectF(pr.left() + 15, pr.top() + 2, 4, pr.height() - 4))

        # velocidad / estado pequeño
        p.setPen(QColor(255, 255, 255, 110))
        f = QFont()
        f.setPointSize(8)
        p.setFont(f)
        if self._interview is not None:
            self._interview.paint_status_and_timer(p, w, self.voice, self.tracker)
        else:
            if self.using_word_tracking():
                status = self._t("prompter.status_words")
            else:
                status = f"{int(c['speed'])} px/s"
                if c["voice"]:
                    key = "prompter.status_voice" if self.voice.stream is not None else "prompter.status_no_mic"
                    status += self._t(key)
            if self.hovering and c["hover_pause"]:
                status += self._t("prompter.status_hover")
            p.drawText(QRectF(10, 4, w / 2, 16), Qt.AlignmentFlag.AlignLeft, status)

        # cuenta regresiva
        left = self.countdown_end - time.monotonic()
        if left > 0:
            p.fillPath(path, QColor(8, 8, 10, 200))
            f2 = QFont()
            f2.setPointSize(max(18, int(h * 0.35)))
            f2.setBold(True)
            p.setFont(f2)
            p.setPen(QColor(c["accent_color"]))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, str(math.ceil(left)))
        p.end()
