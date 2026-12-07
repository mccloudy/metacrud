#!/bin/sh
set -eu
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -f "$HOME/.local/bin/imprint" "$DATA/nautilus/scripts/Show metadata" \
      "$DATA/nemo/actions/imprint.nemo_action" "$DATA/kio/servicemenus/imprint.desktop" \
      "$DATA/bash-completion/completions/imprint" "$DATA/zsh/site-functions/_imprint" \
      "$DATA/man/man1/imprint.1" "$DATA/man/man7/imprint-guide.7" \
      "$DATA/man/man7/imprint-examples.7"
rm -rf "$DATA/imprint"
# Take the removed manual pages out of the whatis index as well.
if [ -d "$DATA/man" ] && command -v mandb >/dev/null; then
    mandb -q "$DATA/man" || echo "Note: mandb could not update the index in $DATA/man." >&2
fi
echo "Removed."
