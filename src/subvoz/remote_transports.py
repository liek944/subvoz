"""Descubrimiento y clasificación de transportes locales para el control remoto (sin Qt)."""
from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

TRANSPORT_KINDS = ("lan", "usb", "bluetooth", "tailscale")

# Puentes de máquinas virtuales y contenedores: solo como respaldo si no hay nada mejor.
_VIRTUAL_PREFIXES = ("docker", "br-", "virbr", "veth", "vmnet", "vboxnet", "lxc", "lxd", "podman", "cni")
_USB_DRIVERS = frozenset({"ipheth", "rndis_host", "cdc_ether", "cdc_ncm", "cdc_mbim", "qmi_wwan"})
_USB_PREFIXES = ("usb", "rndis", "ipheth")
_TAILSCALE_PREFIXES = ("tailscale", "utun", "ts")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")           # Tailscale y otras VPN usan este rango
_APPLE_HOTSPOT = ipaddress.ip_network("172.20.10.0/28")  # Punto de acceso / anclaje de iPhone
_SAFE_IFACE_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")
_SYS_CLASS_NET = Path("/sys/class/net")


@dataclass(frozen=True)
class RemoteEndpoint:
    """Punto de conexión local alcanzable desde el teléfono."""

    kind: str
    interface: str
    ip: str
    subnet: str
    is_default_route: bool
    driver: str = ""
    is_hotspot: bool = False

    def url(self, port: int, token: str) -> str:
        return f"http://{self.ip}:{port}/?t={token}"


def _parse_ipv4(ip: str) -> ipaddress.IPv4Address | None:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return addr if isinstance(addr, ipaddress.IPv4Address) else None


def is_lan(ip: str) -> bool:
    """¿Es una dirección IPv4 privada local alcanzable desde el teléfono?"""
    addr = _parse_ipv4(ip)
    if addr is None:
        return False
    return (
        addr.is_private
        and addr not in _CGNAT
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_unspecified
        and not addr.is_multicast
    )


def _subnet_for(ip: str, prefixlen: int) -> str:
    # Qt informa prefixLength() == -1 cuando no conoce la máscara.
    if isinstance(prefixlen, bool) or not isinstance(prefixlen, int) or prefixlen < 0:
        bits = 24
    else:
        bits = max(8, min(32, prefixlen))
    return str(ipaddress.IPv4Interface(f"{ip}/{bits}").network)


def probe_linux_iface_meta(name: str) -> tuple[str, str]:
    """Lee driver y DEVTYPE desde /sys/class/net/<name> (solo lectura; seguro fuera de Linux)."""
    if not isinstance(name, str) or not name or name in (".", "..") or any(c in name for c in ("/", "\\", "\x00")):
        return "", ""
    if ".." in name:
        return "", ""
    base = _SYS_CLASS_NET
    iface_dir = base / name
    if iface_dir.parent != base:
        return "", ""

    driver = ""
    try:
        target = os.readlink(iface_dir / "device" / "driver")
        driver = Path(target).name.strip().lower()
    except OSError:
        pass

    devtype = ""
    try:
        for line in (iface_dir / "uevent").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("DEVTYPE="):
                devtype = line.split("=", 1)[1].strip().lower()
                break
    except OSError:
        pass

    return driver, devtype


def classify_interface(
    name: str,
    ip: str,
    is_p2p: bool,
    *,
    prefixlen: int = 24,
    driver: str = "",
    devtype: str = "",
    is_default_route: bool = False,
) -> RemoteEndpoint | None:
    """Clasifica una interfaz IPv4 activa en lan, usb, bluetooth o tailscale."""
    addr = _parse_ipv4(ip)
    if addr is None or addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
        return None
    low_name = name.lower()
    if low_name.startswith(_VIRTUAL_PREFIXES):
        return None

    low_driver = driver.lower()
    low_devtype = devtype.lower()

    if addr in _CGNAT:
        if is_p2p or low_name.startswith(_TAILSCALE_PREFIXES):
            return RemoteEndpoint(
                kind="tailscale",
                interface=name,
                ip=str(addr),
                subnet=str(_CGNAT),
                is_default_route=is_default_route,
                driver=low_driver,
            )
        return None

    if not is_lan(str(addr)):
        return None

    subnet = _subnet_for(str(addr), prefixlen)
    hotspot = addr in _APPLE_HOTSPOT

    if low_name.startswith("bnep") or low_devtype == "bluetooth":
        return RemoteEndpoint(
            kind="bluetooth",
            interface=name,
            ip=str(addr),
            subnet=subnet,
            is_default_route=is_default_route,
            driver=low_driver,
            is_hotspot=hotspot,
        )

    if low_driver in _USB_DRIVERS or low_devtype == "gadget" or low_name.startswith(_USB_PREFIXES):
        return RemoteEndpoint(
            kind="usb",
            interface=name,
            ip=str(addr),
            subnet=subnet,
            is_default_route=is_default_route,
            driver=low_driver,
            is_hotspot=hotspot,
        )

    if is_p2p:
        return None

    return RemoteEndpoint(
        kind="lan",
        interface=name,
        ip=str(addr),
        subnet=subnet,
        is_default_route=is_default_route,
        driver=low_driver,
        is_hotspot=hotspot,
    )


def _unpack_interface(entry: tuple) -> tuple[str, str, bool, int]:
    if len(entry) >= 4:
        return str(entry[0]), str(entry[1]), bool(entry[2]), int(entry[3])
    return str(entry[0]), str(entry[1]), bool(entry[2]), 24


