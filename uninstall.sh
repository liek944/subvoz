#!/usr/bin/env bash
# Desinstala Subvoz de tu usuario. Con --purge borra también tu configuración, guion y mazo.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/subvoz"
rm -f "$HOME/.local/bin/subvoz" "$DATA/applications/subvoz.desktop" \
      "$DATA/icons/hicolor/scalable/apps/subvoz.svg"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" || true
if [ "${1:-}" = "--purge" ]; then
  rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/subvoz"
  echo "Subvoz desinstalado (configuración, guion y mazo borrados)."
else
  echo "Subvoz desinstalado. Tu configuración y datos siguen en ${XDG_CONFIG_HOME:-$HOME/.config}/subvoz"
  echo "(usa --purge para borrarlos)."
fi
