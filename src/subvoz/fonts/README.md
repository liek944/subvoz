# Fuente de emoji incluida

`SubvozEmoji.ttf` es [Noto Color Emoji](https://github.com/googlefonts/noto-emoji) en formato CBDT
(mapas de bits), tomada del paquete `google-noto-color-emoji-fonts-20241008-2.fc42` de Fedora 42.
Licencia: SIL Open Font License 1.1 (`OFL.txt`).

Única modificación: la familia se renombró a «Subvoz Emoji» (tabla `name`, IDs 1, 3, 4 y 6) con
fontTools, para que no choque con la Noto Color Emoji del sistema. Subvoz solo la carga cuando el Qt
incluido no puede dibujar la fuente de emoji del sistema (por ejemplo, la versión COLRv1 de Fedora 43+);
ver `src/subvoz/emoji.py`.
