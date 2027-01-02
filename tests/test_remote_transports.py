import pytest

from subvoz import remote_transports as rt
from subvoz.remote_transports import (
    TRANSPORT_KINDS,
    RemoteEndpoint,
    classify_interface,
    discover_endpoints,
    is_lan,
    needs_keep_wifi_hint,
    pick_lan_ip,
    probe_linux_iface_meta,
    select_endpoint,
    ufw_command_for,
)


def test_is_lan_and_pick_lan_ip_compat():
    assert TRANSPORT_KINDS == ("lan", "usb", "bluetooth", "tailscale")
    assert is_lan("192.168.1.20") and is_lan("10.0.0.5") and is_lan("172.20.10.2")
    for bad in ("100.97.55.101", "127.0.0.1", "169.254.3.4", "0.0.0.0", "8.8.8.8", "224.0.0.1", "::1", "bad"):
        assert not is_lan(bad)

    assert pick_lan_ip("192.168.1.20", [("wlp2s0", "192.168.1.20", False, 24)]) == "192.168.1.20"
    assert pick_lan_ip(
        "100.97.55.101",
        [("en0", "10.139.93.162", False), ("utun10", "100.97.55.101", True)],
    ) == "10.139.93.162"
    assert pick_lan_ip(
        "10.8.0.2",
        [("wg0", "10.8.0.2", True), ("wlan0", "192.168.0.14", False)],
    ) == "192.168.0.14"
    assert pick_lan_ip(
        "100.64.0.9",
        [("docker0", "172.17.0.1", False), ("eth0", "192.168.0.14", False), ("tun0", "100.64.0.9", True)],
    ) == "192.168.0.14"


def test_classify_all_transports_and_exclusions():
    wifi = classify_interface("wlp2s0", "192.168.1.20", False, prefixlen=24, driver="iwlwifi", is_default_route=True)
    assert wifi == RemoteEndpoint("lan", "wlp2s0", "192.168.1.20", "192.168.1.0/24", True, "iwlwifi", False)
    assert wifi.url(8765, "tok123") == "http://192.168.1.20:8765/?t=tok123"

    hotspot = classify_interface("wlp2s0", "172.20.10.4", False, prefixlen=28, driver="iwlwifi")
    assert hotspot is not None and hotspot.kind == "lan" and hotspot.subnet == "172.20.10.0/28" and hotspot.is_hotspot

    # Ubuntu predictable naming (enx<mac>) for iPhone USB tethering uses driver=ipheth.
    iphone_usb = classify_interface("enx02a1b2c3d4e5", "172.20.10.2", False, prefixlen=28, driver="ipheth")
    assert iphone_usb is not None
    assert iphone_usb.kind == "usb" and iphone_usb.subnet == "172.20.10.0/28" and iphone_usb.is_hotspot

    android_usb = classify_interface("enp0s20f0u1", "192.168.42.129", False, prefixlen=24, driver="rndis_host")
    assert android_usb is not None and android_usb.kind == "usb" and not android_usb.is_hotspot

    gadget_usb = classify_interface("enx112233445566", "192.168.44.5", False, prefixlen=24, devtype="gadget")
    assert gadget_usb is not None and gadget_usb.kind == "usb"

    name_usb = classify_interface("usb0", "192.168.42.10", False, prefixlen=24)
    assert name_usb is not None and name_usb.kind == "usb"

    bt_pan = classify_interface("bnep0", "172.20.10.3", False, prefixlen=28)
    assert bt_pan is not None and bt_pan.kind == "bluetooth" and bt_pan.subnet == "172.20.10.0/28"

    bt_devtype = classify_interface("pan0", "192.168.44.2", False, prefixlen=24, devtype="bluetooth")
    assert bt_devtype is not None and bt_devtype.kind == "bluetooth"

    ts_linux = classify_interface("tailscale0", "100.97.55.101", True, prefixlen=32)
    assert ts_linux == RemoteEndpoint("tailscale", "tailscale0", "100.97.55.101", "100.64.0.0/10", False)

    ts_macos = classify_interface("utun10", "100.100.1.2", False, prefixlen=32)
    assert ts_macos is not None and ts_macos.kind == "tailscale" and ts_macos.subnet == "100.64.0.0/10"

    # Non-Tailscale CGNAT on regular ethernet is excluded, as are virtual bridges, VPN p2p private IPs, and bad IPs.
    assert classify_interface("eth0", "100.64.1.5", False) is None
    assert classify_interface("wg0", "10.8.0.2", True) is None
    vnames = ("docker0", "br-1234", "virbr0", "veth99", "vmnet1", "vboxnet0", "lxcbr0", "lxdbr0", "podman0", "cni0")
    for vname in vnames:
        assert classify_interface(vname, "172.17.0.1", False) is None
    for bad_ip in ("127.0.0.1", "169.254.1.2", "0.0.0.0", "8.8.8.8", "fe80::1", "not-an-ip"):
        assert classify_interface("eth0", bad_ip, False) is None

    # Prefix length clamping: -1 (Qt unknown) -> /24, <8 -> /8, >32 -> /32.
    assert classify_interface("eth0", "10.1.2.3", False, prefixlen=-1).subnet == "10.1.2.0/24"
    assert classify_interface("eth0", "10.1.2.3", False, prefixlen=4).subnet == "10.0.0.0/8"
    assert classify_interface("eth0", "10.1.2.3", False, prefixlen=40).subnet == "10.1.2.3/32"


