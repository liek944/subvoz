"""Modelo de mazos, tarjetas STAR y persistencia para el modo Entrevista (sin Qt)."""
from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .aligner import consumed_prefix, normalize_word, word_similarity
from .config import atomic_write_private, interview_deck_file, is_finite_number, migrate_legacy_config
from .i18n import tr

DECK_VERSION = 1

_HEADING_TAGS_RE = re.compile(r"\[([^\[\]]+)\]\s*$")
_BULLET_RE = re.compile(r"^[-*•]\s+(.*)$")
_BEAT_TOKEN_RE = re.compile(r"[^\s\-–—]+")
_ANCHOR_SIM = 0.75
_STOPWORDS: frozenset[str] = frozenset({
    "that", "this", "with", "from", "have", "were", "been", "will", "would",
    "could", "should", "they", "them", "their", "there", "then", "than",
    "when", "what", "which", "where", "while", "into", "over", "under",
    "about", "after", "before", "also", "just", "more", "most", "some",
    "such", "very", "only", "your", "because", "through",
    "para", "como", "pero", "este", "esta", "estos", "estas", "todo", "toda",
    "todos", "todas", "unos", "unas", "sobre", "entre", "desde", "hasta",
    "cuando", "donde", "quien", "cual", "porque", "aunque", "tambien", "solo",
    "cada", "otro", "otra", "otros", "otras", "algo", "nada", "tiene",
    "tienen", "hacer", "hizo", "estaba", "fueron",
})
_STAR_LINE_RE = re.compile(
    r"^(?:[-*•]\s+)?\*{0,2}"
    r"(s|situation|situaci[oó]n|t|task|tarea|a|action|acci[oó]n|r|result|resultado)"
    r"\*{0,2}\s*:\s*\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)

_STAR_CANONICAL: dict[str, str] = {
    "s": "S",
    "situation": "S",
    "situacion": "S",
    "situación": "S",
    "t": "T",
    "task": "T",
    "tarea": "T",
    "a": "A",
    "action": "A",
    "accion": "A",
    "acción": "A",
    "r": "R",
    "result": "R",
    "resultado": "R",
}


@dataclass(frozen=True)
class InterviewBeat:
    label: str
    text: str


@dataclass(frozen=True)
class InterviewCard:
    title: str
    tags: tuple[str, ...]
    body_lines: tuple[str, ...]
    beats: tuple[InterviewBeat, ...]
    line_index: int


@dataclass(frozen=True)
class TagMatch:
    tab_index: int
    card_index: int
    tab_title: str
    card_title: str
    tags: tuple[str, ...]
    line_index: int = 0


@dataclass
class InterviewTab:
    title: str
    content: str = ""
    _cache_key: tuple[str, str] | None = field(default=None, init=False, repr=False, compare=False)
    _cache_cards: tuple[InterviewCard, ...] = field(default=(), init=False, repr=False, compare=False)

    def parsed_cards(self, lang: str = "es") -> tuple[InterviewCard, ...]:
        key = (self.content, lang)
        if self._cache_key != key:
            self._cache_cards = tuple(parse_cards(self.content, lang))
            self._cache_key = key
        return self._cache_cards


@dataclass
class InterviewDeck:
    tabs: list[InterviewTab] = field(default_factory=list)
    active_tab: int = 0
    active_card: int = 0

    def clamp(self, lang: str = "es") -> InterviewDeck:
        if not self.tabs:
            self.active_tab = 0
            self.active_card = 0
            return self
        self.active_tab = max(0, min(len(self.tabs) - 1, int(self.active_tab)))
        cards = self.tabs[self.active_tab].parsed_cards(lang)
        self.active_card = max(0, min(len(cards) - 1, int(self.active_card))) if cards else 0
        return self

    def cards_for(self, tab_index: int, lang: str = "es") -> list[InterviewCard]:
        if not (0 <= tab_index < len(self.tabs)):
            return []
        return list(self.tabs[tab_index].parsed_cards(lang))

    def current_tab(self) -> InterviewTab | None:
        if not self.tabs:
            return None
        idx = max(0, min(len(self.tabs) - 1, int(self.active_tab)))
        return self.tabs[idx]

    def current_card(self, lang: str = "es") -> InterviewCard | None:
        if not (0 <= self.active_tab < len(self.tabs)):
            return None
        cards = self.tabs[self.active_tab].parsed_cards(lang)
        if not cards:
            return None
        idx = max(0, min(len(cards) - 1, int(self.active_card)))
        return cards[idx]

    def total_cards(self, lang: str = "es") -> int:
        return sum(len(tab.parsed_cards(lang)) for tab in self.tabs)


def parse_star_line(line: str) -> tuple[str, str] | None:
    """Detecta prefijos STAR (S:/T:/A:/R: y variantes ES/EN) y devuelve (letra, texto)."""
    m = _STAR_LINE_RE.match(line.strip())
    if not m:
        return None
    label = _STAR_CANONICAL.get(m.group(1).lower())
    if not label:
        return None
    return (label, m.group(2).strip())


def normalize_tags(raw: str | list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """Normaliza etiquetas a minúsculas únicas preservando el orden."""
    parts = re.split(r"[,;]", raw) if isinstance(raw, str) else raw
    tags: list[str] = []
    seen: set[str] = set()
    for part in parts:
        tag = str(part).replace("[", "").replace("]", "").strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tuple(tags)


def _parse_heading(raw: str, card_num: int, lang: str) -> tuple[str, tuple[str, ...]]:
    text = raw.lstrip("#").strip()
    tags: tuple[str, ...] = ()
    m = _HEADING_TAGS_RE.search(text)
    if m:
        text = text[:m.start()].strip()
        tags = normalize_tags(m.group(1))
    title = text or tr(lang, "interview.card_default", n=card_num)
    return title, tags


def _trim_blank_edges(lines: list[str]) -> tuple[str, ...]:
    start = 0
    end = len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return tuple(lines[start:end])


def parse_beat_line(line: str) -> InterviewBeat | None:
    """Detecta una línea de punto (STAR o viñeta) y devuelve `InterviewBeat`."""
    s = line.strip()
    if not s:
        return None
    star = parse_star_line(s)
    if star is not None:
        return InterviewBeat(label=star[0], text=star[1])
    bm = _BULLET_RE.match(s)
    if bm:
        txt = bm.group(1).strip()
        if txt:
            return InterviewBeat(label="", text=txt)
    return None


def _extract_beats(body_lines: tuple[str, ...]) -> tuple[InterviewBeat, ...]:
    beats: list[InterviewBeat] = []
    for line in body_lines:
        beat = parse_beat_line(line)
        if beat is not None:
            beats.append(beat)
    return tuple(beats)


def beat_anchors(text: str) -> tuple[str, ...]:
    """Extrae términos ancla normalizados de un punto para seguimiento por voz."""
    tokens = [norm for m in _BEAT_TOKEN_RE.finditer(text) if (norm := normalize_word(m.group(0)))]
    anchors: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        has_digit = any(ch.isdigit() for ch in tok)
        if ((len(tok) >= 4 and tok not in _STOPWORDS) or (has_digit and len(tok) >= 2)) and tok not in seen:
            seen.add(tok)
            anchors.append(tok)
    if anchors:
        return tuple(anchors)
    for tok in tokens:
        if len(tok) >= 2 and tok not in seen:
            seen.add(tok)
            anchors.append(tok)
    if anchors:
        return tuple(anchors)
    return tuple(dict.fromkeys(tokens))


def _anchor_matches(spoken: str, anchor: str) -> bool:
    if spoken == anchor:
        return True
    if len(anchor) <= 3 or any(ch.isdigit() for ch in anchor):
        return False
    if word_similarity(spoken, anchor) >= _ANCHOR_SIM:
        return True
    return min(len(spoken), len(anchor)) >= 5 and spoken[:5] == anchor[:5] and abs(len(spoken) - len(anchor)) <= 4


class BeatMatcher:
    """Alineador monótono de puntos de tarjeta tolerante a paráfrasis (sin Qt)."""

    def __init__(self, beats: Sequence[InterviewBeat], lookahead: int = 4) -> None:
        self.beats = tuple(beats)
        self.anchors: tuple[tuple[str, ...], ...] = tuple(beat_anchors(b.text) for b in self.beats)
        self.lookahead = max(1, int(lookahead))
        self.cursor = -1
        self._utt_tokens: list[str] = []
        self._utt_consumed = 0
        self._hits: list[set[int]] = [set() for _ in self.beats]

    def _needed_hits(self, idx: int) -> int | None:
        n = len(self.anchors[idx])
        if n == 0:
            return None
        if idx == self.cursor + 1:
            return 1 if n == 1 else 2
        if n < 2:
            return None
        return max(2, min(3, n))

    def feed_partial(self, text: str) -> int | None:
        """Procesa un parcial acumulado del ASR y devuelve el nuevo cursor si cubrió algún punto."""
        tokens = [norm for m in _BEAT_TOKEN_RE.finditer(text) if (norm := normalize_word(m.group(0)))]
        prev = self._utt_tokens
        common = 0
        limit = min(len(prev), len(tokens))
        while common < limit and prev[common] == tokens[common]:
            common += 1
        self._utt_consumed = consumed_prefix(prev, self._utt_consumed, tokens)
        self._utt_tokens = tokens

        if not self.beats or self.cursor >= len(self.beats) - 1:
            return None

        start = max(common, self._utt_consumed)
        start_cursor = self.cursor
        for pos in range(start, len(tokens)):
            tok = tokens[pos]
            if self.cursor >= len(self.beats) - 1:
                break
            upper = min(len(self.beats), self.cursor + 1 + self.lookahead)
            for idx in range(self.cursor + 1, upper):
                hits = self._hits[idx]
                for ai, anchor in enumerate(self.anchors[idx]):
                    if ai not in hits and _anchor_matches(tok, anchor):
                        hits.add(ai)
                        break
                needed = self._needed_hits(idx)
                if needed is not None and len(hits) >= needed:
                    self.cursor = idx
                    self._utt_consumed = pos + 1
                    for h in self._hits:
                        h.clear()
                    break
        return self.cursor if self.cursor != start_cursor else None

    def reset_utterance(self) -> None:
        """Limpia el prefijo de la locución y aciertos de salto, preservando el punto siguiente."""
        self._utt_tokens = []
        self._utt_consumed = 0
        next_idx = self.cursor + 1
        for idx, hits in enumerate(self._hits):
            if idx != next_idx:
                hits.clear()

    def commit_endpoint(self, text: str) -> int | None:
        """Evalúa el texto final de una locución y limpia el prefijo de frase."""
        result = self.feed_partial(text)
        self.reset_utterance()
        return result

    def seek(self, beat_index: int) -> None:
        """Ajusta manualmente el último punto cubierto ([-1, len-1]) y limpia aciertos pendientes."""
        self.cursor = max(-1, min(len(self.beats) - 1, int(beat_index)))
        self._utt_tokens = []
        self._utt_consumed = 0
        for h in self._hits:
            h.clear()


def parse_cards(content: str, lang: str = "es") -> list[InterviewCard]:
    """Divide una pestaña Markdown en tarjetas aisladas usando líneas `#`."""
    cards: list[InterviewCard] = []
    cur_title: str | None = None
    cur_tags: tuple[str, ...] = ()
    cur_line = 0
    cur_body: list[str] = []

    def flush() -> None:
        if cur_title is None:
            return
        trimmed = _trim_blank_edges(cur_body)
        cards.append(
            InterviewCard(
                title=cur_title,
                tags=cur_tags,
                body_lines=trimmed,
                beats=_extract_beats(trimmed),
                line_index=cur_line,
            )
        )

    for idx, line in enumerate(content.splitlines()):
        stripped = line.strip()
        if stripped.startswith("#"):
            flush()
            cur_title, cur_tags = _parse_heading(stripped, len(cards) + 1, lang)
            cur_line = idx
            cur_body = []
        else:
            if cur_title is None:
                if not stripped:
                    continue
                cur_title = tr(lang, "interview.card_default", n=1)
                cur_tags = ()
                cur_line = idx
            cur_body.append(stripped)
    flush()
    return cards


_SAMPLE_TABS_ES: tuple[tuple[str, str], ...] = (
    (
        "Presentación",
        """# Sobre mí [intro, perfil]
- 6+ años construyendo productos backend y de escritorio en Python y Linux.
- Enfoque en fiabilidad, baja latencia y experiencia de usuario clara.
- Último proyecto: reduje incidentes en producción en un 40 % automatizando despliegues.

# Por qué este puesto [motivación, empresa]
- Me atrae el reto técnico del producto y su foco en ingeniería pragmática.
- Quiero aportar experiencia en arquitectura escalable y mentoría de equipo.
""",
    ),
    (
        "Historias STAR",
        """# Desacuerdo técnico con Producto [conflicto, liderazgo]
S: Producto pidió lanzar una integración en 1 semana sin pruebas de carga.
T: Acordar un alcance seguro sin frenar la fecha comprometida con el cliente.
A: Propuse un MVP detrás de feature flag, medí cuellos de botella en staging y alineé riesgos con datos.
R: Lanzamos a tiempo con 0 caídas y la fase 2 llegó 10 días después con +28 % adopción.

# Incidente crítico en producción [crisis, ownership]
S: Un pico de tráfico triplicó la latencia de pagos el viernes por la tarde.
T: Restaurar el servicio en menos de 15 min y evitar que se repitiera.
A: Activé circuit breaker, aislé la consulta sin índice y desplegué el parche con métricas en vivo.
R: Recuperación en 9 min, p95 bajó de 1.8 s a 190 ms y añadimos alertas preventivas.
""",
    ),
    (
        "Técnico",
        """# Diseño de sistemas [arquitectura, tradeoffs]
- Aclarar requisitos: tráfico estimado, consistencia vs disponibilidad, SLA.
- Empezar simple: API + caché + cola asíncrona + observabilidad.
- Explicar cuellos de botella y plan de migración incremental.

# Depuración compleja [debugging, fiabilidad]
- Reproducir primero con datos mínimos y medir antes de tocar código.
- Aislar causa raíz vs síntoma; cerrar siempre con test de regresión.
""",
    ),
    (
        "Preguntas",
        """# Para el Hiring Manager [equipo, roadmap]
- ¿Cómo se ve el éxito en los primeros 90 días en este rol?
- ¿Cuál es el mayor reto técnico del equipo este semestre?

# Para ingeniería [cultura, proceso]
- ¿Cómo equilibran deuda técnica y entregas de producto?
- ¿Cómo manejan guardias, postmortems y revisiones de diseño?
""",
    ),
)

_SAMPLE_TABS_EN: tuple[tuple[str, str], ...] = (
    (
        "Intro",
        """# About Me [intro, background]
- 6+ years building reliable Python, backend, and Linux desktop products.
- Focus on clean architecture, observability, and calm execution under pressure.
- Recent highlight: cut production incidents by 40% via automated release gates.

# Why This Role [motivation, company]
- Drawn to the product's technical depth and pragmatic engineering culture.
- Excited to contribute systems ownership and mentor teammates as the team scales.
""",
    ),
    (
        "STAR Stories",
        """# Scope Disagreement with PM [conflict, leadership]
S: Product wanted a partner integration shipped in 1 week without load testing.
T: Deliver on the customer commitment without risking checkout reliability.
A: Proposed a feature-flagged MVP, ran staging load probes, and shared concrete latency data.
R: Shipped on time with zero downtime; phase 2 followed 10 days later with +28% adoption.

# High-Severity Production Incident [deadline, ownership]
S: A traffic spike tripled payment latency on a Friday afternoon.
T: Restore service within 15 minutes and prevent recurrence.
A: Enabled circuit breakers, isolated an unindexed query, and rolled out a verified hotfix.
R: Recovered in 9 minutes, cut p95 from 1.8 s to 190 ms, and added regression alerts.
""",
    ),
    (
        "Tech & Role",
        """# System Design Checklist [system-design, tradeoffs]
- Clarify scope first: QPS, read/write ratio, consistency vs availability, latency SLA.
- Start simple: stateless API, cache, bounded queue, metrics & tracing.
- Call out failure modes, bottlenecks, and zero-downtime rollout.

# Debugging Approach [debugging, reliability]
- Reproduce minimally and inspect telemetry before changing code.
- Separate root cause from symptoms; lock in a regression test.
""",
    ),
    (
        "Questions to Ask",
        """# For the Hiring Manager [team, roadmap]
- What does a strong first 90 days look like in this role?
- What is the hardest technical bottleneck the team faces this half?

# For Engineering Peers [culture, engineering]
- How does the team balance product velocity with technical debt?
- How do design reviews and incident postmortems work in practice?
""",
    ),
)


def sample_deck(lang: str = "es") -> InterviewDeck:
    rows = _SAMPLE_TABS_EN if lang == "en" else _SAMPLE_TABS_ES
    return InterviewDeck(
        tabs=[InterviewTab(title=title, content=content) for title, content in rows],
        active_tab=0,
        active_card=0,
    )


def is_sample_deck(deck: InterviewDeck, lang: str) -> bool:
    """Devuelve True si el mazo coincide exactamente con el mazo de ejemplo de `lang`."""
    ref = sample_deck(lang)
    if len(deck.tabs) != len(ref.tabs):
        return False
    return all(
        a.title.strip() == b.title.strip() and a.content.strip() == b.content.strip()
        for a, b in zip(deck.tabs, ref.tabs, strict=True)
    )


def deck_to_dict(deck: InterviewDeck) -> dict:
    return {
        "version": DECK_VERSION,
        "active_tab": int(deck.active_tab),
        "active_card": int(deck.active_card),
        "tabs": [{"title": t.title, "content": t.content} for t in deck.tabs],
    }


def sanitize_deck(raw: object, lang: str = "es") -> InterviewDeck:
    """Valida datos cargados de disco y cae al mazo de ejemplo si no hay pestañas válidas."""
    if not isinstance(raw, dict):
        return sample_deck(lang)
    raw_tabs = raw.get("tabs")
    if not isinstance(raw_tabs, list):
        return sample_deck(lang)

    tabs: list[InterviewTab] = []
    for entry in raw_tabs:
        if not isinstance(entry, dict):
            continue
        raw_title = entry.get("title")
        raw_content = entry.get("content")
        title = raw_title.strip() if isinstance(raw_title, str) else ""
        if not title:
            title = tr(lang, "interview.tab_default", n=len(tabs) + 1)
        content = raw_content if isinstance(raw_content, str) else ""
        tabs.append(InterviewTab(title=title, content=content))

    if not tabs:
        return sample_deck(lang)

    raw_tab = raw.get("active_tab", 0)
    raw_card = raw.get("active_card", 0)
    active_tab = int(raw_tab) if is_finite_number(raw_tab) else 0
    active_card = int(raw_card) if is_finite_number(raw_card) else 0
    return InterviewDeck(tabs=tabs, active_tab=active_tab, active_card=active_card).clamp(lang)


def load_deck(lang: str = "es") -> InterviewDeck:
    migrate_legacy_config()
    try:
        raw = json.loads(interview_deck_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return sample_deck(lang)
    return sanitize_deck(raw, lang)


def save_deck(deck: InterviewDeck, path: Path | None = None) -> None:
    """Guarda el mazo de forma atómica con permisos 0600."""
    target = path or interview_deck_file()
    atomic_write_private(target, json.dumps(deck_to_dict(deck), indent=2, ensure_ascii=False))


def format_star_card(
    title: str,
    tags: str | list[str] | tuple[str, ...] = (),
    *,
    situation: str = "",
    task: str = "",
    action: str = "",
    result: str = "",
    lang: str = "es",
) -> str:
    """Construye una tarjeta STAR en Markdown lista para insertar en una pestaña."""
    clean_title = title.strip() or tr(lang, "interview.star_default_title")
    clean_tags = normalize_tags(tags)
    heading = f"# {clean_title} [{', '.join(clean_tags)}]" if clean_tags else f"# {clean_title}"
    s_txt = situation.strip() or tr(lang, "interview.star_ph_s")
    t_txt = task.strip() or tr(lang, "interview.star_ph_t")
    a_txt = action.strip() or tr(lang, "interview.star_ph_a")
    r_txt = result.strip() or tr(lang, "interview.star_ph_r")
    return f"{heading}\nS: {s_txt}\nT: {t_txt}\nA: {a_txt}\nR: {r_txt}"


def append_card_markdown(existing: str, card_md: str) -> str:
    """Anexa una tarjeta Markdown al contenido de una pestaña con separación limpia."""
    body = card_md.strip()
    if not existing.strip():
        return f"{body}\n"
    return f"{existing.rstrip()}\n\n{body}\n"


def all_deck_cards(deck: InterviewDeck, lang: str = "es") -> list[TagMatch]:
    """Lista ordenada de todas las tarjetas del mazo a través de todas las pestañas."""
    out: list[TagMatch] = []
    for ti, tab in enumerate(deck.tabs):
        for ci, card in enumerate(tab.parsed_cards(lang)):
            out.append(
                TagMatch(
                    tab_index=ti,
                    card_index=ci,
                    tab_title=tab.title,
                    card_title=card.title,
                    tags=card.tags,
                    line_index=card.line_index,
                )
            )
    return out


def deck_tag_index(deck: InterviewDeck, lang: str = "es") -> dict[str, list[TagMatch]]:
    """Índice ordenado de competencias (etiqueta -> tarjetas coincidentes en todo el mazo)."""
    buckets: dict[str, list[TagMatch]] = {}
    for match in all_deck_cards(deck, lang):
        for tag in match.tags:
            buckets.setdefault(tag, []).append(match)
    return dict(sorted(buckets.items()))


def deck_card_at(deck: InterviewDeck, flat_index: int, lang: str = "es") -> tuple[int, int] | None:
    """Convierte un índice plano del mazo en `(tab_index, card_index)`."""
    if flat_index < 0:
        return None
    matches = all_deck_cards(deck, lang)
    if flat_index >= len(matches):
        return None
    m = matches[flat_index]
    return (m.tab_index, m.card_index)


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"


def timer_zone(elapsed: float, target: int) -> str:
    """Devuelve 'ok' (<75 %), 'warn' (75–99 %) u 'over' (>=100 %)."""
    if target <= 0:
        return "ok"
    ratio = max(0.0, float(elapsed)) / float(target)
    if ratio >= 1.0:
        return "over"
    if ratio >= 0.75:
        return "warn"
    return "ok"


def deck_remote_state(deck: InterviewDeck, lang: str = "es") -> dict:
    """Serializa pestañas, tarjetas y matriz de etiquetas para el control remoto."""
    deck.clamp(lang)
    cards = deck.cards_for(deck.active_tab, lang)
    all_matches = all_deck_cards(deck, lang)
    tag_set: set[str] = set()
    all_cards = []
    for m in all_matches:
        tag_set.update(m.tags)
        all_cards.append(
            {
                "tab": m.tab_index,
                "card": m.card_index,
                "tab_title": m.tab_title,
                "title": m.card_title,
                "tags": list(m.tags),
            }
        )
    cur_card = cards[deck.active_card] if cards else None
    cur_beats = cur_card.beats if cur_card is not None else ()
    return {
        "tabs": [t.title for t in deck.tabs],
        "active_tab": deck.active_tab,
        "cards": [{"title": c.title, "tags": list(c.tags)} for c in cards],
        "active_card": deck.active_card,
        "tags": sorted(tag_set),
        "all_cards": all_cards,
        "beat_count": len(cur_beats),
        "beats": [{"label": b.label, "text": b.text} for b in cur_beats],
    }
