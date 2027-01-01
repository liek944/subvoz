"""Control remoto desde el teléfono: pequeño servidor web en la red local."""
from __future__ import annotations

import html
import ipaddress
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from string import Template
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal

from .i18n import tr

COMMANDS = {
    "toggle", "next", "prev", "faster", "slower", "fwd", "back", "restart", "section",
    "tab", "card", "card_jump", "hide",
    "beat_next", "beat_prev", "timer_reset",
}

_REMOTE_TEMPLATE = Template("""<!doctype html><html lang="$lang"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>$title</title><style>
body{margin:0;font:17px system-ui,sans-serif;background:#111;color:#eee;padding:18px}
h1{font-size:20px;margin:0 0 12px}.row{display:flex;gap:10px;margin-bottom:10px}
button{flex:1;min-height:58px;font-size:19px;border:0;border-radius:14px;background:#2a2a2a;color:#eee;cursor:pointer}
button.main{background:#ff7a59;color:#111;font-weight:700}
button.active{background:#ff7a59;color:#111;font-weight:700}
#secs button,#cards button{display:block;width:100%;min-height:52px;margin-bottom:8px;text-align:left;padding:10px 16px;font-size:17px}
#tabs,#tags{display:flex;gap:8px;overflow-x:auto;padding-bottom:6px;margin-bottom:10px;-webkit-overflow-scrolling:touch}
#tabs button{flex:0 0 auto;min-height:44px;padding:0 14px;font-size:15px;white-space:nowrap}
#tags button{flex:0 0 auto;min-height:36px;padding:0 12px;font-size:14px;border-radius:18px;white-space:nowrap;background:#202026}
#pacing{font-size:15px;margin:0 0 10px;color:#bbb}
#pacing.warn{color:#ffb347;font-weight:700}
#pacing.over{color:#ff5555;font-weight:700}
#beats{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 10px}
.beat{padding:4px 10px;border-radius:12px;font-size:14px;background:#202026;color:#a8a8b8}
.beat.active{background:#ff7a59;color:#111;font-weight:700}
.beat.done{background:#1b3a29;color:#5fd38d;font-weight:700}
#q{width:100%;box-sizing:border-box;min-height:46px;padding:0 14px;margin-bottom:10px;border:1px solid #3a3a3a;border-radius:12px;background:#1b1b1b;color:#eee;font-size:16px}
.tags{display:block;font-size:13px;opacity:.75;margin-top:3px}
#st{color:#999;margin:8px 0 14px;font-size:15px}
.empty{color:#888;font-size:15px;padding:10px 2px}</style></head><body>
<h1>$heading</h1>
<div id="st"></div>
<div id="tp">
<div class="row"><button class="main" onclick="c('toggle')">$toggle</button></div>
<div class="row"><button onclick="c('prev')">$prev</button><button onclick="c('next')">$next</button></div>
<div class="row"><button onclick="c('slower')">$slower</button><button onclick="c('faster')">$faster</button></div>
<div class="row"><button onclick="c('back')">$back</button><button onclick="c('fwd')">$fwd</button></div>
<div class="row"><button onclick="c('restart')">$restart</button></div>
<div id="secs"></div>
</div>
<div id="iv" style="display:none">
<div id="pacing"></div>
<div class="row"><button id="hidebtn" class="main" onclick="c('hide')">$hide_label</button><button onclick="c('timer_reset')">$timer_reset</button></div>
<div id="tabs"></div>
<div id="tags"></div>
<input id="q" type="search" placeholder="$search_placeholder" oninput="renderCards()">
<div id="beats"></div>
<div class="row" id="beatrow"><button onclick="c('beat_prev')">$beat_prev</button><button onclick="c('beat_next')">$beat_next</button></div>
<div class="row"><button onclick="c('prev')">$prev_card</button><button onclick="c('next')">$next_card</button></div>
<div class="row"><button onclick="c('back')">$back</button><button onclick="c('fwd')">$fwd</button></div>
<div id="cards"></div>
</div>
<script>
const T=encodeURIComponent(new URLSearchParams(location.search).get('t')||'');
let lastState=null,activeTag='';
const sigs={tabs:'',tags:'',cards:'',beats:'',secs:''};
function fmt(sec){sec=Math.max(0,sec|0);const m=Math.floor(sec/60),s=sec%60;return m+':'+(s<10?'0':'')+s}
async function c(cmd,i){try{await fetch('/api/cmd?t='+T+'&c='+cmd+(i!=null?'&i='+i:''),{method:'POST'})}catch(e){}load()}
function renderTabs(){
const tabs=(lastState&&lastState.tabs)||[];
const active=activeTag?-1:(lastState&&lastState.active_tab);
const sig=JSON.stringify([tabs,active]);
if(sig===sigs.tabs)return;sigs.tabs=sig;
const td=document.getElementById('tabs');td.innerHTML='';
tabs.forEach((name,i)=>{const b=document.createElement('button');b.textContent=name;if(i===active)b.className='active';b.onclick=()=>{activeTag='';c('tab',i)};td.appendChild(b)})}
function renderTags(){
const tags=(lastState&&lastState.tags)||[];
if(activeTag&&tags.indexOf(activeTag)<0)activeTag='';
const sig=JSON.stringify([tags,activeTag]);
if(sig===sigs.tags)return;sigs.tags=sig;
const td=document.getElementById('tags');td.innerHTML='';
td.style.display=tags.length?'flex':'none';
tags.forEach(tag=>{const b=document.createElement('button');b.textContent=tag;
if(tag===activeTag)b.className='active';
b.onclick=()=>{activeTag=(activeTag===tag?'':tag);renderTabs();renderTags();renderCards()};
td.appendChild(b)})}
function renderCards(){
if(!lastState||lastState.app_mode!=='interview')return;
const q=(document.getElementById('q').value||'').trim().toLowerCase();
const sig=JSON.stringify(activeTag?[activeTag,q,lastState.active_tab,lastState.active_card,lastState.all_cards||[]]:['',q,lastState.active_card,lastState.cards||[]]);
if(sig===sigs.cards)return;sigs.cards=sig;
const d=document.getElementById('cards');d.innerHTML='';
let shown=0;
if(activeTag){
(lastState.all_cards||[]).forEach((card,flatIdx)=>{
const tags=card.tags||[];
if(tags.indexOf(activeTag)<0)return;
const hay=(card.tab_title+' '+card.title+' '+tags.join(' ')).toLowerCase();
if(q&&hay.indexOf(q)<0)return;
shown++;
const b=document.createElement('button');
if(card.tab===lastState.active_tab&&card.card===lastState.active_card)b.className='active';
const t=document.createElement('span');t.textContent=card.tab_title+' · '+card.title;b.appendChild(t);
if(tags.length){const tg=document.createElement('span');tg.className='tags';tg.textContent=tags.map(x=>'['+x+']').join(' ');b.appendChild(tg)}
b.onclick=()=>c('card_jump',flatIdx);d.appendChild(b)});
}else{
(lastState.cards||[]).forEach((card,i)=>{
const tags=card.tags||[];
const hay=(card.title+' '+tags.join(' ')).toLowerCase();
if(q&&hay.indexOf(q)<0)return;
shown++;
const b=document.createElement('button');
if(i===lastState.active_card)b.className='active';
const t=document.createElement('span');t.textContent=(i+1)+'. '+card.title;b.appendChild(t);
if(tags.length){const tg=document.createElement('span');tg.className='tags';tg.textContent=tags.map(x=>'['+x+']').join(' ');b.appendChild(tg)}
b.onclick=()=>c('card',i);d.appendChild(b)});
}
if(!shown){const p=document.createElement('div');p.className='empty';p.textContent=$no_cards;d.appendChild(p)}}
async function load(){try{const r=await fetch('/api/state?t='+T);if(!r.ok)throw 0;const s=await r.json();lastState=s;
const isIv=s.app_mode==='interview';
document.getElementById('tp').style.display=isIv?'none':'block';
document.getElementById('iv').style.display=isIv?'block':'none';
if(isIv){
const tabName=(s.tabs&&s.tabs[s.active_tab])||'';
document.getElementById('st').textContent=(s.open?(s.hidden?$st_hidden:$st_visible):$st_closed)+' · '+$st_interview+(tabName?' · '+tabName:'');
const hb=document.getElementById('hidebtn');hb.textContent=s.hidden?$show_js:$hide_js;hb.className=s.hidden?'':'main';
const pc=document.getElementById('pacing');
const tTxt=fmt(s.timer_elapsed||0)+' / '+fmt(s.timer_target||120);
const doneBeat=s.completed_beat==null?-1:s.completed_beat;
const doneCount=Math.max(0,Math.min(s.beat_count||0,doneBeat+1));
const bTxt=(s.beat_count>0)?(' · '+$st_beat+((s.active_beat||0)+1)+'/'+s.beat_count+(doneCount>0?' (✓ '+doneCount+'/'+s.beat_count+')':'')):'';
const vTxt=s.voice_beats?(' · '+$st_voice_beats):'';
pc.textContent=tTxt+bTxt+vTxt;
const z=(s.timer_zone==='over'||s.timer_zone==='warn')?s.timer_zone:'ok';
pc.className='pacing '+z;
const beats=s.beats||[];
const bSig=JSON.stringify([beats,doneBeat,s.active_beat||0]);
if(bSig!==sigs.beats){sigs.beats=bSig;const bd=document.getElementById('beats');bd.innerHTML='';
bd.style.display=beats.length?'flex':'none';
beats.forEach((beat,i)=>{const sp=document.createElement('span');const done=i<=doneBeat;const lbl=beat.label||String(i+1);sp.className='beat'+(done?' done':(i===(s.active_beat||0)?' active':''));sp.textContent=(done?'✓ ':'')+lbl;bd.appendChild(sp)})}
document.getElementById('beatrow').style.display=(s.beat_count>0)?'flex':'none';
renderTags();
renderTabs();
renderCards();
}else{
document.getElementById('st').textContent=(s.open?(s.paused?$st_paused:$st_running):$st_closed)+$st_speed+s.speed;
const secs=s.sections||[];
const sSig=JSON.stringify(secs);
if(sSig!==sigs.secs){sigs.secs=sSig;const d=document.getElementById('secs');d.innerHTML='';
secs.forEach((n,i)=>{const b=document.createElement('button');b.textContent=(i+1)+'. '+n;b.onclick=()=>c('section',i);d.appendChild(b)})}}}catch(e){document.getElementById('st').textContent=$st_disconnected}}
load();setInterval(load,2000);
</script></body></html>""")


