import json
import stat

from mirada.interview import (
    InterviewBeat,
    InterviewDeck,
    InterviewTab,
    deck_remote_state,
    is_sample_deck,
    load_deck,
    parse_cards,
    parse_star_line,
    sample_deck,
    sanitize_deck,
    save_deck,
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
