"""Estado y renderizado HUD del modo Entrevista para la ventana del prompter."""
from __future__ import annotations

import html
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QMenu

from .audio import VoiceMeter
from .config import DEFAULTS, is_hex_color
from .i18n import tr
from .interview import (
    BeatMatcher,
    InterviewBeat,
    InterviewCard,
    InterviewDeck,
    deck_card_at,
    format_duration,
    parse_beat_line,
    timer_zone,
)
from .speech import WordTracker


class InterviewHud:
    """Aísla estado de mazo/puntos/temporizador, HTML y controles del HUD de entrevista."""

    def __init__(self, conf: dict, deck: InterviewDeck, *, active_tab: int = 0, active_card: int = 0):
        self.conf = conf
        self.deck = deck
        self.active_beat = 0
        self.completed_beat = -1
        self.timer_start = time.monotonic()
        self.displayed_pos: tuple[int, int] | None = None
        self.cached_cards: tuple[InterviewCard, ...] = ()
        self.cached_card: InterviewCard | None = None
        self.cached_beats: tuple[InterviewBeat, ...] = ()
        self.deck.active_tab = int(active_tab)
        self.deck.active_card = int(active_card)
        self.refresh_cache()
        self.tracked_beats: tuple[InterviewBeat, ...] | None = self.cached_beats

    def _lang(self) -> str:
        return self.conf.get("language", "es")

    def _t(self, key: str, **kw: object) -> str:
        return tr(self._lang(), key, **kw)

    def refresh_cache(self) -> None:
        if not self.deck.tabs:
            self.cached_cards = ()
            self.cached_card = None
            self.cached_beats = ()
            self.deck.active_tab = 0
            self.deck.active_card = 0
            return
        self.deck.active_tab = max(0, min(len(self.deck.tabs) - 1, int(self.deck.active_tab)))
        cards = self.deck.tabs[self.deck.active_tab].parsed_cards(self._lang())
        self.deck.active_card = max(0, min(len(cards) - 1, int(self.deck.active_card))) if cards else 0
        self.cached_cards = cards
        self.cached_card = cards[self.deck.active_card] if cards else None
        self.cached_beats = self.cached_card.beats if self.cached_card is not None else ()

    def view(self) -> str:
        return "stepper" if self.conf.get("interview_view") == "stepper" else "card"

    def clamp_beat(self) -> None:
        beats = self.cached_beats
        if beats:
            self.active_beat = max(0, min(len(beats) - 1, int(self.active_beat)))
            self.completed_beat = max(-1, min(len(beats) - 1, int(self.completed_beat)))
        else:
            self.active_beat = 0
            self.completed_beat = -1

    def target_sec(self) -> int:
        return max(30, min(600, int(self.conf.get("interview_target_sec", 120))))

    def elapsed(self, now: float | None = None) -> float:
        cur = time.monotonic() if now is None else now
        return max(0.0, cur - self.timer_start)

    def answer_timer_zone(self, elapsed: float | None = None) -> str:
        val = self.elapsed() if elapsed is None else elapsed
        return timer_zone(val, self.target_sec())

    def reset_timer(self) -> None:
        self.timer_start = time.monotonic()

    def using_beat_tracking(self, voice: VoiceMeter, tracker: WordTracker | None) -> bool:
        return (
            bool(self.conf.get("voice"))
            and self.conf.get("voice_mode") == "words"
            and voice.stream is not None
            and tracker is not None
            and tracker.active
        )

    def sync_tracker(self, tracker: WordTracker | None, *, reset_aligner: bool = False) -> None:
        beats = self.cached_beats
        if not reset_aligner and beats == self.tracked_beats:
            return
        self.tracked_beats = beats
        if tracker is not None and tracker.active:
            matcher = BeatMatcher(beats)
            if not reset_aligner and self.completed_beat >= 0:
                matcher.seek(self.completed_beat)
            tracker.set_aligner(matcher)

    def prepare_doc(self, accent: str, text_color: str, tracker: WordTracker | None) -> str:
        self.refresh_cache()
        self.clamp_beat()
        self.displayed_pos = (self.deck.active_tab, self.deck.active_card)
        self.sync_tracker(tracker, reset_aligner=False)
        return self.build_html(accent, text_color)

    def build_html(self, accent: str, text_color: str) -> str:
        fs = int(self.conf["font_size"])
        card = self.cached_card
        if card is None:
            empty = html.escape(self._t("interview.empty_card"))
            return f'<p style="color:#9a9aa6;font-size:{max(10, int(fs * 0.72))}pt">{empty}</p>'
        parts = [
            f'<p style="color:{accent};font-weight:700;font-size:{max(10, int(fs * 0.85))}pt;'
            f'margin-top:2px;margin-bottom:4px">{html.escape(card.title)}</p>'
        ]
        if self.view() == "stepper" and card.beats:
            self.clamp_beat()
            crumbs = []
            for idx, b in enumerate(card.beats):
                tok = html.escape(b.label or str(idx + 1))
                done = idx <= self.completed_beat
                if idx == self.active_beat and done:
                    crumbs.append(f'<span style="color:#5fd38d;font-weight:700">[✓ {tok}]</span>')
                elif idx == self.active_beat:
                    crumbs.append(f'<span style="color:{accent};font-weight:700">[{tok}]</span>')
                elif done:
                    crumbs.append(f'<span style="color:#5fd38d">✓ {tok}</span>')
                elif idx < self.active_beat:
                    crumbs.append(f'<span style="color:#6e6e7a">{tok}</span>')
                else:
                    crumbs.append(f'<span style="color:#a8a8b8">{tok}</span>')
            parts.append(
                f'<p style="font-size:{max(9, int(fs * 0.54))}pt;'
                f'margin-top:0;margin-bottom:8px">{" · ".join(crumbs)}</p>'
            )
            beat = card.beats[self.active_beat]
            check = (
                '<span style="color:#5fd38d;font-weight:700">✓</span> '
                if self.active_beat <= self.completed_beat
                else ""
            )
            if beat.label:
                parts.append(
                    f'<p style="color:{text_color};margin-top:2px;margin-bottom:6px">'
                    f'{check}<span style="color:{accent};font-weight:700">{html.escape(beat.label)}:</span> '
                    f'{html.escape(beat.text)}</p>'
                )
            else:
                parts.append(
                    f'<p style="color:{text_color};margin-top:2px;margin-bottom:6px">'
                    f'{check}{html.escape(beat.text)}</p>'
                )
            return "".join(parts)
        if card.tags:
            tags_txt = "  ".join(f"[{html.escape(tag)}]" for tag in card.tags)
            parts.append(
                f'<p style="color:#a8a8b8;font-size:{max(9, int(fs * 0.52))}pt;'
                f'margin-top:0;margin-bottom:8px">{tags_txt}</p>'
            )
        beat_idx = 0
        for line in card.body_lines:
            s = line.strip()
            if not s:
                parts.append('<p style="margin:0">&nbsp;</p>')
                continue
            beat = parse_beat_line(s)
            if beat is not None:
                done = beat_idx <= self.completed_beat
                beat_idx += 1
                if done:
                    if beat.label:
                        parts.append(
                            f'<p style="color:#8e8e9c;margin-top:2px;margin-bottom:6px">'
                            f'<span style="color:#5fd38d;font-weight:700">✓ {html.escape(beat.label)}:</span> '
                            f'{html.escape(beat.text)}</p>'
                        )
                    else:
                        parts.append(
                            f'<p style="color:#8e8e9c;margin-top:2px;margin-bottom:6px">'
                            f'<span style="color:#5fd38d;font-weight:700">✓</span> '
                            f'{html.escape(beat.text)}</p>'
                        )
                elif beat.label:
                    parts.append(
                        f'<p style="color:{text_color};margin-top:2px;margin-bottom:6px">'
                        f'<span style="color:{accent};font-weight:700">{html.escape(beat.label)}:</span> '
                        f'{html.escape(beat.text)}</p>'
                    )
                else:
                    parts.append(f'<p style="color:{text_color};margin-top:2px;margin-bottom:6px">{html.escape(s)}</p>')
            else:
                parts.append(f'<p style="color:{text_color};margin-top:2px;margin-bottom:6px">{html.escape(s)}</p>')
        return "".join(parts)

    def restart(self, tracker: WordTracker | None) -> None:
        self.active_beat = 0
        self.completed_beat = -1
        self.timer_start = time.monotonic()
        self.sync_tracker(tracker, reset_aligner=True)

    def toggle_view(self) -> None:
        self.conf["interview_view"] = "card" if self.view() == "stepper" else "stepper"
        self.clamp_beat()

    def step_beat(self, step: int, tracker: WordTracker | None) -> bool:
        beats = self.cached_beats
        if not beats:
            return False
        old_beat = self.active_beat
        new_beat = max(0, min(len(beats) - 1, self.active_beat + int(step)))
        self.active_beat = new_beat
        if new_beat != old_beat or step < 0:
            self.completed_beat = new_beat - 1
            if tracker is not None and tracker.active:
                tracker.seek(self.completed_beat)
        return True

    def set_deck(
        self,
        deck: InterviewDeck,
        *,
        active_tab: int | None = None,
        active_card: int | None = None,
        reset_timer: bool = True,
        tracker: WordTracker | None = None,
    ) -> None:
        self.deck = deck
        if active_tab is not None:
            self.deck.active_tab = int(active_tab)
        if active_card is not None:
            self.deck.active_card = int(active_card)
        self.refresh_cache()
        if reset_timer:
            self.active_beat = 0
            self.completed_beat = -1
            self.timer_start = time.monotonic()
            self.sync_tracker(tracker, reset_aligner=True)
        else:
            self.clamp_beat()

    def select_tab_card(self, tab_idx: int, card_idx: int, tracker: WordTracker | None) -> bool:
        if not self.deck.tabs:
            return False
        clamped_tab = max(0, min(len(self.deck.tabs) - 1, int(tab_idx)))
        cards = self.deck.tabs[clamped_tab].parsed_cards(self._lang())
        clamped_card = max(0, min(len(cards) - 1, int(card_idx))) if cards else 0
        self.deck.active_tab = clamped_tab
        self.deck.active_card = clamped_card
        if self.displayed_pos == (clamped_tab, clamped_card):
            return False
        self.cached_cards = cards
        self.cached_card = cards[clamped_card] if cards else None
        self.cached_beats = self.cached_card.beats if self.cached_card is not None else ()
        self.active_beat = 0
        self.completed_beat = -1
        self.timer_start = time.monotonic()
        self.sync_tracker(tracker, reset_aligner=True)
        return True

    def select_tab(self, i: int, tracker: WordTracker | None) -> bool:
        if not (0 <= int(i) < len(self.deck.tabs)):
            return False
        return self.select_tab_card(int(i), 0, tracker)

    def select_card(self, i: int, tracker: WordTracker | None) -> bool:
        cards = self.deck.cards_for(self.deck.active_tab, self._lang())
        idx = int(i)
        if not (0 <= idx < len(cards)):
            return False
        return self.select_tab_card(self.deck.active_tab, idx, tracker)

    def jump_deck_card(self, flat_index: int, tracker: WordTracker | None) -> bool:
        pos = deck_card_at(self.deck, int(flat_index), self._lang())
        if pos is None:
            return False
        return self.select_tab_card(pos[0], pos[1], tracker)

    def tick_beats(self, voice: VoiceMeter, tracker: WordTracker | None, *, blanked: bool) -> tuple[bool, bool]:
        beats = self.cached_beats
        effective_paused = (
            not bool(self.conf.get("voice"))
            or self.conf.get("voice_mode") != "words"
            or blanked
            or not beats
        )
        if tracker is not None and tracker.active:
            tracker.set_paused(effective_paused)
        tracking = self.using_beat_tracking(voice, tracker)
        advanced = False
        if tracking and not effective_paused:
            bidx = min(tracker.word_index, len(beats) - 1)
            if bidx > self.completed_beat:
                self.completed_beat = bidx
                self.active_beat = min(bidx + 1, len(beats) - 1)
                advanced = True
        return advanced, tracking and not effective_paused

    def handle_remote(self, prompter, cmd: str, i: int) -> None:
        if cmd == "tab":
            prompter.select_tab(i)
        elif cmd == "card":
            prompter.select_card(i)
        elif cmd == "card_jump":
            prompter.jump_deck_card(i)
        elif cmd == "beat_next":
            prompter.step_beat(1)
        elif cmd == "beat_prev":
            prompter.step_beat(-1)
        elif cmd == "timer_reset":
            prompter.reset_answer_timer()
        elif cmd == "next":
            prompter.next_card(1)
        elif cmd == "prev":
            prompter.next_card(-1)
        elif cmd == "fwd":
            prompter.offset = min(prompter.max_offset(), prompter.offset + prompter.text_rect().height() * 0.5)
            prompter._target_offset = prompter.offset
        elif cmd == "back":
            prompter.offset = max(0.0, prompter.offset - prompter.text_rect().height() * 0.5)
            prompter._target_offset = prompter.offset
        elif cmd == "restart":
            prompter.restart()
        elif cmd == "toggle":
            prompter.toggle_blank()

    def handle_key(self, prompter, k, modifiers) -> bool:
        K = Qt.Key
        if k == K.Key_BracketLeft:
            prompter.next_tab(-1)
        elif k == K.Key_BracketRight:
            prompter.next_tab(1)
        elif k == K.Key_PageUp:
            prompter.next_card(-1)
        elif k == K.Key_PageDown:
            prompter.next_card(1)
        elif K.Key_1 <= k <= K.Key_9:
            prompter.select_card(k - K.Key_1)
        elif k == K.Key_H:
            prompter.toggle_blank()
        elif k == K.Key_S:
            prompter.toggle_interview_view()
        elif k == K.Key_Space:
            prompter.step_beat(-1 if modifiers & Qt.KeyboardModifier.ShiftModifier else 1)
        elif k == K.Key_Backspace:
            prompter.step_beat(-1)
        elif k == K.Key_T:
            prompter.reset_answer_timer()
        elif k == K.Key_V:
            prompter.conf["voice"] = not prompter.conf["voice"]
            prompter.voice_toggled.emit()
        elif k == K.Key_Home:
            prompter.restart()
        elif k == K.Key_Up:
            prompter.offset = max(0.0, prompter.offset - 40.0)
            prompter._target_offset = prompter.offset
        elif k == K.Key_Down:
            prompter.offset = min(prompter.max_offset(), prompter.offset + 40.0)
            prompter._target_offset = prompter.offset
        else:
            return False
        return True

    def populate_context_menu(self, menu: QMenu, prompter) -> None:
        menu.addAction(self._t("prompter.menu_hide"), prompter.toggle_blank)
        menu.addAction(self._t("prompter.menu_view"), prompter.toggle_interview_view)
        if self.cached_beats:
            menu.addAction(self._t("prompter.menu_beat_next"), lambda: prompter.step_beat(1))
            menu.addAction(self._t("prompter.menu_beat_prev"), lambda: prompter.step_beat(-1))
        menu.addAction(self._t("prompter.menu_timer_reset"), prompter.reset_answer_timer)
        if self.deck.tabs:
            tm = menu.addMenu(self._t("prompter.menu_tab"))
            for i, tab in enumerate(self.deck.tabs):
                tm.addAction(f"{i + 1}. {tab.title}", lambda i=i: prompter.select_tab(i))
        cards = self.deck.cards_for(self.deck.active_tab, self._lang())
        if cards:
            cm = menu.addMenu(self._t("prompter.menu_card"))
            for i, card in enumerate(cards):
                cm.addAction(f"{i + 1}. {card.title}", lambda i=i: prompter.select_card(i))

    def paint_progress_bar(self, p: QPainter, path: QPainterPath, w: int) -> None:
        elapsed = self.elapsed()
        target = self.target_sec()
        zone = self.answer_timer_zone(elapsed)
        frac = min(1.0, elapsed / float(target)) if target > 0 else 0.0
        if zone == "over":
            bar_col = QColor("#ff5555")
            bar_col.setAlpha(240)
        elif zone == "warn":
            bar_col = QColor("#ffb347")
            bar_col.setAlpha(220)
        else:
            acc = self.conf["accent_color"] if is_hex_color(self.conf["accent_color"]) else DEFAULTS["accent_color"]
            bar_col = QColor(acc)
            bar_col.setAlpha(140)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0 if self.conf["mode"] == "notch" else 6, w * frac, 3), bar_col)
        p.restore()

    def paint_status_and_timer(self, p: QPainter, w: int, voice: VoiceMeter, tracker: WordTracker | None) -> None:
        tab = self.deck.current_tab()
        tab_title = tab.title if tab is not None else ""
        cards = self.cached_cards
        beats = self.cached_beats
        if cards:
            if self.view() == "stepper" and beats:
                status = self._t(
                    "prompter.status_interview_stepper",
                    tab=tab_title,
                    card=self.deck.active_card + 1,
                    total=len(cards),
                    beat=min(self.active_beat, len(beats) - 1) + 1,
                    beats=len(beats),
                )
            else:
                status = self._t(
                    "prompter.status_interview",
                    tab=tab_title,
                    card=self.deck.active_card + 1,
                    total=len(cards),
                )
        else:
            status = self._t("prompter.status_interview_empty", tab=tab_title)
        if self.using_beat_tracking(voice, tracker):
            if beats:
                done = max(0, min(len(beats), self.completed_beat + 1))
                status += self._t("prompter.status_beats_voice", done=done, total=len(beats))
            else:
                status += self._t("prompter.status_voice")
        p.drawText(QRectF(10, 4, w * 0.65, 16), Qt.AlignmentFlag.AlignLeft, status)

        elapsed = self.elapsed()
        target = self.target_sec()
        zone = self.answer_timer_zone(elapsed)
        if zone == "over":
            timer_col = QColor("#ff5555")
            timer_col.setAlpha(245)
        elif zone == "warn":
            timer_col = QColor("#ffb347")
            timer_col.setAlpha(235)
        else:
            timer_col = QColor(255, 255, 255, 130)
        p.setPen(timer_col)
        timer_txt = f"{format_duration(elapsed)} / {format_duration(target)}"
        p.drawText(QRectF(w * 0.5, 4, w * 0.5 - 12, 16), Qt.AlignmentFlag.AlignRight, timer_txt)