def remote_page(lang: str = "es") -> str:
    return _REMOTE_TEMPLATE.substitute(
        lang="en" if lang == "en" else "es",
        title=html.escape(tr(lang, "remote.title")),
        heading=html.escape(tr(lang, "remote.heading")),
        toggle=html.escape(tr(lang, "remote.toggle")),
        prev=html.escape(tr(lang, "remote.prev")),
        next=html.escape(tr(lang, "remote.next")),
        slower=html.escape(tr(lang, "remote.slower")),
        faster=html.escape(tr(lang, "remote.faster")),
        back=html.escape(tr(lang, "remote.back")),
        fwd=html.escape(tr(lang, "remote.fwd")),
        restart=html.escape(tr(lang, "remote.restart")),
        hide_label=html.escape(tr(lang, "remote.hide")),
        hide_js=json.dumps(tr(lang, "remote.hide")),
        show_js=json.dumps(tr(lang, "remote.show")),
        timer_reset=html.escape(tr(lang, "remote.timer_reset")),
        beat_prev=html.escape(tr(lang, "remote.beat_prev")),
        beat_next=html.escape(tr(lang, "remote.beat_next")),
        st_beat=json.dumps(tr(lang, "remote.st_beat")),
        st_voice_beats=json.dumps(tr(lang, "remote.st_voice_beats")),
        prev_card=html.escape(tr(lang, "remote.prev_card")),
        next_card=html.escape(tr(lang, "remote.next_card")),
        search_placeholder=html.escape(tr(lang, "remote.search_placeholder")),
        no_cards=json.dumps(tr(lang, "remote.no_cards")),
        st_paused=json.dumps(tr(lang, "remote.st_paused")),
        st_running=json.dumps(tr(lang, "remote.st_running")),
        st_closed=json.dumps(tr(lang, "remote.st_closed")),
        st_speed=json.dumps(tr(lang, "remote.st_speed")),
        st_disconnected=json.dumps(tr(lang, "remote.st_disconnected")),
        st_interview=json.dumps(tr(lang, "remote.st_interview")),
        st_hidden=json.dumps(tr(lang, "remote.st_hidden")),
        st_visible=json.dumps(tr(lang, "remote.st_visible")),
    )