def test_probe_linux_iface_meta_and_traversal_guards(tmp_path, monkeypatch):
    sys_net = tmp_path / "net"
    iphone = sys_net / "enx02a1b2c3d4e5"
    (iphone / "device").mkdir(parents=True)
    (iphone / "device" / "driver").symlink_to("../../../../bus/usb/drivers/ipheth")
    (iphone / "uevent").write_text("INTERFACE=enx02a1b2c3d4e5\nDEVTYPE=wwan\n", encoding="utf-8")

    bt = sys_net / "bnep0"
    bt.mkdir(parents=True)
    (bt / "uevent").write_text("DEVTYPE=bluetooth\nINTERFACE=bnep0\n", encoding="utf-8")

    monkeypatch.setattr(rt, "_SYS_CLASS_NET", sys_net)
    assert probe_linux_iface_meta("enx02a1b2c3d4e5") == ("ipheth", "wwan")
    assert probe_linux_iface_meta("bnep0") == ("", "bluetooth")
    assert probe_linux_iface_meta("missing0") == ("", "")

    for bad_name in ("", ".", "..", "../net", "a/b", "a\\b", "eth0\x00x", "foo..bar"):
        assert probe_linux_iface_meta(bad_name) == ("", "")


def test_discover_endpoints_ordering_dedup_and_fallbacks():
    meta = {
        "wlp2s0": ("iwlwifi", "wlan"),
        "enx02a1b2c3d4e5": ("ipheth", ""),
        "enp0s3": ("e1000e", ""),
        "bnep0": ("", "bluetooth"),
    }
    raw = [
        ("docker0", "172.17.0.1", False, 16),
        ("enp0s3", "192.168.50.10", False, 24),
        ("tailscale0", "100.97.55.101", True, 32),
        ("bnep0", "172.20.10.3", False, 28),
        ("enx02a1b2c3d4e5", "172.20.10.2", False, 28),
        ("enx02a1b2c3d4e5", "172.20.10.2", False, 28),  # duplicate ignored
        ("wlp2s0", "192.168.1.20", False, 24),
    ]
    eps = discover_endpoints("192.168.1.20", raw, meta_fn=lambda n: meta.get(n, ("", "")))
    assert [(e.kind, e.interface, e.ip, e.is_default_route) for e in eps] == [
        ("lan", "wlp2s0", "192.168.1.20", True),
        ("usb", "enx02a1b2c3d4e5", "172.20.10.2", False),
        ("bluetooth", "bnep0", "172.20.10.3", False),
        ("tailscale", "tailscale0", "100.97.55.101", False),
        ("lan", "enp0s3", "192.168.50.10", False),
    ]

    assert select_endpoint(eps, "auto") == eps[0]
    assert select_endpoint(eps, "usb") == eps[1]
    assert select_endpoint(eps, "bluetooth") == eps[2]
    assert select_endpoint(eps, "tailscale") == eps[3]
    assert select_endpoint(eps, "lan") == eps[0]
    assert select_endpoint([eps[0]], "usb") == eps[0]
    assert select_endpoint([], "auto") is None

    # Fallback when interfaces list is empty but route_ip is valid LAN or CGNAT.
    route_only = discover_endpoints("192.168.1.44", [], meta_fn=lambda _n: ("", ""))
    assert len(route_only) == 1 and route_only[0].kind == "lan" and route_only[0].ip == "192.168.1.44"

    ts_only = discover_endpoints("100.97.55.101", [], meta_fn=lambda _n: ("", ""))
    assert len(ts_only) == 1 and ts_only[0].kind == "tailscale" and ts_only[0].subnet == "100.64.0.0/10"

    # Fallback when only virtual bridge exists.
    bridge_only = discover_endpoints("127.0.0.1", [("docker0", "172.17.0.1", False, 16)], meta_fn=lambda _n: ("", ""))
    assert len(bridge_only) == 1 and bridge_only[0].interface == "docker0" and bridge_only[0].subnet == "172.17.0.0/16"

    # Offline / loopback only yields empty list.
    assert discover_endpoints("127.0.0.1", [], meta_fn=lambda _n: ("", "")) == []


