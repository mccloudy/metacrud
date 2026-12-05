#!/bin/sh
set -eu
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -f "$HOME/.local/bin/imprint" "$DATA/nautilus/scripts/Show metadata" \
      "$DATA/nemo/actions/imprint.nemo_action" "$DATA/kio/servicemenus/imprint.desktop"
rm -rf "$DATA/imprint"
echo "Removed."
