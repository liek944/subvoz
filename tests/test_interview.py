import json
import stat

from subvoz.interview import (
    BeatMatcher,
    InterviewBeat,
    InterviewDeck,
    InterviewTab,
    all_deck_cards,
    append_card_markdown,
    beat_anchors,
    deck_card_at,
    deck_remote_state,
    deck_tag_index,
    format_duration,
    format_star_card,
    is_sample_deck,
    load_deck,
    normalize_tags,
    parse_beat_line,
    parse_cards,
    parse_star_line,
    sample_deck,
    sanitize_deck,
    save_deck,
    timer_zone,
)


def test_parse_cards_isolates_headings_tags_and_star_beats():
    md = """# Conflict with PM [Conflict, leadership, conflict; ambiguity]
S: PM asked for a risky 1-week launch.
Task: Protect uptime while hitting the date.
- **Action:** Shipped behind a feature flag after load tests.
Resultado: 0 incidents and +28% adoption.

## Follow-up notes
- Keep answer under 2 minutes.
* Emphasize metrics.
"""
    cards = parse_cards(md, lang="en")
    assert len(cards) == 2

    c0 = cards[0]
    assert c0.title == "Conflict with PM"
    assert c0.tags == ("conflict", "leadership", "ambiguity")
    assert c0.line_index == 0
    assert c0.beats == (
        InterviewBeat("S", "PM asked for a risky 1-week launch."),
        InterviewBeat("T", "Protect uptime while hitting the date."),
        InterviewBeat("A", "Shipped behind a feature flag after load tests."),
        InterviewBeat("R", "0 incidents and +28% adoption."),
    )

    c1 = cards[1]
    assert c1.title == "Follow-up notes"
    assert c1.tags == ()
    assert c1.beats == (
        InterviewBeat("", "Keep answer under 2 minutes."),
        InterviewBeat("", "Emphasize metrics."),
    )


def test_parse_cards_handles_leading_text_and_empty_headings():
    md = "Lead note before heading\n\n#\nBody two\n\n## [tag1]"
    cards = parse_cards(md, lang="en")
    assert [c.title for c in cards] == ["Card 1", "Card 2", "Card 3"]
    assert cards[0].body_lines == ("Lead note before heading",)
    assert cards[1].body_lines == ("Body two",)
    assert cards[2].tags == ("tag1",)
    assert parse_cards("   \n\n") == []


def test_parse_star_line_variants():
    assert parse_star_line("S: short") == ("S", "short")
    assert parse_star_line("Situación: alta carga") == ("S", "alta carga")
    assert parse_star_line("Acción: parche rápido") == ("A", "parche rápido")
    assert parse_star_line("**R:** -40% latency") == ("R", "-40% latency")
    assert parse_star_line("- Normal bullet") is None
    assert parse_star_line("Summary: not STAR") is None


def test_sample_deck_bilingual_and_detection():
    es = sample_deck("es")
    en = sample_deck("en")
    assert len(es.tabs) == 4 and len(en.tabs) == 4
    assert is_sample_deck(es, "es") and not is_sample_deck(es, "en")
    assert is_sample_deck(en, "en") and not is_sample_deck(en, "es")
    assert es.total_cards("es") >= 8 and en.total_cards("en") >= 8

    # Editar una pestaña deja de marcarlo como ejemplo sin tocar.
    en.tabs[0].content = "# Custom\nEdited"
    assert not is_sample_deck(en, "en")