# Puentes de máquinas virtuales y contenedores: solo si no hay nada mejor.
_VIRTUAL_PREFIXES = ("docker", "br-", "virbr", "veth", "vmnet", "vboxnet", "lxc", "lxd", "podman", "cni")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")   # Tailscale y otras VPN usan este rango


def _route_ip() -> str:
    """IP de la interfaz con ruta por defecto (no envía paquetes)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        finally:
            s.close()
    except OSError:
        return "127.0.0.1"


def _interfaces() -> list[tuple[str, str, bool]]:
    """(nombre, IPv4, es_punto_a_punto) de las interfaces activas."""
    try:
        from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
    except ImportError:
        return []
    flag = QNetworkInterface.InterfaceFlag
    out = []
    for iface in QNetworkInterface.allInterfaces():
        f = iface.flags()
        if not (f & flag.IsUp and f & flag.IsRunning) or f & flag.IsLoopBack:
            continue
        for entry in iface.addressEntries():
            ip = entry.ip()
            if ip.protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                out.append((iface.name(), ip.toString(), bool(f & flag.IsPointToPoint)))
    return out


def is_lan(ip: str) -> bool:
    """¿Es una dirección de red local a la que llega un teléfono en la misma Wi-Fi?"""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return (a.version == 4 and a.is_private and a not in _CGNAT
            and not a.is_loopback and not a.is_link_local)


def pick_lan_ip(route_ip: str, interfaces: list[tuple[str, str, bool]]) -> str:
    """Elige la IP que debe abrir el teléfono.

    La de la ruta por defecto sirve casi siempre, pero con una VPN que lleva todo
    el tráfico (p. ej. Tailscale como exit node) es la del túnel, inalcanzable
    desde la Wi-Fi. Las VPN suelen ser enlaces punto a punto, así que se prefiere
    una interfaz que no lo sea, con IP de red local y que no sea un puente virtual.
    """
    tunnels = {ip for _n, ip, p2p in interfaces if p2p}
    if is_lan(route_ip) and route_ip not in tunnels:
        return route_ip
    lan = [(name, ip) for name, ip, p2p in interfaces if not p2p and is_lan(ip)]
    lan.sort(key=lambda t: t[0].lower().startswith(_VIRTUAL_PREFIXES))   # estable: las reales primero
    return lan[0][1] if lan else route_ip


def local_ip() -> str:
    return pick_lan_ip(_route_ip(), _interfaces())


class RemoteBridge(QObject):
    """Servidor HTTP en un hilo; los comandos llegan a Qt mediante una señal."""

    command = Signal(str, int)

    def __init__(self):
        super().__init__()
        self.state = {
            "open": False,
            "paused": True,
            "speed": 0,
            "sections": [],
            "app_mode": "teleprompter",
            "hidden": False,
            "tabs": [],
            "active_tab": 0,
            "cards": [],
            "active_card": 0,
            "tags": [],
            "all_cards": [],
            "active_beat": 0,
            "completed_beat": -1,
            "beat_count": 0,
            "beats": [],
            "voice_beats": False,
            "timer_elapsed": 0,
            "timer_target": 120,
            "timer_zone": "ok",
        }
        self.token = ""
        self.lang = "es"
        self.server: ThreadingHTTPServer | None = None
        self.port = 0
        self.error = ""

    def start(self, port: int, token: str, host: str = "0.0.0.0", lang: str | None = None) -> str:
        """Inicia el servidor. Devuelve la URL para el teléfono, o "" si falla (ver self.error)."""
        self.stop()
        self.token = token
        if lang is not None:
            self.lang = lang
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _auth(self, q) -> bool:
                given = q.get("t", [""])[0]
                if not bridge.token or not secrets.compare_digest(given.encode(), bridge.token.encode()):
                    self._send(403, b"forbidden")
                    return False
                return True

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if not self._auth(q):
                    return
                if u.path == "/":
                    self._send(200, remote_page(bridge.lang).encode(), "text/html; charset=utf-8")
                elif u.path == "/api/state":
                    self._send(200, json.dumps(bridge.state).encode(), "application/json")
                else:
                    self._send(404, b"not found")

            def do_POST(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if not self._auth(q):
                    return
                if u.path != "/api/cmd":
                    self._send(404, b"not found")
                    return
                cmd = q.get("c", [""])[0]
                if cmd not in COMMANDS:
                    self._send(400, b"bad command")
                    return
                try:
                    idx = int(q.get("i", ["-1"])[0])
                except ValueError:
                    idx = -1
                bridge.command.emit(cmd, idx)
                self._send(200, b"{}", "application/json")

        try:
            self.server = ThreadingHTTPServer((host, port), Handler)
        except OSError as e:
            self.server = None
            self.error = tr(self.lang, "remote.port_error", port=port, err=e)
            return ""
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://{local_ip()}:{self.port}/?t={token}"

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.port = 0
        self.error = ""
