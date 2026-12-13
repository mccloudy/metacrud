#!/bin/sh
# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Install imprint for the current user on Linux: the command, its manual
# pages, Tab completion for bash and zsh, and a right-click "Show metadata"
# entry for GNOME Files (Nautilus), Nemo and KDE Dolphin.
# Nothing is installed system-wide.  Run uninstall.sh to remove it all.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PYZ="$HERE/../../dist/imprint.pyz"
MAN="$HERE/../../dist/man"
[ -f "$PYZ" ] || { echo "dist/imprint.pyz not found; run: python3 build.py" >&2; exit 1; }
[ -f "$MAN/man1/imprint.1" ] || { echo "dist/man not found; run: python3 build.py" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin"

# Remove an installation made under the tool's former name, to avoid two menu entries.
OLD=filemeta
rm -f "$BIN/$OLD" "$DATA/nemo/actions/$OLD.nemo_action" "$DATA/kio/servicemenus/$OLD.desktop"
rm -rf "$DATA/$OLD"
mkdir -p "$DATA/imprint" "$BIN"
cp "$PYZ" "$DATA/imprint/imprint.pyz"

cat > "$BIN/imprint" <<WRAP
#!/bin/sh
exec python3 "$DATA/imprint/imprint.pyz" "\$@"
WRAP
chmod +x "$BIN/imprint"

# Manual pages: `man imprint`, `man imprint-guide`, `man imprint-examples`,
# `man imprint-licenses`.
# This is the per-user counterpart of /usr/share/man; man searches it by
# itself when $BIN is on PATH.
mkdir -p "$DATA/man/man1" "$DATA/man/man7"
cp "$MAN"/man1/imprint*.1 "$DATA/man/man1/"
cp "$MAN"/man7/imprint*.7 "$DATA/man/man7/"
# Index them so that `whatis imprint` and `apropos metadata` find the pages
# too.  Reading a page with man does not need the index.
if command -v mandb >/dev/null; then
    mandb -q "$DATA/man" || echo "Note: mandb could not index $DATA/man; 'man imprint' still works." >&2
fi

# The example set: a commented imprint.conf, a template and a vocabulary to
# read and copy from.  It is not in use where it lies.  A copy already there
# is left alone, in case it has been edited.
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/imprint"
[ -e "$CONFIG/examples" ] || "$BIN/imprint" config --example "$CONFIG/examples"

# Tab completion.  bash loads this folder by itself where the bash-completion
# package is installed; zsh needs the folder on its fpath (see the note below).
mkdir -p "$DATA/bash-completion/completions" "$DATA/zsh/site-functions"
"$BIN/imprint" completion bash > "$DATA/bash-completion/completions/imprint"
"$BIN/imprint" completion zsh > "$DATA/zsh/site-functions/_imprint"

# GNOME Files: appears under right-click > Scripts > Show metadata
mkdir -p "$DATA/nautilus/scripts"
cat > "$DATA/nautilus/scripts/Show metadata" <<WRAP
#!/bin/sh
for f in "\$@"; do "$BIN/imprint" gui "\$f" & done
WRAP
chmod +x "$DATA/nautilus/scripts/Show metadata"

# Nemo (Cinnamon)
mkdir -p "$DATA/nemo/actions"
cat > "$DATA/nemo/actions/imprint.nemo_action" <<WRAP
[Nemo Action]
Name=Show metadata
Comment=View and edit metadata embedded in this file
Exec=$BIN/imprint gui %F
Selection=s
Extensions=nodirs;
WRAP

# KDE Dolphin
mkdir -p "$DATA/kio/servicemenus"
cat > "$DATA/kio/servicemenus/imprint.desktop" <<WRAP
[Desktop Entry]
Type=Service
MimeType=application/octet-stream;all/allfiles;
Actions=imprintShow

[Desktop Action imprintShow]
Name=Show metadata
Icon=document-properties
Exec=$BIN/imprint gui %f
WRAP
chmod +x "$DATA/kio/servicemenus/imprint.desktop"

echo "imprint installed in $BIN"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "note: $BIN is not on your PATH" >&2 ;; esac
python3 -c "import tkinter" 2>/dev/null || echo "note: Tkinter not found; the window needs it" >&2
