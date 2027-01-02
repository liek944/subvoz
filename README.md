# Subvoz

**Teleprompter y panel de entrevista bajo la cámara para Linux** (y macOS, [experimental](#macos-experimental)). Muestra tu guion o tus tarjetas de entrevista en una franja pegada al borde superior de la pantalla, justo bajo la cámara, para mantener contacto visual natural mientras hablas — 100 % local y sin conexión.

[English](README.en.md) · Licencia [MIT](LICENSE) · Basado en [Mirada](https://github.com/jleiva831/mirada)

![Subvoz bajo la webcam](docs/img/hero.png)

![Demo: Teleprompter con seguimiento por voz sin conexión y tarjetas STAR de Entrevista](docs/img/demo.gif)

## Características

- **Modo notch:** franja centrada bajo la webcam, siempre encima de las demás ventanas.
- **Modo flotante:** ventana que puedes mover y redimensionar.
- **Seguimiento por voz sin conexión:** avanza mientras hablas — por volumen (por defecto) o por reconocimiento de palabras sin conexión (`sherpa-onnx`, inglés y español); no envía audio a ningún servidor.
- **Secciones:** las líneas que empiezan con `#` se convierten en secciones a las que puedes saltar con `1-9` o `RePág`/`AvPág`.
- **Modo Entrevista (dual):** cambia entre *Teleprompter* y *Entrevista* desde la barra de herramientas o Ajustes para gestionar pestañas de tarjetas aisladas (constructor STAR `S:`/`T:`/`A:`/`R:`, matriz transversal de etiquetas `[conflicto, liderazgo]`, vista completa o paso a paso `S`, temporizador de respuesta con alertas al 75 %/100 %, seguimiento opcional de puntos por voz sin conexión `V` con `sherpa-onnx`), ocultado instantáneo (`H`) y control remoto con pestañas, chips de etiquetas, progreso de puntos y paso de puntos.
- **Control remoto** desde el teléfono por Wi-Fi/LAN, Anclaje USB, Bluetooth PAN o Tailscale con código QR escaneable, copia en un clic y guía contextual de firewall (opcional, autenticado con token, desactivado por defecto).
- **Idioma:** interfaz bilingüe en español e inglés (configurable en **Ajustes**).
- **Migración automática desde Mirada:** si ya tenías datos en `~/.config/mirada` o modelos en `~/.local/share/mirada/models`, Subvoz los copia una sola vez al primer inicio sin borrar los archivos originales.
- Modo espejo, cuenta regresiva, color y tamaño de letra, opacidad, emojis en color.

## Instalar

### Opción 1: paquete .deb o AppImage (recomendado)

Descarga el archivo de la [última versión](https://github.com/liek944/subvoz/releases/latest) (cuando haya una publicada). Ambos traen su propio Python y Qt; no necesitan `pip`. Probados en Debian 12 y 13 y Ubuntu 22.04 y 24.04 (el AppImage, en cualquier distribución con glibc reciente). `apt` descarga solo las bibliotecas del sistema que falten (p. ej. `libxcb-cursor0`), así que necesita acceso a los repositorios de tu distribución.

```bash
# Debian 12+ / Ubuntu 22.04+ / Mint / Pop!_OS
sudo apt install ./subvoz_VERSION_amd64.deb

# cualquier distribución x86_64
chmod +x Subvoz-VERSION-x86_64.AppImage
./Subvoz-VERSION-x86_64.AppImage
```

El `.deb` instala en `/opt/subvoz` y crea el comando `subvoz`; se desinstala con `sudo apt remove subvoz`. El AppImage ya incluye `xcb-cursor` y PortAudio; para el seguimiento por voz el sistema necesita además ALSA (`libasound2`, y `libjack-jackd2-0` en sistemas mínimos), que cualquier escritorio normal ya trae; si tu sistema no tiene FUSE, ejecútalo con `--appimage-extract-and-run`. Para actualizar el AppImage sin bajarlo entero, usa [AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate) o [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever). Para comprobar la descarga: `sha256sum --check --ignore-missing SHA256SUMS`, con el `SHA256SUMS` de la misma versión. Para construirlos tú mismo: `bash packaging/build-deb.sh` y `bash packaging/build-appimage.sh` (resultado en `dist/`; ver `packaging/`).

### Opción 2: instalador

```bash
git clone https://github.com/liek944/subvoz.git
cd subvoz
bash install.sh
```

Instala todo en tu usuario (`~/.local`), sin sudo, y agrega Subvoz al menú de aplicaciones.

### Opción 3: pipx o uv

```bash
pipx install git+https://github.com/liek944/subvoz.git
# o
uv tool install git+https://github.com/liek944/subvoz.git
```

#### Seguimiento por palabras y puntos sin conexión (opcional)

Para que el texto avance solo al pronunciar las palabras del guion — o marque puntos STAR en modo Entrevista — mediante `sherpa-onnx`, instala el extra opcional `speech`:

```bash
bash install.sh --speech
# o con pip:
pip install 'subvoz[speech]'
```

Luego abre **Ajustes → Modo de voz**, elige *Por palabras (sin conexión)* y descarga el modelo de español o inglés desde la misma ventana (los modelos se guardan bajo demanda en `~/.local/share/subvoz/models/`).

### Bibliotecas del sistema

Para el seguimiento por voz hace falta PortAudio, y Qt necesita `xcb-cursor`:

| Distribución | Comando |
|---|---|
| Debian / Ubuntu / Mint / Pop!_OS | `sudo apt install python3-venv libportaudio2 libxcb-cursor0` |
| Fedora | `sudo dnf install portaudio xcb-util-cursor` |
| Arch / Manjaro / CachyOS | `sudo pacman -S portaudio xcb-util-cursor` |
| openSUSE | `sudo zypper install libportaudio2 xcb-util-cursor` |

Sin PortAudio, Subvoz funciona igual, pero avanza a velocidad fija.

### Desinstalar

```bash
bash uninstall.sh            # conserva tu configuración, guion y mazo
bash uninstall.sh --purge    # borra también ~/.config/subvoz
```

### macOS (experimental)

Subvoz funciona en macOS desde el código fuente; todavía no hay una app `.app`. Para instalarlo:

```bash
brew install uv
uv tool install git+https://github.com/liek944/subvoz.git
subvoz
```

`pipx install git+https://github.com/liek944/subvoz.git` también sirve. No hace falta instalar PortAudio: la versión de `sounddevice` para macOS ya lo incluye.

- **Micrófono:** la primera vez, macOS pide permiso para usar el micrófono a la app desde la que abriste Subvoz (Terminal, iTerm…). Si lo rechazaste, actívalo en *Ajustes del Sistema → Privacidad y seguridad → Micrófono*.
- **Control remoto:** si el firewall de macOS está activo, al activar el control remoto aparece *¿Permitir que «Python» acepte conexiones entrantes?* Elige *Permitir*; si no, el teléfono no se puede conectar.
- **Barra de menú:** con *Sobre el panel*, el notch queda encima de la barra de menú, lo más cerca posible de la cámara. Con *Bajo el panel* queda justo debajo.
- En la barra de menú, la app aparece como «Python».

## Uso

1. Abre **Subvoz** desde el menú o ejecuta `subvoz` (`subvoz --start` abre directo el prompter).
2. Elige **Teleprompter** o **Entrevista** en la barra de herramientas.
3. Escribe tu guion (líneas `#` crean secciones) o arma tus pestañas de tarjetas STAR.
4. **▶ Iniciar prompter** (Ctrl+Enter).

| Tecla | Acción |
|---|---|
| Espacio | Pausar / reanudar (Teleprompter) · Siguiente punto (Entrevista; Shift+Espacio: anterior) |
| ↑ / ↓ | Más rápido / más lento |
| RePág / AvPág | Sección / tarjeta anterior o siguiente |
| 1-9 | Saltar a la sección / tarjeta N |
| Inicio | Volver al principio |
| [ / ] o Tab | Pestaña anterior / siguiente (Entrevista) |
| S | Alternar vista tarjeta completa / paso a paso (Entrevista) |
| T | Reiniciar temporizador de respuesta (Entrevista) |
| H | Ocultar / mostrar el notch al instante (Entrevista) |
| V | Activar / desactivar voz |
| N | Alternar modo notch / flotante |
| ← / → | Mover el notch para alinearlo con la cámara (Shift: más rápido) |
| M | Modo espejo |
| + / − | Tamaño de letra |
| Esc | Cerrar el prompter |

- Pasar el mouse sobre el prompter lo pausa. Clic en el icono ⏸ de la esquina para pausar sin dejar el mouse encima.
- Rueda del mouse: desplazamiento manual. Clic derecho: menú con la lista de secciones o pestañas/tarjetas.

### Pantalla, cámara y paneles

En **Ajustes** puedes elegir:

- **Pantalla:** en qué monitor aparece el prompter (útil con un notebook y un monitor externo). Si desconectas ese monitor, Subvoz vuelve a la pantalla principal.
- **Posición de la cámara:** centro, izquierda, derecha o un porcentaje exacto, para webcams externas que no están al centro. También puedes ajustarla con ← / → mientras lees.
- **Panel:** si tu escritorio tiene un panel arriba (KDE, GNOME, XFCE…), el notch se pone justo debajo para que no lo tape. Si tu panel se oculta solo, elige *Sobre el panel*. En macOS, el panel es la barra de menú.
- **Tamaño del notch:** el ancho es un porcentaje de la pantalla, así que se ve proporcionado en un notebook de 1366 px y en un monitor 4K.

Subvoz se reubica sola si cambias la resolución, mueves el panel o conectas otro monitor. Cuando está en pausa redibuja menos veces por segundo para gastar menos batería.

### Control remoto desde el teléfono

En **Ajustes**, activa **Control remoto** (o pulsa **Remoto** en la barra de herramientas). El diálogo **Remoto** muestra un **código QR** escaneable, la URL con token y copia en un clic, actualización en vivo de interfaces y selector de transporte entre **LAN / Wi-Fi**, **Anclaje USB** (iPhone/Android), **Bluetooth PAN** y **Tailscale** (útil si el router del proveedor aísla clientes Wi-Fi). La dirección lleva un código secreto; sin él, el servidor no responde.

Si usas un firewall, el diálogo muestra el comando `ufw` copiable adecuado para la subred o interfaz activa (por ejemplo `192.168.1.0/24`, `172.20.10.0/28` para punto de acceso/anclaje de iPhone, o `in on tailscale0`), además del consejo `nmcli ... ipv4.never-default yes` para mantener las videollamadas en tu Wi-Fi al usar USB/Bluetooth:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 8765 proto tcp
```

El tráfico va por HTTP sin cifrar (salvo sobre Tailscale): úsalo solo en redes de confianza.

## Limitaciones en Linux

- **Wayland:** Subvoz se ejecuta vía XWayland para poder fijarse arriba y quedar sobre otras ventanas. Funciona en GNOME y KDE. Para forzar Wayland nativo: `SUBVOZ_WAYLAND=1 subvoz` (puede perder el «siempre encima»).
- **Compartir pantalla:** Linux no tiene una forma estándar de ocultar una ventana en capturas. Comparte una ventana concreta, no la pantalla completa.
- **Voz:** por defecto usa el modo **Por volumen**, que detecta si hablas según el nivel del micrófono (si hay ruido de fondo, usa **Ajustes → Calibrar con 3 s de silencio** o audífonos). Con el extra opcional `speech` y el modo **Por palabras (sin conexión)**, sigue las palabras reales de tu guion o los puntos de tus tarjetas en español o inglés usando modelos locales en `~/.local/share/subvoz/models/`, evitando avances por ruidos o comentarios fuera de guion.

La configuración, el guion autoguardado (`guion.md`) y el mazo de entrevista (`interview_deck.json`) están en `~/.config/subvoz/`. Los registros de fallos se guardan en `~/.local/state/subvoz/crash.log`.

## Desarrollo

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
ruff check .
pytest
python -m subvoz
```

Lee [CONTRIBUTING.md](CONTRIBUTING.md) antes de enviar cambios.

## Licencia y atribución

[MIT](LICENSE). Subvoz nació como un fork de [Mirada](https://github.com/jleiva831/mirada) (licencia MIT) y evolucionó hacia un panel bilingüe dual de teleprompter y entrevistas con seguimiento de voz sin conexión. Subvoz usa [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/) (LGPL-3.0) y la fuente de respaldo Noto Color Emoji ([OFL-1.1](src/subvoz/fonts/OFL.txt)).
