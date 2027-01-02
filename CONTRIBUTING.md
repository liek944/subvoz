# Cómo contribuir

¡Gracias por tu interés! Las contribuciones son bienvenidas: errores, ideas, traducciones y código.

## Reportar un error

Abre un *issue* con:

- Distribución y versión (por ejemplo, Ubuntu 24.04, Fedora 41).
- Escritorio y sesión: GNOME/KDE/otro, Wayland o X11 (`echo $XDG_SESSION_TYPE`).
- Versión de Subvoz (`subvoz --version`).
- Qué hiciste, qué esperabas y qué pasó. Si hay un error en la terminal, pégalo.

## Enviar cambios

1. Haz un *fork* y crea una rama: `git checkout -b mi-mejora`.
2. Prepara el entorno:
   ```bash
   python3 -m venv .venv && . .venv/bin/activate
   pip install -e '.[dev]'
   ```
3. Antes de abrir el *pull request*, comprueba que todo pasa:
   ```bash
   ruff check .
   pytest
   ```
4. Describe qué cambia y por qué. Si cambia la interfaz, agrega una captura.

## Estructura

| Archivo | Contenido |
|---|---|
| `src/subvoz/config.py` | Configuración, validación, migración heredada y utilidades sin Qt |
| `src/subvoz/i18n.py` | Traducciones de la interfaz (español / inglés), sin Qt |
| `src/subvoz/geometry.py` | Cálculo de posición del notch y ventana flotante, sin Qt |
| `src/subvoz/audio.py` | Detección de voz por volumen y captura de audio, sin Qt |
| `src/subvoz/aligner.py` | Tokenización de guion y alineación deslizante de palabras, sin Qt |
| `src/subvoz/speech_models.py` | Catálogo de modelos EN/ES y descarga segura SHA-256, sin Qt |
| `src/subvoz/speech.py` | Seguimiento de palabras sin conexión (`sherpa-onnx`), sin Qt |
| `src/subvoz/interview.py` | Mazos de entrevista, tarjetas STAR/etiquetas y persistencia JSON `0600`, sin Qt |
| `src/subvoz/remote_transports.py` | Descubrimiento y clasificación de transportes locales (`LAN`/`USB`/`Bluetooth`/`Tailscale`), sin Qt |
| `src/subvoz/qr.py` | Codificador QR ISO/IEC 18004 en Python puro (v1–v10, nivel M), sin Qt |
| `src/subvoz/emoji.py` | Detección y fuente de respaldo para emoji en color |
| `src/subvoz/macos.py` | Nivel de ventana nativo en macOS sobre la barra de menú |
| `src/subvoz/interview_ui.py` | Editor multi-pestaña de entrevistas y diálogo de historias STAR |
| `src/subvoz/interview_hud.py` | Renderizado y controles del HUD de tarjetas de entrevista |
| `src/subvoz/remote.py` | Servidor del control remoto |
| `src/subvoz/remote_dialog.py` | Diálogo de conexión remota con código QR, selector de transporte y guía de red |
| `src/subvoz/prompter.py` | Ventana del prompter |
| `src/subvoz/settings.py` | Diálogo de ajustes |
| `src/subvoz/app.py` | Ventana principal y punto de entrada |

## Estilo

- Código y comentarios en español o inglés; mantén el idioma del archivo que editas.
- Líneas de hasta 120 caracteres (lo revisa `ruff`).
- La lógica que no depende de Qt va en funciones pequeñas con tests.
