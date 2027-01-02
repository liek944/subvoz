# Cambios

## Sin publicar

- **Control remoto multi-transporte y código QR**: nuevo diálogo **Remoto** en la barra de herramientas con código QR escaneable (zona tranquila blanca de 4 módulos en Python puro, sin dependencias externas), selector de transporte en vivo (**LAN / Wi-Fi**, **Anclaje USB**, **Bluetooth PAN** y **Tailscale**), copia de URL en un clic, actualización automática solo mientras el diálogo está abierto y guía contextual copiable de `ufw` y doble enlace Wi-Fi (`ipv4.never-default yes`). También añade preferencia de transporte en Ajustes (`remote_transport`).
- **Diálogo de Ajustes compacto y con desplazamiento**: envuelve el formulario en un `QScrollArea` con protección de rueda para combos/selectores (`_ScrollWheelGuard`), filas compactas, ajuste automático a pantallas pequeñas (`800×480` / `1366×768`) y botones Aceptar/Cancelar siempre visibles.

## 0.1.0 — 2026-12-31

Primera versión de **Subvoz** (fork evolucionado de [Mirada](https://github.com/jleiva831/mirada), licencia MIT):

- **Nueva identidad Subvoz**: paquete Python y comando `subvoz`, identificador AppStream `io.github.liek944.subvoz`, lanzador `subvoz.desktop`, nuevo icono `subvoz.svg`, fuente de respaldo `SubvozEmoji.ttf` (Noto Color Emoji, OFL-1.1), variable de entorno `SUBVOZ_WAYLAND=1` y rutas XDG `~/.config/subvoz/`, `~/.local/share/subvoz/models/` y `~/.local/state/subvoz/crash.log`.
- **Migración única no destructiva desde Mirada**: al iniciar por primera vez, si `~/.config/subvoz` no existe aún, copia automáticamente `config.json`, `guion.md` e `interview_deck.json` desde `~/.config/mirada` con permisos `0600`/`0700` (y copia modelos válidos desde `~/.local/share/mirada/models/` al comprobar modelos) sin borrar los datos originales.
- **Modo Entrevista — seguimiento de puntos por voz sin conexión**: al activar el modo *Por palabras (sin conexión)* (`sherpa-onnx`), Subvoz marca con `✓` cada punto STAR o viñeta conforme hablas de forma natural con paráfrasis, reutilizando el modelo cargado al cambiar de tarjeta sin recargar, con atajo `V`, indicadores de progreso en vivo en el notch y en el control remoto del teléfono, y respaldo automático a modo manual si falta micrófono, motor o modelo.
- **Modo Entrevista — constructor STAR, matriz de competencias, paso a paso y temporizador**: botón *+ Historia STAR* y filtro transversal por etiquetas de competencia en el editor; vista paso a paso (`S`, `Espacio` / `Shift+Espacio`) que enfoca un punto `S / T / A / R` a la vez; temporizador de respuesta configurable (`30–600 s`, alertas al 75 % y 100 %, reinicio con `T` o al cambiar tarjeta); y chips de etiquetas entre pestañas (`card_jump`), paso de puntos (`beat_next`/`beat_prev`) y reinicio de tiempo (`timer_reset`) en el control remoto.
- **Modo Entrevista (dual-mode)**: modo *Entrevista* junto al teleprompter clásico (selector en barra de herramientas y Ajustes) con editor de pestañas múltiples (`~/.config/subvoz/interview_deck.json`, guardado atómico `0600`), tarjetas aisladas en el notch con formato STAR (`S:`/`T:`/`A:`/`R:`) y etiquetas `[etiqueta]`, ocultado instantáneo (`H` o remoto), atajos (`[`/`]`/`Tab` para pestañas, `RePág`/`AvPág`/`1-9` para tarjetas) y control remoto en el teléfono con selector de pestañas y búsqueda en vivo.
- **Seguimiento por palabras sin conexión (opcional)**: modo *Por palabras (sin conexión)* en Ajustes mediante `sherpa-onnx` (`pip install 'subvoz[speech]'` o `bash install.sh --speech`), que alinea el texto hablado con el guion ignorando ruidos de fondo o comentarios fuera de guion y mantiene el modo *Por volumen* como opción predeterminada y respaldo automático, con gestor de modelos EN/ES verificados por SHA-256.
- **macOS (experimental)**, **control remoto con VPN** (selección de IP LAN sobre túneles VPN), **emoji en color** (`SubvozEmoji.ttf` CBDT) y **registro de fallos** en `~/.local/state/subvoz/crash.log`. Requiere PySide6 6.9 o superior.

---

## Historial heredado (Mirada)

### Mirada 0.5.0 — 2026-12-01

- **Interfaz bilingüe (español / inglés)**: selector de idioma en Ajustes que traduce editor, ajustes, prompter, ayuda y control remoto sin sobreescribir guiones editados.
- **AppImage actualizable** con `.zsync` y metadatos AppStream.
- **Estabilidad y seguridad**: guardado atómico `0600`, validación `#RRGGBB`, desconexión limpia de señales de pantalla, corrección de carrera en calibración de audio, y degradado inferior recortado con `QLinearGradient`.

### Mirada 0.4.1 — 2026-11-26

- **Instaladores**: paquete `.deb` (Debian 12+ / Ubuntu 22.04+) y **AppImage** (x86_64), con Python y Qt incluidos. Gracias a @Pdzly (#1).

### Mirada 0.4.0 — 2026-11-26

- **Calibración de ruido**: botón *Calibrar con 3 s de silencio* en Ajustes.

### Mirada 0.3.0 — 2026-11-25

- Notch bajo el panel superior, selección de pantalla, posición de la cámara, ancho porcentual y ahorro de batería en pausa.

### Mirada 0.2.0 — 2026-11-25

- Código abierto con licencia MIT, migración a PySide6 (LGPL), configuración validada, guardado atómico y control remoto autenticado.

### Mirada 0.1.0

- Primera versión: modo notch y flotante, seguimiento por voz, secciones y control remoto.
