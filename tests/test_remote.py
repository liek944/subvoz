import json
import urllib.error
import urllib.request

import pytest

QtCore = pytest.importorskip("PySide6.QtCore")

from subvoz.remote import RemoteBridge, is_lan, pick_lan_ip  # noqa: E402

TOKEN = "t" * 22


@pytest.fixture
def bridge():
    b = RemoteBridge()
    url = b.start(0, TOKEN, host="127.0.0.1")
    assert url.startswith("http://"), url
    b.base = f"http://127.0.0.1:{b.port}"
    yield b
    b.stop()


def _req(url, method="GET"):
    return urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=5)


def test_rejects_without_token(bridge):
    for path in ("/", "/?t=malo", "/api/state?t="):
        with pytest.raises(urllib.error.HTTPError) as e:
            _req(bridge.base + path)
        assert e.value.code == 403


def test_page_and_state(bridge):
    assert b"Subvoz" in _req(f"{bridge.base}/?t={TOKEN}").read()
    bridge.state["speed"] = 42
    assert json.loads(_req(f"{bridge.base}/api/state?t={TOKEN}").read())["speed"] == 42


def test_page_english(bridge):
    bridge.lang = "en"
    page = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert '<html lang="en">' in page
    assert "Pause / resume" in page
    assert "Prompter closed" in page


def test_command_emits_signal(bridge):
    got = []
    bridge.command.connect(lambda c, i: got.append((c, i)))
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    _req(f"{bridge.base}/api/cmd?t={TOKEN}&c=section&i=2", "POST")
    # La señal viene del hilo del servidor: llega al procesar eventos de Qt.
    app.processEvents()
    assert got == [("section", 2)]


def test_unknown_command_rejected(bridge):
    with pytest.raises(urllib.error.HTTPError) as e:
        _req(f"{bridge.base}/api/cmd?t={TOKEN}&c=rm", "POST")
    assert e.value.code == 400


def test_port_conflict_sets_error_not_url(bridge):
    assert bridge.error == ""
    conflict = RemoteBridge()
    try:
        url_es = conflict.start(bridge.port, TOKEN, host="127.0.0.1", lang="es")
        assert url_es == ""
        assert conflict.server is None
        assert f"No se pudo abrir el puerto {bridge.port}:" in conflict.error

        url_en = conflict.start(bridge.port, TOKEN, host="127.0.0.1", lang="en")
        assert url_en == ""
        assert conflict.server is None
        assert f"Could not open port {bridge.port}:" in conflict.error

        conflict.stop()
        assert conflict.error == ""
    finally:
        conflict.stop()


def test_page_disconnect_notice_localized(bridge):
    page_es = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert "if(!r.ok)throw 0;" in page_es
    assert json.dumps("Sin conexión con Subvoz") in page_es

    bridge.lang = "en"
    page_en = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert json.dumps("Disconnected from Subvoz") in page_en


def test_is_lan():
    assert is_lan("192.168.1.20") and is_lan("10.0.0.5") and is_lan("172.20.1.1")
    assert not is_lan("100.97.55.101")     # Tailscale (CGNAT)
    assert not is_lan("127.0.0.1") and not is_lan("169.254.3.4") and not is_lan("8.8.8.8")


def test_pick_lan_ip_plain_wifi():
    ifaces = [("en0", "192.168.1.20", False)]
    assert pick_lan_ip("192.168.1.20", ifaces) == "192.168.1.20"


def test_pick_lan_ip_tailscale_exit_node():
    # Caso real en un Mac: la ruta por defecto va por el túnel de Tailscale.
    ifaces = [("en0", "10.139.93.162", False), ("utun10", "100.97.55.101", True)]
    assert pick_lan_ip("100.97.55.101", ifaces) == "10.139.93.162"


def test_pick_lan_ip_full_tunnel_vpn_with_private_ip():
    # WireGuard con IP privada: es LAN por rango, pero es un túnel.
    ifaces = [("wg0", "10.8.0.2", True), ("wlan0", "192.168.0.14", False)]
    assert pick_lan_ip("10.8.0.2", ifaces) == "192.168.0.14"


def test_pick_lan_ip_prefers_real_over_docker():
    ifaces = [("docker0", "172.17.0.1", False), ("eth0", "192.168.0.14", False), ("tun0", "100.64.0.9", True)]
    assert pick_lan_ip("100.64.0.9", ifaces) == "192.168.0.14"


def test_pick_lan_ip_no_lan_falls_back():
    assert pick_lan_ip("100.97.55.101", [("utun10", "100.97.55.101", True)]) == "100.97.55.101"