def _endpoint_sort_key(ep: RemoteEndpoint) -> tuple[int, int, str, str]:
    if ep.kind == "lan" and ep.is_default_route:
        rank = 0
    elif ep.kind == "usb":
        rank = 1
    elif ep.kind == "bluetooth":
        rank = 2
    elif ep.kind == "tailscale":
        rank = 3
    else:
        rank = 4
    return (rank, 0 if ep.is_default_route else 1, ep.interface, ep.ip)


def discover_endpoints(
    route_ip: str,
    raw_interfaces: Sequence[tuple],
    *,
    meta_fn: Callable[[str], tuple[str, str]] | None = None,
) -> list[RemoteEndpoint]:
    """Descubre, clasifica, deduplica y ordena los puntos de conexión disponibles."""
    probe = probe_linux_iface_meta if meta_fn is None else meta_fn
    meta_cache: dict[str, tuple[str, str]] = {}
    parsed = [_unpack_interface(entry) for entry in raw_interfaces]

    out: list[RemoteEndpoint] = []
    seen: set[tuple[str, str]] = set()
    for name, ip, is_p2p, prefixlen in parsed:
        driver = devtype = ""
        if not name.lower().startswith(_VIRTUAL_PREFIXES) and is_lan(ip):
            if name not in meta_cache:
                meta_cache[name] = probe(name)
            driver, devtype = meta_cache[name]
        ep = classify_interface(
            name,
            ip,
            is_p2p,
            prefixlen=prefixlen,
            driver=driver,
            devtype=devtype,
            is_default_route=(ip == route_ip),
        )
        if ep is not None and (ep.kind, ep.ip) not in seen:
            seen.add((ep.kind, ep.ip))
            out.append(ep)

    if not out:
        tunnels = {ip for _n, ip, p2p, _p in parsed if p2p}
        route_addr = _parse_ipv4(route_ip)
        matched = next(((n, p) for n, ip, _p2p, p in parsed if ip == route_ip), ("", 24))
        if route_addr is not None and is_lan(str(route_addr)) and route_ip not in tunnels:
            out.append(
                RemoteEndpoint(
                    kind="lan",
                    interface=matched[0],
                    ip=str(route_addr),
                    subnet=_subnet_for(str(route_addr), matched[1]),
                    is_default_route=True,
                    is_hotspot=(route_addr in _APPLE_HOTSPOT),
                )
            )
        elif route_addr is not None and route_addr in _CGNAT:
            out.append(
                RemoteEndpoint(
                    kind="tailscale",
                    interface=matched[0],
                    ip=str(route_addr),
                    subnet=str(_CGNAT),
                    is_default_route=True,
                )
            )
        else:
            for name, ip, is_p2p, prefixlen in parsed:
                if not is_p2p and is_lan(ip) and ("lan", ip) not in seen:
                    seen.add(("lan", ip))
                    addr = ipaddress.IPv4Address(ip)
                    out.append(
                        RemoteEndpoint(
                            kind="lan",
                            interface=name,
                            ip=ip,
                            subnet=_subnet_for(ip, prefixlen),
                            is_default_route=(ip == route_ip),
                            is_hotspot=(addr in _APPLE_HOTSPOT),
                        )
                    )

    out.sort(key=_endpoint_sort_key)
    return out


def select_endpoint(endpoints: Sequence[RemoteEndpoint], preferred: str = "auto") -> RemoteEndpoint | None:
    """Devuelve el endpoint que coincide con `preferred`, o el primero disponible."""
    if not endpoints:
        return None
    if preferred != "auto":
        for ep in endpoints:
            if ep.kind == preferred:
                return ep
    return endpoints[0]


def pick_lan_ip(route_ip: str, interfaces: Sequence[tuple]) -> str:
    """Elige la IP LAN que debe abrir el teléfono (evitando túneles VPN y puentes virtuales)."""
    parsed = [_unpack_interface(entry) for entry in interfaces]
    tunnels = {ip for _n, ip, p2p, _p in parsed if p2p}
    if is_lan(route_ip) and route_ip not in tunnels:
        return route_ip
    lan = [(name, ip) for name, ip, p2p, _p in parsed if not p2p and is_lan(ip)]
    lan.sort(key=lambda t: t[0].lower().startswith(_VIRTUAL_PREFIXES))   # estable: las reales primero
    return lan[0][1] if lan else route_ip


def ufw_command_for(endpoint: RemoteEndpoint, port: int) -> str:
    """Genera un comando `ufw` copiable (nunca lo ejecuta) con interfaz/subred validadas."""
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValueError(f"Invalid port: {port!r}")
    if endpoint.kind == "tailscale":
        iface = endpoint.interface
        if iface and _SAFE_IFACE_RE.fullmatch(iface) and not iface.startswith("-"):
            return f"sudo ufw allow in on {iface} to any port {port} proto tcp"
        try:
            net = ipaddress.IPv4Network(endpoint.subnet, strict=False)
        except ValueError:
            net = _CGNAT
        return f"sudo ufw allow from {net} to any port {port} proto tcp"
    try:
        net = ipaddress.IPv4Network(endpoint.subnet, strict=False)
    except ValueError:
        addr = _parse_ipv4(endpoint.ip)
        if addr is None:
            raise ValueError(f"Invalid endpoint subnet/ip: {endpoint.subnet!r}, {endpoint.ip!r}") from None
        net = ipaddress.IPv4Interface(f"{addr}/24").network
    return f"sudo ufw allow from {net} to any port {port} proto tcp"


def needs_keep_wifi_hint(endpoint: RemoteEndpoint) -> bool:
    """Indica si conviene aconsejar mantener el Wi-Fi como ruta por defecto."""
    return endpoint.kind in ("usb", "bluetooth")
