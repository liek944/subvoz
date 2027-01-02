"""Traducciones de la interfaz (español / inglés), sin dependencias de Qt."""
from __future__ import annotations

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("es", "Español"),
    ("en", "English"),
)
LANG_CODES: tuple[str, ...] = tuple(code for code, _ in LANGUAGES)

_SAMPLE_ES = """# Apertura
Hola a todos, gracias por estar aquí.
Hoy les voy a mostrar cómo funciona Subvoz, un teleprompter para Linux.

# Cómo funciona
El texto avanza mientras hablas y se detiene cuando haces una pausa.
Si pasas el mouse por encima, se pausa. Con las flechas cambias la velocidad.

# Cierre
Las líneas que empiezan con # crean secciones. Puedes saltar entre ellas con las teclas 1 a 9.
¡Gracias!
"""

_SAMPLE_EN = """# Opening
Hello everyone, thanks for being here.
Today I'm going to show you how Subvoz works, a teleprompter for Linux.

# How it works
The text scrolls while you speak and stops when you pause.
Hover over it with the mouse to pause. Use the arrow keys to change speed.

# Closing
Lines starting with # create sections. You can jump between them with keys 1 to 9.
Thank you!
"""

_HELP_ES = """Atajos en el prompter:
  Espacio        pausar / reanudar
  ↑ / ↓          más rápido / más lento
  RePág / AvPág  sección anterior / siguiente
  1-9            saltar a la sección N
  Inicio         volver al principio (con cuenta regresiva)
  V              activar / desactivar seguimiento por voz
  M              modo espejo
  + / -          tamaño de letra
  N              alternar modo notch / flotante
  ← / →          mover el notch para alinearlo con la cámara (Shift: más rápido)
  Esc            cerrar prompter
Rueda del mouse: desplazamiento manual. Pasar el mouse encima: pausa."""

_HELP_EN = """Prompter shortcuts:
  Space          pause / resume
  ↑ / ↓          faster / slower
  PgUp / PgDn    previous / next section
  1-9            jump to section N
  Home           back to the start (with countdown)
  V              toggle voice tracking
  M              mirror mode
  + / -          font size
  N              toggle notch / floating mode
  ← / →          move notch to align with camera (Shift: faster)
  Esc            close prompter
Mouse wheel: manual scroll. Hover mouse: pause."""

_HELP_INTERVIEW_ES = """

Atajos en modo Entrevista:
  [ / ] o Tab    pestaña anterior / siguiente
  RePág / AvPág  tarjeta anterior / siguiente
  1-9            ir a la tarjeta N
  S              alternar vista tarjeta / paso a paso
  Espacio        siguiente punto (Shift+Espacio: anterior)
  T              reiniciar temporizador de respuesta
  V              activar / desactivar seguimiento de puntos por voz
  H              ocultar / mostrar el notch al instante
  Rueda          desplazar tarjetas largas"""

_HELP_INTERVIEW_EN = """

Interview mode shortcuts:
  [ / ] or Tab   previous / next tab
  PgUp / PgDn    previous / next card
  1-9            jump to card N
  S              toggle full card / beat stepper view
  Space          next beat (Shift+Space: previous)
  T              reset answer timer
  V              toggle voice beat tracking
  H              instantly hide / show notch
  Mouse wheel    scroll tall cards"""

