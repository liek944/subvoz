import json
import stat

from mirada.interview import (
    InterviewBeat,
    InterviewDeck,
    InterviewTab,
    all_deck_cards,
    append_card_markdown,
    deck_card_at,
    deck_remote_state,
    deck_tag_index,
    format_duration,
    format_star_card,
    is_sample_deck,
    load_deck,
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
    path = tmp_path / "mirada" / "interview_deck.json"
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