def test_save_and_load_deck_atomic_0600_and_sanitize(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    # Sin archivo en disco cae al mazo de ejemplo.
    assert is_sample_deck(load_deck("en"), "en")

    deck = InterviewDeck(
        tabs=[
            InterviewTab("Intro", "# Pitch [intro]\nHello"),
            InterviewTab("STAR", "# Story 1 [conflict]\nS: A\nR: B\n# Story 2 [owner]\nS: C"),
        ],
        active_tab=1,
        active_card=1,
    )
    save_deck(deck)
    path = tmp_path / "subvoz" / "interview_deck.json"
    assert path.exists()
    assert not path.with_suffix(".json.tmp").exists()
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    # Restringe permisos laxos preexistentes.
    path.chmod(0o644)
    save_deck(deck)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    loaded = load_deck("en")
    assert [t.title for t in loaded.tabs] == ["Intro", "STAR"]
    assert loaded.active_tab == 1 and loaded.active_card == 1
    assert loaded.current_card("en").title == "Story 2"

    # Datos corruptos o índices fuera de rango se sanean sin fallar.
    path.write_text("{malformed", encoding="utf-8")
    assert is_sample_deck(load_deck("es"), "es")

    sanitized = sanitize_deck(
        {
            "active_tab": 99,
            "active_card": -5,
            "tabs": [
                {"title": "  ", "content": "# Only [a]"},
                "garbage",
                {"title": "Second", "content": 123},
            ],
        },
        lang="en",
    )
    assert [t.title for t in sanitized.tabs] == ["Tab 1", "Second"]
    assert sanitized.tabs[1].content == ""
    assert sanitized.active_tab == 1
    assert sanitized.active_card == 0

    # Mazo sin pestañas válidas cae al de ejemplo.
    assert is_sample_deck(sanitize_deck({"tabs": []}, lang="en"), "en")
    assert is_sample_deck(sanitize_deck(None, lang="es"), "es")


def test_deck_remote_state_serializable():
    deck = sample_deck("en")
    deck.active_tab = 1
    deck.active_card = 1
    state = deck_remote_state(deck, "en")
    encoded = json.loads(json.dumps(state))
    assert encoded["active_tab"] == 1
    assert encoded["active_card"] == 1
    assert encoded["tabs"][1] == "STAR Stories"
    assert len(encoded["cards"]) == 2
    assert "conflict" in encoded["cards"][0]["tags"]
    assert "conflict" in encoded["tags"]
    assert encoded["beat_count"] == 4
    assert [b["label"] for b in encoded["beats"]] == ["S", "T", "A", "R"]
    assert len(encoded["all_cards"]) == deck.total_cards("en")


def test_format_star_card_and_append_markdown():
    md = format_star_card(
        "Cache Outage",
        "Crisis, ownership; crisis",
        situation="Redis crashed at peak.",
        task="Restore reads in 10 min.",
        action="Fell back to DB with rate limits.",
        result="Zero lost orders.",
        lang="en",
    )
    cards = parse_cards(md, lang="en")
    assert len(cards) == 1
    assert cards[0].title == "Cache Outage"
    assert cards[0].tags == ("crisis", "ownership")
    assert [b.label for b in cards[0].beats] == ["S", "T", "A", "R"]
    assert cards[0].beats[3].text == "Zero lost orders."

    # Plantilla vacía usa textos guía en el idioma elegido y sigue formando 4 puntos STAR.
    blank_es = parse_cards(format_star_card("", lang="es"), lang="es")
    assert blank_es[0].title == "Historia STAR"
    assert [b.label for b in blank_es[0].beats] == ["S", "T", "A", "R"]

    assert append_card_markdown("", md) == f"{md}\n"
    combined = append_card_markdown("# First\n- Note\n", md)
    assert len(parse_cards(combined, lang="en")) == 2


def test_normalize_tags_strips_brackets_for_star_cards():
    assert normalize_tags("[crisis, ownership]") == ("crisis", "ownership")
    assert normalize_tags("[crisis], [ownership], []") == ("crisis", "ownership")
    assert normalize_tags("crisis [p0], ownership") == ("crisis p0", "ownership")

    md = format_star_card("Outage", "[crisis, ownership]", situation="Spike.", lang="en")
    cards = parse_cards(md, lang="en")
    assert len(cards) == 1
    assert cards[0].title == "Outage"
    assert cards[0].tags == ("crisis", "ownership")


def test_cross_tab_tag_index_and_card_lookup():
    deck = InterviewDeck(
        tabs=[
            InterviewTab("Intro", "# Pitch [intro, leadership]\n- Hi\n"),
            InterviewTab(
                "STAR",
                "# Conflict [conflict, leadership]\nS: A\nR: B\n\n# Outage [crisis]\nS: C\nR: D\n",
            ),
        ]
    )
    idx = deck_tag_index(deck, "en")
    assert list(idx.keys()) == ["conflict", "crisis", "intro", "leadership"]
    assert [(m.tab_index, m.card_index) for m in idx["leadership"]] == [(0, 0), (1, 0)]

    flat = all_deck_cards(deck, "en")
    assert [(m.tab_index, m.card_index, m.card_title) for m in flat] == [
        (0, 0, "Pitch"),
        (1, 0, "Conflict"),
        (1, 1, "Outage"),
    ]
    assert deck_card_at(deck, 0, "en") == (0, 0)
    assert deck_card_at(deck, 2, "en") == (1, 1)
    assert deck_card_at(deck, -1, "en") is None
    assert deck_card_at(deck, 3, "en") is None


def test_timer_duration_and_zones():
    assert format_duration(-5) == "0:00"
    assert format_duration(0) == "0:00"
    assert format_duration(59.9) == "0:59"
    assert format_duration(125.4) == "2:05"

    assert timer_zone(0, 120) == "ok"
    assert timer_zone(89.9, 120) == "ok"
    assert timer_zone(90.0, 120) == "warn"
    assert timer_zone(119.9, 120) == "warn"
    assert timer_zone(120.0, 120) == "over"
    assert timer_zone(200.0, 120) == "over"
    assert timer_zone(50.0, 0) == "ok"


def test_parse_beat_line_and_beat_anchors():
    assert parse_beat_line("S: Load spike") == InterviewBeat("S", "Load spike")
    assert parse_beat_line("- Shipped hotfix") == InterviewBeat("", "Shipped hotfix")
    assert parse_beat_line("Plain paragraph") is None

    anchors = beat_anchors("Activé el circuit-breaker y bajé p95 de 1.8 s a 190 ms en 15 min.")
    assert "active" in anchors and "circuit" in anchors and "breaker" in anchors
    assert "p95" in anchors and "190" in anchors and "15" in anchors
    assert "para" not in anchors

    # Fallback para puntos muy cortos sin palabras >= 4 letras.
    assert beat_anchors("Fix DB") == ("fix", "db")
    assert beat_anchors("API") == ("api",)
    assert beat_anchors("...") == ()


def test_beat_matcher_paraphrasing_endpoints_skip_noise_and_seek():
    beats = (
        InterviewBeat("S", "Product wanted a partner integration shipped in 1 week without load testing."),
        InterviewBeat("T", "Deliver on the customer commitment without risking checkout reliability."),
        InterviewBeat("A", "Proposed a feature-flagged MVP, ran staging load probes, and shared latency data."),
        InterviewBeat("R", "Shipped on time with zero downtime and +28% adoption."),
    )
    m = BeatMatcher(beats)
    assert m.cursor == -1

    # Ruido, palabras fuera de guion y una sola palabra repetida no disparan falsos positivos.
    assert m.feed_partial("uh yeah let me think about that question") is None
    assert m.feed_partial("uh yeah let me think about that question product product product") is None
    assert m.cursor == -1

    # Paráfrasis en parciales y entre endpoints cubre S (índice 0).
    assert m.commit_endpoint("so the product team asked for a rushed launch") is None
    assert m.feed_partial("they wanted a partner integration right away") == 0
    assert m.cursor == 0

    # Repetir palabras del punto anterior nunca retrocede el cursor.
    assert m.commit_endpoint("product partner integration load testing") is None
    assert m.cursor == 0

    # Una o dos palabras sueltas de A no bastan para saltar T.
    assert m.feed_partial("we talked about latency data briefly") is None
    assert m.cursor == 0

    # Saltar T hablando claramente de A (>=3 anclas distintas, tolerando inflecciones) avanza a A (2).
    assert m.commit_endpoint("we proposed a feature flagged rollout with staging probes") == 2
    assert m.cursor == 2

    # Acumulación entre dos frases separadas por endpoint cubre R (3).
    assert m.commit_endpoint("we shipped ahead of schedule") is None
    assert m.feed_partial("and saw zero issues plus strong adoption") == 3
    assert m.cursor == 3

    # Seek manual permite retroceder y volver a detectar un punto.
    m.seek(0)
    assert m.cursor == 0
    assert m.feed_partial("protect customer checkout reliability") == 1
    m.seek(-99)
    assert m.cursor == -1
    m.seek(99)
    assert m.cursor == 3


def test_beat_matcher_off_script_prefix_skip_and_edge_cases():
    # Tarjeta vacía o con puntuación no falla.
    empty = BeatMatcher(())
    assert empty.feed_partial("hello world") is None
    empty.seek(2)
    assert empty.cursor == -1

    sparse = BeatMatcher((InterviewBeat("S", "..."), InterviewBeat("T", "Fix DB"), InterviewBeat("A", "API")))
    # No salta a un punto de una sola ancla, pero sí avanza al punto de 2 anclas.
    assert sparse.feed_partial("api") is None
    assert sparse.feed_partial("api fix db") == 1
    assert sparse.feed_partial("api fix db api") == 2

    # Parciales largos fuera de guion no reescanean prefijos ya comprobados.
    m = BeatMatcher(
        (
            InterviewBeat("S", "Traffic spike tripled payment latency on Friday."),
            InterviewBeat("T", "Restore service within 15 minutes."),
        )
    )
    chatter = [f"unrelated{i}" for i in range(60)]
    for i in range(1, len(chatter) + 1):
        assert m.feed_partial(" ".join(chatter[:i])) is None
    assert m.feed_partial(" ".join(chatter) + " traffic spike") == 0


def test_beat_matcher_prefix_revision_does_not_replay_consumed_tokens():
    # Revisar una muletilla inicial no debe reproducir palabras ya consumidas sobre el punto siguiente.
    m = BeatMatcher(
        (
            InterviewBeat("S", "The payment latency tripled on Friday afternoon."),
            InterviewBeat("T", "Reduce payment latency under 200ms with alerts."),
        )
    )
    assert m.feed_partial("um the payment latency tripled") == 0
    assert m.cursor == 0

    # Sustitución, borrado o inserción de 1 palabra antes del bloque consumido no dispara el punto 1.
    assert m.feed_partial("uh the payment latency tripled") is None
    assert m.cursor == 0
    assert m.feed_partial("the payment latency tripled") is None
    assert m.cursor == 0
    assert m.feed_partial("well the payment latency tripled") is None
    assert m.cursor == 0

    # Solo nuevo contenido posterior avanza al punto 1.
    assert m.feed_partial("well the payment latency tripled so we reduce under 200ms") == 1
    assert m.cursor == 1

    # Caso corto con dos palabras compartidas entre puntos consecutivos y endpoint revisado.
    short_m = BeatMatcher(
        (
            InterviewBeat("S", "Database migration started."),
            InterviewBeat("T", "Database migration verified."),
        )
    )
    assert short_m.feed_partial("um database migration") == 0
    assert short_m.feed_partial("uh database migration") is None
    assert short_m.commit_endpoint("uh database migration") is None
    assert short_m.cursor == 0


def test_sanitize_and_load_deck_handle_non_finite_indices(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    tabs_payload = [{"title": "STAR", "content": "# Story\nS: A\nR: B"}]
    for bad in (float("nan"), float("inf"), float("-inf")):
        deck = sanitize_deck({"active_tab": bad, "active_card": bad, "tabs": tabs_payload}, lang="en")
        assert [t.title for t in deck.tabs] == ["STAR"]
        assert deck.active_tab == 0
        assert deck.active_card == 0

    clamped = sanitize_deck({"active_tab": 10**400, "active_card": 10**400, "tabs": tabs_payload}, lang="en")
    assert clamped.active_tab == 0 and clamped.active_card == 0

    cfg_dir = tmp_path / "subvoz"
    cfg_dir.mkdir()
    (cfg_dir / "interview_deck.json").write_text(
        '{"active_tab": NaN, "active_card": Infinity, "tabs": [{"title": "STAR", "content": "# Story"}]}',
        encoding="utf-8",
    )
    loaded = load_deck("en")
    assert [t.title for t in loaded.tabs] == ["STAR"]
    assert loaded.active_tab == 0 and loaded.active_card == 0


def test_save_deck_tightens_config_dir_and_cleans_tmp_on_error(tmp_path, monkeypatch):
    from pathlib import Path

    import pytest

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg_dir = tmp_path / "subvoz"
    cfg_dir.mkdir(mode=0o755)
    cfg_dir.chmod(0o755)
    deck = InterviewDeck(tabs=[InterviewTab("T", "# C\n- B")])
    save_deck(deck)
    target = cfg_dir / "interview_deck.json"
    assert stat.S_IMODE(cfg_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    orig = target.read_text(encoding="utf-8")

    ext_dir = tmp_path / "exported"
    ext_dir.mkdir(mode=0o755)
    ext_dir.chmod(0o755)
    ext_path = ext_dir / "deck.json"
    save_deck(deck, ext_path)
    assert stat.S_IMODE(ext_dir.stat().st_mode) == 0o755
    assert stat.S_IMODE(ext_path.stat().st_mode) == 0o600

    def fail_replace(self, _dst):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError):
        save_deck(InterviewDeck(tabs=[InterviewTab("New", "# X")]))
    assert not target.with_name("interview_deck.json.tmp").exists()
    assert target.read_text(encoding="utf-8") == orig


def test_tab_parse_caching_and_load_deck_signature(monkeypatch):
    import inspect

    from subvoz import interview as iv_mod

    assert list(inspect.signature(load_deck).parameters) == ["lang"]

    calls = 0
    orig_parse = iv_mod.parse_cards

    def counting_parse(content: str, lang: str = "es"):
        nonlocal calls
        calls += 1
        return orig_parse(content, lang)

    monkeypatch.setattr(iv_mod, "parse_cards", counting_parse)

    deck = InterviewDeck(
        tabs=[
            InterviewTab("Intro", "# Pitch [intro]\n- Hello\n"),
            InterviewTab("STAR", "# Story [conflict]\nS: A\nR: B\n"),
        ]
    )
    assert deck.total_cards("en") == 2
    assert calls == 2

    # Consultas repetidas sobre el mismo contenido e idioma no vuelven a parsear.
    assert len(deck.cards_for(0, "en")) == 1
    assert deck.current_card("en").title == "Pitch"
    assert len(all_deck_cards(deck, "en")) == 2
    assert list(deck_tag_index(deck, "en").keys()) == ["conflict", "intro"]
    assert deck_remote_state(deck, "en")["beat_count"] == 1
    assert calls == 2

    # Editar una pestaña invalida solo esa pestaña; cambiar idioma reparsea solo al consultarse.
    deck.tabs[0].content = "# Updated [intro]\n- New\n"
    assert deck.total_cards("en") == 2
    assert calls == 3
    assert deck.current_card("en").title == "Updated"
    assert calls == 3

    deck.tabs[0].content = "#\n- Default title\n"
    assert deck.current_card("en").title == "Card 1"
    assert deck.current_card("es").title == "Tarjeta 1"
    assert calls == 5