def test_interview_remote_commands_and_page(bridge):
    got = []
    bridge.command.connect(lambda c, i: got.append((c, i)))
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])

    for cmd, idx in (("tab", 1), ("card", 2), ("prev_tab", -1), ("next_tab", -1), ("hide", -1)):
        suffix = f"&i={idx}" if idx >= 0 else ""
        _req(f"{bridge.base}/api/cmd?t={TOKEN}&c={cmd}{suffix}", "POST")
    app.processEvents()
    assert got == [("tab", 1), ("card", 2), ("prev_tab", -1), ("next_tab", -1), ("hide", -1)]

    bridge.state.update(
        app_mode="interview",
        hidden=True,
        tabs=["Intro", "STAR Stories"],
        active_tab=1,
        cards=[{"title": "Conflict", "tags": ["conflict", "leadership"]}],
        active_card=0,
    )
    state = json.loads(_req(f"{bridge.base}/api/state?t={TOKEN}").read())
    assert state["app_mode"] == "interview"
    assert state["hidden"] is True
    assert state["tabs"] == ["Intro", "STAR Stories"]
    assert state["cards"][0]["tags"] == ["conflict", "leadership"]

    page_es = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert 'id="iv"' in page_es and 'id="tabs"' in page_es and 'id="q"' in page_es
    assert "Ocultar notch" in page_es
    assert '"👁 Ocultar notch"' not in page_es.split("<script>")[0]

    bridge.lang = "en"
    page_en = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert "Hide notch" in page_en
    assert "Filter by title or tag" in page_en
    assert json.dumps("No matching cards") in page_en


def test_interview_int02_remote_commands_tags_beats_and_timer(bridge):
    got = []
    bridge.command.connect(lambda c, i: got.append((c, i)))
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])

    for cmd, idx in (("card_jump", 3), ("beat_next", -1), ("beat_prev", -1), ("timer_reset", -1)):
        suffix = f"&i={idx}" if idx >= 0 else ""
        _req(f"{bridge.base}/api/cmd?t={TOKEN}&c={cmd}{suffix}", "POST")
    app.processEvents()
    assert got == [("card_jump", 3), ("beat_next", -1), ("beat_prev", -1), ("timer_reset", -1)]

    bridge.state.update(
        app_mode="interview",
        tags=["conflict", "leadership"],
        all_cards=[{"tab": 1, "card": 0, "tab_title": "STAR", "title": "Conflict", "tags": ["conflict"]}],
        interview_view="stepper",
        active_beat=2,
        beat_count=4,
        timer_elapsed=95,
        timer_target=120,
        timer_zone="warn",
    )
    state = json.loads(_req(f"{bridge.base}/api/state?t={TOKEN}").read())
    assert state["tags"] == ["conflict", "leadership"]
    assert state["all_cards"][0]["tab_title"] == "STAR"
    assert state["active_beat"] == 2 and state["beat_count"] == 4
    assert state["timer_elapsed"] == 95 and state["timer_zone"] == "warn"

    page_es = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert 'id="tags"' in page_es and 'id="pacing"' in page_es and 'id="beatrow"' in page_es
    assert "card_jump" in page_es
    assert "↺ Tiempo" in page_es and "⏮ Punto" in page_es and "Punto ⏭" in page_es

    bridge.lang = "en"
    page_en = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert "↺ Timer" in page_en and "⏮ Beat" in page_en and "Beat ⏭" in page_en


def test_interview_int03_remote_beat_checkoff_state_and_page(bridge):
    bridge.state.update(
        app_mode="interview",
        active_beat=2,
        completed_beat=1,
        beat_count=4,
        beats=[
            {"label": "S", "text": "Context"},
            {"label": "T", "text": "Goal"},
            {"label": "A", "text": "Action"},
            {"label": "R", "text": "Result"},
        ],
        voice_beats=True,
    )
    state = json.loads(_req(f"{bridge.base}/api/state?t={TOKEN}").read())
    assert state["completed_beat"] == 1
    assert state["voice_beats"] is True
    assert [b["label"] for b in state["beats"]] == ["S", "T", "A", "R"]

    page_es = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert 'id="beats"' in page_es
    assert "completed_beat" in page_es and "voice_beats" in page_es
    assert "sp.textContent=" in page_es
    assert json.dumps("voz") in page_es

    bridge.lang = "en"
    page_en = _req(f"{bridge.base}/?t={TOKEN}").read().decode()
    assert json.dumps("voice") in page_en
