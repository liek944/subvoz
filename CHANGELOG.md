# Cambios

## Sin publicar

- **Modo Entrevista — seguimiento de puntos por voz sin conexión**: al activar el modo *Por palabras (sin conexión)* (`sherpa-onnx`), Mirada marca con `✓` cada punto STAR o viñeta conforme hablas de forma natural con paráfrasis, reutilizando el modelo cargado al cambiar de tarjeta sin recargar, con atajo `V`, indicadores de progreso en vivo en el notch y en el control remoto del teléfono, y respaldo automático a modo manual si falta micrófono, motor o modelo.
- **Modo Entrevista — constructor STAR, matriz de competencias, paso a paso y temporizador**: botón *+ Historia STAR* y filtro transversal por etiquetas de competencia en el editor; vista paso a paso (`S`, `Espacio` / `Shift+Espacio`) que enfoca un punto `S / T / A / R` a la vez; temporizador de respuesta configurable (`30–600 s`, alertas al 75 % y 100 %, reinicio con `T` o al cambiar tarjeta); y chips de etiquetas entre pestañas (`card_jump`), paso de puntos (`beat_next`/`beat_prev`) y reinicio de tiempo (`timer_reset`) en el control remoto.
- **Modo Entrevista (dual-mode)**: nuevo modo *Entrevista* junto al teleprompter clásico (selector en barra de herramientas y Ajustes) con editor de pestañas múltiples (`~/.config/mirada/interview_deck.json`, guardado atómico `0600`), tarjetas aisladas en el notch con formato STAR (`S:`/`T:`/`A:`/`R:`) y etiquetas `[etiqueta]`, ocultado instantáneo (`H` o remoto), atajos (`[`/`]`/`Tab` para pestañas, `RePág`/`AvPág`/`1-9` para tarjetas) y control remoto en el teléfono con selector de pestañas y búsqueda en vivo.
- **macOS (experimental)**: el notch puede ponerse sobre la barra de menú y ya no desaparece al cambiar de app. Instalación con `uv tool install` o `pipx`; ver el README.
- **Control remoto con VPN**: muestra la IP de la red local (Wi-Fi/Ethernet) en lugar del túnel VPN (Tailscale, WireGuard) o puentes virtuales cuando hay una VPN activa.
- **Emoji en color** en el prompter y en el editor, por ejemplo como recordatorios visuales (🙂 sonreír, ⏸️ pausa). En Fedora 43+ y otros sistemas con la fuente de emoji COLRv1 salían como espacios en blanco: el Qt incluido no sabe dibujar ese formato. Ahora Mirada lo detecta al arrancar y usa una copia incluida de Noto Color Emoji (OFL-1.1); donde los emoji del sistema ya funcionan no cambia nada.
- **Registro de fallos**: si Mirada se cierra por un error interno, la traza queda en `~/.local/state/mirada/crash.log`, para poder adjuntarla en un *issue*.
- Requiere PySide6 6.9 o superior (los instaladores ya lo traen).
- **Seguimiento por palabras sin conexión (opcional)**: nuevo modo *Por palabras (sin conexión)* en Ajustes mediante `sherpa-onnx` (`pip install 'mirada[speech]'` o `bash install.sh --speech`), que alinea el texto hablado con el guion ignorando ruidos de fondo o comentarios fuera de guion y mantiene el modo *Por volumen* como opción predeterminada y respaldo automático.
- **Gestor de modelos EN/ES en Ajustes**: descarga bajo demanda de modelos locales de inglés (55 MB) y español (119 MB) en `~/.local/share/mirada/models/` con verificación SHA-256, barra de progreso, cancelación y eliminación.

## 0.5.0 — 2026-12-01

- **Interfaz bilingüe (español / inglés)**: selector de idioma en Ajustes que traduce editor, ajustes, prompter, ayuda y control remoto sin sobreescribir guiones editados.
- **AppImage actualizable**: el AppImage trae información de actualización y cada versión publica su `.zsync`, así que se puede actualizar con [AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate) o Gear Lever descargando solo lo que cambió.
- **Metadatos AppStream** (`io.github.jleiva831.mirada.metainfo.xml`) en el `.deb` y el AppImage: los centros de software y catálogos de AppImage muestran descripción, capturas y versiones.
- **Estabilidad y seguridad**:
  - Guardado atómico de `guion.md` solo cuando hay cambios y avisos claros ante errores al abrir o guardar archivos.
  - Permisos `0600` en `config.json` para proteger el código del control remoto; validación `#RRGGBB` y escape HTML de colores en el prompter.
  - Desconexión limpia de señales de pantalla al cerrar el prompter, protección sin pantalla activa, altura del notch hasta `1200` px y corrección de carrera en la calibración de audio.
  - Cambios de voz/micrófono en Ajustes aplicados en vivo con el prompter abierto, límite de desplazamiento en rueda y remoto, y temporizador remoto activo solo cuando el servidor está encendido.
  - Control remoto: aviso de desconexión en el teléfono y errores de puerto mostrados como error en lugar de URL.
  - Degradado inferior del prompter dibujado con un único `QLinearGradient` recortado a las esquinas redondeadas.
- El lanzador ya no declara dos categorías principales, que podían hacer aparecer Mirada dos veces en el menú.

## 0.4.1 — 2026-11-26

- **Instaladores**: paquete `.deb` (Debian 12+ / Ubuntu 22.04+) y **AppImage** (x86_64), con Python y Qt incluidos; no hace falta instalar nada más. Se adjuntan a cada versión en GitHub. Gracias a @Pdzly (#1).

## 0.4.0 — 2026-11-26

- **Calibración de ruido**: en Ajustes, el botón *Calibrar con 3 s de silencio* mide el ruido de fondo (ventilador, teclado, calle) y ajusta la sensibilidad sola. Ignora clics aislados y avisa si hay demasiado ruido para usar la voz.

## 0.3.0 — 2026-11-25

- El notch se pone **bajo el panel superior** (KDE, GNOME, XFCE…) en vez de quedar tapado por él. Opción *Sobre el panel* para paneles que se ocultan solos.
- **Elegir pantalla** en Ajustes, para notebooks con monitor externo. Si el monitor se desconecta, vuelve a la principal.
- **Posición de la cámara**: centro, izquierda, derecha o porcentaje exacto; ajuste fino con ← / → en el prompter.
- El ancho del notch es un **porcentaje de la pantalla**, así que se ve igual de proporcionado en cualquier resolución.
- Se reubica solo al cambiar la resolución, el panel o los monitores.
- Una ventana flotante que quedó fuera de pantalla (monitor desconectado) vuelve a una pantalla visible.
- **Ahorro de batería**: menos redibujos por segundo mientras está en pausa.
- Nota: la opción antigua `notch_width` (px) se reemplaza por `notch_width_pct`; el ancho vuelve al valor por defecto.

## 0.2.0 — 2026-11-25

- Código abierto con licencia MIT; Qt pasa de PyQt6 a PySide6 (LGPL).
- Código separado en módulos e instalable como paquete (`pip`, `pipx`, `uv`).
- Configuración validada al cargar: un archivo dañado ya no impide abrir Mirada.
- Guardado atómico de la configuración.
- Control remoto: código secreto más largo, comparación en tiempo constante y solo comandos conocidos.
- Instalador: se corrige el falso aviso de bibliotecas faltantes; se agrega `uninstall.sh` e icono propio.
- Opciones `--version` y `--help`.
- Tests e integración continua en GitHub Actions.

## 0.1.0

- Primera versión: modo notch y flotante, seguimiento por voz, secciones y control remoto.