# Cada clave mapea a (español, inglés).
TEXTS: dict[str, tuple[str, str]] = {
    "sample": (_SAMPLE_ES, _SAMPLE_EN),
    "section.default": ("Sección {n}", "Section {n}"),
    "cli.usage": (
        "Uso: subvoz [--start] [--version]\n  --start   abre el prompter directamente",
        "Usage: subvoz [--start] [--version]\n  --start   open the prompter directly",
    ),
    "help.body": (_HELP_ES, _HELP_EN),
    "help.interview": (_HELP_INTERVIEW_ES, _HELP_INTERVIEW_EN),
    "help.title": ("Ayuda de Subvoz", "Subvoz Help"),
    "help.remote": (
        "\n\nControl remoto: abre en tu teléfono\n{url}",
        "\n\nRemote control: open on your phone\n{url}",
    ),
    "help.remote_error": (
        "\n\nControl remoto no disponible:\n{err}",
        "\n\nRemote control unavailable:\n{err}",
    ),
    "editor.placeholder": (
        "Escribe o pega tu guion aquí. Usa # Título para crear secciones.",
        "Write or paste your script here. Use # Title to create sections.",
    ),
    "toolbar.main": ("Principal", "Main"),
    "action.start": ("▶ Iniciar prompter", "▶ Start prompter"),
    "action.start_interview": ("▶ Iniciar HUD", "▶ Start HUD"),
    "action.stop": ("■ Detener", "■ Stop"),
    "mode.teleprompter": ("Teleprompter", "Teleprompter"),
    "mode.interview": ("Entrevista", "Interview"),
    "action.open": ("Abrir…", "Open…"),
    "action.save": ("Guardar", "Save"),
    "action.save_as": ("Guardar como…", "Save as…"),
    "action.settings": ("Ajustes", "Settings"),
    "action.remote": ("Remoto", "Remote"),
    "action.help": ("Ayuda", "Help"),
    "file.open_title": ("Abrir guion", "Open script"),
    "file.open_filter": ("Texto (*.txt *.md);;Todos (*)", "Text (*.txt *.md);;All (*)"),
    "file.save_title": ("Guardar guion", "Save script"),
    "file.save_default": ("guion.md", "script.md"),
    "file.save_filter": ("Markdown (*.md);;Texto (*.txt)", "Markdown (*.md);;Text (*.txt)"),
    "file.open_error": (
        "No se pudo abrir {path}: {err}",
        "Could not open {path}: {err}",
    ),
    "file.save_error": (
        "No se pudo guardar {path}: {err}",
        "Could not save {path}: {err}",
    ),
    "status.saved": ("Guardado en {path}", "Saved to {path}"),
    "status.no_mic": (
        "Micrófono no disponible, avance a velocidad fija: {err}",
        "Microphone unavailable, scrolling at fixed speed: {err}",
    ),
    "status.words_fallback": (
        "Seguimiento por palabras no disponible, avance por volumen: {err}",
        "Word tracking unavailable, falling back to volume: {err}",
    ),
    "status.beats_fallback": (
        "Seguimiento de puntos por voz no disponible, modo manual: {err}",
        "Voice beat tracking unavailable, using manual mode: {err}",
    ),
    "status.summary": (
        "{words} palabras · ~{mins:.1f} min a 140 ppm · {n} secciones",
        "{words} words · ~{mins:.1f} min at 140 wpm · {n} sections",
    ),
    "status.remote": (" · Remoto: {url}", " · Remote: {url}"),
    "status.remote_error": (" · Error remoto: {err}", " · Remote error: {err}"),
    "status.no_audio": (" · Sin audio (instala PortAudio)", " · No audio (install PortAudio)"),
    "emoji.unavailable": (
        "no se pueden mostrar emoji en color en este sistema",
        "color emoji cannot be displayed on this system",
    ),
    "settings.title": ("Ajustes de Subvoz", "Subvoz Settings"),
    "settings.language": ("Idioma", "Language"),
    "settings.app_mode": ("Modo de aplicación", "App mode"),
    "settings.interview_view": ("Vista de entrevista", "Interview view"),
    "settings.interview_view_card": ("Tarjeta completa", "Full card"),
    "settings.interview_view_stepper": ("Paso a paso (S → T → A → R)", "Beat stepper (S → T → A → R)"),
    "settings.interview_target": ("Tiempo objetivo (entrevista)", "Target answer time (interview)"),
    "settings.mode": ("Modo", "Mode"),
    "settings.mode_notch": ("Notch (franja bajo la cámara)", "Notch (strip under the camera)"),
    "settings.mode_floating": ("Ventana flotante", "Floating window"),
    "settings.screen": ("Pantalla", "Screen"),
    "settings.screen_auto": ("Automática (pantalla principal)", "Automatic (primary screen)"),
    "settings.screen_primary": (" (principal)", " (primary)"),
    "settings.screen_disconnected": ("{name} (no conectada)", "{name} (disconnected)"),
    "settings.camera": ("Posición de la cámara", "Camera position"),
    "settings.cam_center": ("Centro", "Center"),
    "settings.cam_left": ("Izquierda", "Left"),
    "settings.cam_right": ("Derecha", "Right"),
    "settings.cam_custom": ("Personalizada", "Custom"),
    "settings.cam_tooltip": (
        "0 % = borde izquierdo, 100 % = borde derecho.\nEn el prompter también puedes usar ← / →.",
        "0 % = left edge, 100 % = right edge.\nIn the prompter you can also use ← / →.",
    ),
    "settings.panel": ("Panel", "Panel"),
    "settings.panel_below": ("Bajo el panel superior (recomendado)", "Below top panel (recommended)"),
    "settings.panel_over": (
        "Sobre el panel (si el panel se oculta solo)",
        "Over panel (for auto-hiding panels)",
    ),
    "settings.panel_detected": ("Panel superior detectado: {h} px", "Top panel detected: {h} px"),
    "settings.panel_none": (
        "No se detectó un panel en el borde superior de esta pantalla.",
        "No panel detected at the top edge of this screen.",
    ),
    "settings.notch_size": ("Tamaño del notch", "Notch size"),
    "settings.notch_w_suffix": (" % del ancho", " % of width"),
    "settings.notch_h_suffix": (" px de alto", " px height"),
    "settings.font_size": ("Tamaño de letra", "Font size"),
    "settings.text_color": ("Color del texto", "Text color"),
    "settings.bg_opacity": ("Opacidad del fondo", "Background opacity"),
    "settings.speed": ("Velocidad por defecto", "Default speed"),
    "settings.voice": ("Voz", "Voice"),
    "settings.voice_check": ("Avanzar solo mientras hablo", "Scroll only while speaking"),
    "settings.voice_unavail": (
        "Seguimiento por voz no disponible (falta PortAudio)",
        "Voice tracking unavailable (PortAudio missing)",
    ),
    "settings.voice_mode": ("Modo de voz", "Voice mode"),
    "settings.voice_mode_volume": ("Por volumen", "By volume"),
    "settings.voice_mode_words": ("Por palabras (sin conexión)", "By words (offline)"),
    "settings.speech_lang": ("Idioma de voz", "Speech language"),
    "settings.speech_lang_auto": ("Automático (según interfaz)", "Automatic (match interface)"),
    "settings.model": ("Modelo de voz", "Speech model"),
    "settings.model_no_engine": ("Motor sherpa-onnx no instalado", "sherpa-onnx engine not installed"),
    "settings.model_ready": ("Instalado · {name}", "Installed · {name}"),
    "settings.model_missing": ("No descargado · {name}", "Not downloaded · {name}"),
    "settings.model_download": ("Descargar ({size} MB)", "Download ({size} MB)"),
    "settings.model_cancel": ("Cancelar descarga", "Cancel download"),
    "settings.model_delete": ("Eliminar", "Delete"),
    "settings.model_downloading": ("Descargando… {progress}", "Downloading… {progress}"),
    "settings.model_cancelled": ("Descarga cancelada", "Download cancelled"),
    "settings.model_error": ("Error: {err}", "Error: {err}"),
    "settings.sensitivity": ("Sensibilidad del micrófono", "Microphone sensitivity"),
    "settings.calib_btn": ("Calibrar con 3 s de silencio", "Calibrate with 3 s of silence"),
    "settings.calib_tooltip": (
        "Mide el ruido de fondo (ventilador, teclado, calle) y ajusta la sensibilidad.",
        "Measures background noise (fan, keyboard, street) and adjusts sensitivity.",
    ),
    "settings.mic": ("Micrófono", "Microphone"),
    "settings.mic_default": ("Predeterminado del sistema", "System default"),
    "settings.mic_disconnected": ("{name} (no conectado)", "{name} (disconnected)"),
    "settings.countdown": ("Cuenta regresiva", "Countdown"),
    "settings.hover": ("Pausar al pasar el mouse", "Pause on mouse hover"),
    "settings.mirror": (
        "Modo espejo (para teleprompter con cristal)",
        "Mirror mode (for beam-splitter glass)",
    ),
    "settings.remote": ("Remoto", "Remote"),
    "settings.remote_check": (
        "Activar control remoto desde el teléfono (Wi-Fi, USB, Bluetooth o Tailscale)",
        "Enable phone remote control (Wi-Fi, USB, Bluetooth, or Tailscale)",
    ),
    "settings.port": ("Puerto", "Port"),
    "settings.remote_transport": ("Transporte", "Transport"),
    "settings.calib_err": (
        "No se pudo abrir el micrófono: {err}",
        "Could not open microphone: {err}",
    ),
    "settings.calib_silence": (
        "Silencio, por favor: midiendo el ruido de fondo…",
        "Silence, please: measuring background noise…",
    ),
    "settings.calib_measuring": ("Midiendo… {left}", "Measuring… {left}"),
    "settings.calib_no_audio": (
        "No llegó audio del micrófono. Revisa que esté conectado y sin silenciar.",
        "No audio received from microphone. Check that it is connected and unmuted.",
    ),
    "settings.calib_noisy": (
        "Hay mucho ruido de fondo: dejé la sensibilidad al mínimo. Usa audífonos con "
        "micrófono o desactiva la voz (V) y avanza a velocidad fija.",
        "Too much background noise: sensitivity set to minimum. Use a headset "
        "microphone or turn off voice tracking (V) for fixed speed.",
    ),
    "settings.calib_done": (
        "Listo: ruido de fondo {noise} %, sensibilidad ajustada a {sens}. Pulsa Aceptar para guardar.",
        "Done: background noise {noise} %, sensitivity set to {sens}. Click OK to save.",
    ),
    "btn.ok": ("Aceptar", "OK"),
    "btn.cancel": ("Cancelar", "Cancel"),
    "prompter.menu_pause": ("Pausar / reanudar (Espacio)", "Pause / resume (Space)"),
    "prompter.menu_restart": ("Desde el inicio (Inicio)", "Back to start (Home)"),
    "prompter.menu_section": ("Ir a sección", "Jump to section"),
    "prompter.menu_tab": ("Cambiar pestaña", "Switch tab"),
    "prompter.menu_card": ("Ir a tarjeta", "Jump to card"),
    "prompter.menu_hide": ("Ocultar / mostrar (H)", "Hide / show (H)"),
    "prompter.menu_view": ("Vista tarjeta / paso a paso (S)", "Toggle full card / beat stepper (S)"),
    "prompter.menu_beat_next": ("Siguiente punto (Espacio)", "Next beat (Space)"),
    "prompter.menu_beat_prev": ("Punto anterior (Shift+Espacio)", "Previous beat (Shift+Space)"),
    "prompter.menu_timer_reset": ("Reiniciar temporizador (T)", "Reset answer timer (T)"),
    "prompter.menu_mode": ("Cambiar modo notch / flotante (N)", "Toggle notch / floating mode (N)"),
    "prompter.menu_mirror": ("Espejo (M)", "Mirror (M)"),
    "prompter.menu_close": ("Cerrar (Esc)", "Close (Esc)"),
    "prompter.status_voice": (" · voz", " · voice"),
    "prompter.status_words": ("palabras", "words"),
    "prompter.status_no_mic": (" · sin micrófono", " · no mic"),
    "prompter.status_hover": (" · pausa (mouse)", " · paused (mouse)"),
    "prompter.status_interview": ("{tab} · {card}/{total}", "{tab} · {card}/{total}"),
    "prompter.status_interview_stepper": (
        "{tab} · {card}/{total} · {beat}/{beats}",
        "{tab} · {card}/{total} · {beat}/{beats}",
    ),
    "prompter.status_interview_empty": ("{tab} · 0/0", "{tab} · 0/0"),
    "prompter.status_beats_voice": (" · voz {done}/{total}", " · voice {done}/{total}"),
    "interview.tab_default": ("Pestaña {n}", "Tab {n}"),
    "interview.card_default": ("Tarjeta {n}", "Card {n}"),
    "interview.editor_placeholder": (
        "Usa # Título [etiqueta1, etiqueta2] para crear tarjetas. Usa S:, T:, A:, R: para historias STAR.",
        "Use # Title [tag1, tag2] to create cards. Use S:, T:, A:, R: for STAR stories.",
    ),
    "interview.tab_add": ("+ Pestaña", "+ Tab"),
    "interview.tab_rename": ("Renombrar pestaña", "Rename tab"),
    "interview.tab_delete": ("Eliminar pestaña", "Delete tab"),
    "interview.tab_add_prompt": ("Nombre de la nueva pestaña:", "New tab name:"),
    "interview.tab_rename_prompt": ("Nuevo nombre de la pestaña:", "New tab name:"),
    "interview.tab_new_default": ("Nueva pestaña", "New tab"),
    "interview.star_add": ("+ Historia STAR", "+ STAR story"),
    "interview.star_dialog_title": ("Nueva historia STAR", "New STAR story"),
    "interview.star_title": ("Título", "Title"),
    "interview.star_title_ph": ("Ej. Desacuerdo técnico con Producto", "e.g. Scope disagreement with PM"),
    "interview.star_tags": ("Etiquetas", "Tags"),
    "interview.star_tags_ph": ("conflicto, liderazgo, ownership", "conflict, leadership, ownership"),
    "interview.star_s": ("S — Situación", "S — Situation"),
    "interview.star_t": ("T — Tarea", "T — Task"),
    "interview.star_a": ("A — Acción", "A — Action"),
    "interview.star_r": ("R — Resultado", "R — Result"),
    "interview.star_default_title": ("Historia STAR", "STAR Story"),
    "interview.star_ph_s": ("Contexto y problema clave.", "Context and key problem."),
    "interview.star_ph_t": ("Objetivo o responsabilidad concreta.", "Concrete goal or responsibility."),
    "interview.star_ph_a": ("Acciones clave que lideraste.", "Key actions you led."),
    "interview.star_ph_r": ("Resultado medible y aprendizaje.", "Measurable result and takeaway."),
    "interview.tag_label": ("Competencias:", "Competencies:"),
    "interview.tag_all": ("Todas las etiquetas ({n})", "All tags ({n})"),
    "interview.tag_none": ("Sin etiquetas", "No tags"),
    "interview.tag_jump": ("Ir", "Jump"),
    "interview.file_open_title": ("Abrir mazo o Markdown", "Open deck or Markdown"),
    "interview.file_open_filter": (
        "Mazo / Markdown (*.json *.md *.txt);;Todos (*)",
        "Deck / Markdown (*.json *.md *.txt);;All (*)",
    ),
    "interview.file_save_title": ("Guardar mazo de entrevista", "Save interview deck"),
    "interview.file_save_default": ("entrevista.json", "interview_deck.json"),
    "interview.file_save_filter": ("Mazo de entrevista (*.json)", "Interview deck (*.json)"),
    "interview.status_summary": (
        "Entrevista · {tabs} pestañas · {cards} tarjetas",
        "Interview · {tabs} tabs · {cards} cards",
    ),
    "interview.empty_card": (
        "Sin tarjetas en esta pestaña. Añade un título con # en el editor.",
        "No cards in this tab. Add a # heading in the editor.",
    ),
    "remote.title": ("Subvoz remoto", "Subvoz remote"),
    "remote.heading": ("Subvoz · control remoto", "Subvoz · remote control"),
    "remote.toggle": ("⏯ Pausa / seguir", "⏯ Pause / resume"),
    "remote.prev": ("⏮ Sección", "⏮ Section"),
    "remote.next": ("Sección ⏭", "Section ⏭"),
    "remote.slower": ("− Lento", "− Slower"),
    "remote.faster": ("+ Rápido", "+ Faster"),
    "remote.back": ("↑ Retroceder", "↑ Back"),
    "remote.fwd": ("↓ Avanzar", "↓ Forward"),
    "remote.restart": ("↺ Desde el inicio", "↺ Back to start"),
    "remote.hide": ("👁 Ocultar notch", "👁 Hide notch"),
    "remote.show": ("👁 Mostrar notch", "👁 Show notch"),
    "remote.timer_reset": ("↺ Tiempo", "↺ Timer"),
    "remote.beat_prev": ("⏮ Punto", "⏮ Beat"),
    "remote.beat_next": ("Punto ⏭", "Beat ⏭"),
    "remote.st_beat": ("Punto ", "Beat "),
    "remote.st_voice_beats": ("voz", "voice"),
    "remote.prev_card": ("⏮ Tarjeta", "⏮ Card"),
    "remote.next_card": ("Tarjeta ⏭", "Card ⏭"),
    "remote.search_placeholder": ("Filtrar por título o etiqueta…", "Filter by title or tag…"),
    "remote.no_cards": ("Sin tarjetas coincidentes", "No matching cards"),
    "remote.st_interview": ("Entrevista", "Interview"),
    "remote.st_hidden": ("Oculto", "Hidden"),
    "remote.st_visible": ("Visible", "Visible"),
    "remote.st_paused": ("En pausa", "Paused"),
    "remote.st_running": ("Corriendo", "Running"),
    "remote.st_closed": ("Prompter cerrado", "Prompter closed"),
    "remote.st_speed": (" · velocidad ", " · speed "),
    "remote.st_disconnected": ("Sin conexión con Subvoz", "Disconnected from Subvoz"),
    "remote.port_error": (
        "No se pudo abrir el puerto {port}: {err}",
        "Could not open port {port}: {err}",
    ),
    "remote.transport_auto": ("Automático", "Automatic"),
    "remote.transport_lan": ("LAN / Wi-Fi", "LAN / Wi-Fi"),
    "remote.transport_usb": ("Anclaje USB", "USB Tethering"),
    "remote.transport_bluetooth": ("Bluetooth PAN", "Bluetooth PAN"),
    "remote.transport_tailscale": ("Tailscale", "Tailscale"),
    "remote_dlg.title": ("Control remoto desde el teléfono", "Phone Remote Control"),
    "remote_dlg.status_active": ("Servidor activo en el puerto {port}", "Server active on port {port}"),
    "remote_dlg.status_disabled": ("El control remoto está desactivado.", "Remote control is disabled."),
    "remote_dlg.status_error": ("No se pudo iniciar: {err}", "Could not start: {err}"),
    "remote_dlg.enable": ("Activar control remoto", "Enable remote control"),
    "remote_dlg.transport": ("Transporte", "Transport"),
    "remote_dlg.no_interfaces": ("Sin interfaces de red activas", "No active network interfaces"),
    "remote_dlg.preferred_fallback": (
        "El transporte preferido ({preferred}) no está activo; mostrando {active}.",
        "Preferred transport ({preferred}) is not active; showing {active}.",
    ),
    "remote_dlg.hotspot_badge": ("punto de acceso", "hotspot"),
    "remote_dlg.qr_placeholder_off": ("Control remoto desactivado", "Remote control disabled"),
    "remote_dlg.qr_placeholder_error": ("Servidor no disponible", "Server unavailable"),
    "remote_dlg.qr_placeholder_none": ("Sin dirección alcanzable", "No reachable address"),
    "remote_dlg.url": ("URL", "URL"),
    "remote_dlg.copy_url": ("Copiar URL", "Copy URL"),
    "remote_dlg.copied": ("Copiado", "Copied"),
    "remote_dlg.refresh": ("Actualizar", "Refresh"),
    "remote_dlg.firewall": ("Firewall (ufw)", "Firewall (ufw)"),
    "remote_dlg.copy_cmd": ("Copiar", "Copy"),
    "remote_dlg.tip_lan": (
        "Abre o escanea el QR con tu teléfono en la misma Wi-Fi. Si el router aísla clientes, "
        "conecta por Anclaje USB, Bluetooth PAN o Tailscale y pulsa Actualizar.",
        "Open or scan the QR from your phone on the same Wi-Fi. If your router isolates clients, "
        "connect via USB Tethering, Bluetooth PAN, or Tailscale and click Refresh.",
    ),
    "remote_dlg.tip_hotspot": (
        "Punto de acceso / anclaje de teléfono detectado ({subnet}). "
        "Permite ese rango en ufw si el teléfono no carga la página.",
        "Phone hotspot / tether detected ({subnet}). "
        "Allow this subnet in ufw if the page does not load on your phone.",
    ),
    "remote_dlg.tip_dual_link": (
        "Para mantener las videollamadas en tu Wi-Fi y usar {transport} solo para Subvoz:\n"
        "nmcli connection modify \"<conexión>\" ipv4.never-default yes",
        "To keep video calls on your Wi-Fi while using {transport} only for Subvoz:\n"
        "nmcli connection modify \"<connection>\" ipv4.never-default yes",
    ),
    "remote_dlg.tip_tailscale": (
        "Tailscale activo ({iface}). Asegúrate de tener Tailscale activado en tu teléfono y en este equipo.",
        "Tailscale active ({iface}). Make sure Tailscale is enabled on both your phone and this computer.",
    ),
    "remote_dlg.tip_disabled": (
        "Activa el control remoto para generar un código QR y conectar tu teléfono por "
        "Wi-Fi, Anclaje USB, Bluetooth PAN o Tailscale.",
        "Enable remote control to generate a QR code and connect your phone over "
        "Wi-Fi, USB Tethering, Bluetooth PAN, or Tailscale.",
    ),
    "remote_dlg.tip_no_iface": (
        "No se detectó ninguna red local. Conecta Wi-Fi, Anclaje USB, Bluetooth PAN o Tailscale y pulsa Actualizar.",
        "No local network detected. Connect Wi-Fi, USB Tethering, Bluetooth PAN, or Tailscale and click Refresh.",
    ),
    "remote_dlg.close": ("Cerrar", "Close"),
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    es, en = TEXTS[key]
    text = en if lang == "en" else es
    return text.format(**kwargs) if kwargs else text
