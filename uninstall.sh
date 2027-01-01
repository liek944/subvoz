#!/usr/bin/env bash
# Desinstala Subvoz de tu usuario. Con --purge borra también configuración, guion, mazo, modelos y registros.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}"
rm -rf "$DATA/subvoz/venv"
rm -f "$HOME/.local/bin/subvoz" "$DATA/applications/subvoz.desktop" \
      "$DATA/icons/hicolor/scalable/apps/subvoz.svg"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" || true
if [ "${1:-}" = "--purge" ]; then
  rm -rf "$DATA/subvoz/models" "$CONFIG/subvoz" "$STATE/subvoz"
  rmdir "$DATA/subvoz" 2>/dev/null || true
  echo "Subvoz desinstalado (configuración, guion, mazo, modelos y registros borrados)."
else
  rmdir "$DATA/subvoz" 2>/dev/null || true
  echo "Subvoz desinstalado. Tu configuración sigue en $CONFIG/subvoz y los modelos en $DATA/subvoz/models"
  echo "(usa --purge para borrarlos)."
fi