def test_ufw_command_and_keep_wifi_hint_security():
    lan = RemoteEndpoint("lan", "wlp2s0", "192.168.1.20", "192.168.1.0/24", True)
    usb = RemoteEndpoint("usb", "enx02a1b2c3d4e5", "172.20.10.2", "172.20.10.0/28", False, "ipheth", True)
    bt = RemoteEndpoint("bluetooth", "bnep0", "172.20.10.3", "172.20.10.0/28", False, "", True)
    ts = RemoteEndpoint("tailscale", "tailscale0", "100.97.55.101", "100.64.0.0/10", False)

    assert ufw_command_for(lan, 8765) == "sudo ufw allow from 192.168.1.0/24 to any port 8765 proto tcp"
    assert ufw_command_for(usb, 8765) == "sudo ufw allow from 172.20.10.0/28 to any port 8765 proto tcp"
    assert ufw_command_for(bt, 8765) == "sudo ufw allow from 172.20.10.0/28 to any port 8765 proto tcp"
    assert ufw_command_for(ts, 8765) == "sudo ufw allow in on tailscale0 to any port 8765 proto tcp"

    assert not needs_keep_wifi_hint(lan)
    assert needs_keep_wifi_hint(usb)
    assert needs_keep_wifi_hint(bt)
    assert not needs_keep_wifi_hint(ts)

    # Malicious or leading-dash Tailscale interface names fall back safely to CGNAT CIDR.
    for bad_iface in ("tailscale0; rm -rf /", "ts0 && id", "-evil", ""):
        bad_ts = RemoteEndpoint("tailscale", bad_iface, "100.97.55.101", "100.64.0.0/10", False)
        cmd = ufw_command_for(bad_ts, 8765)
        assert cmd == "sudo ufw allow from 100.64.0.0/10 to any port 8765 proto tcp"
        assert ";" not in cmd and "&" not in cmd

    # Invalid ports rejected.
    for bad_port in (0, -1, 70000, True, "8765"):
        with pytest.raises(ValueError):
            ufw_command_for(lan, bad_port)
