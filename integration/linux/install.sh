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

# Install metacrud for the current user on Linux: the command, its manual
# pages, Tab completion for bash and zsh, and a right-click "Show metadata"
# entry for GNOME Files (Nautilus), Nemo and KDE Dolphin.
# Nothing is installed system-wide.  Run uninstall.sh to remove it all.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PYZ="$HERE/../../dist/metacrud.pyz"
MAN="$HERE/../../dist/man"
[ -f "$PYZ" ] || { echo "dist/metacrud.pyz not found; run: python3 build.py" >&2; exit 1; }
[ -f "$MAN/man1/metacrud.1" ] || { echo "dist/man not found; run: python3 build.py" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin"

# Remove an installation made under one of the tool's former names, to avoid
# two menu entries.
for OLD in imprint filemeta; do
    rm -f "$BIN/$OLD" "$DATA/nemo/actions/$OLD.nemo_action" \
          "$DATA/kio/servicemenus/$OLD.desktop" \
          "$DATA/bash-completion/completions/$OLD" "$DATA/zsh/site-functions/_$OLD" \
          "$DATA/man/man1/$OLD.1" "$DATA/man/man7/$OLD"-*.7
    rm -rf "$DATA/$OLD"
done
mkdir -p "$DATA/metacrud" "$BIN"
cp "$PYZ" "$DATA/metacrud/metacrud.pyz"

cat > "$BIN/metacrud" <<WRAP
#!/bin/sh
exec python3 "$DATA/metacrud/metacrud.pyz" "\$@"
WRAP
chmod +x "$BIN/metacrud"
# The short name for the same command.
cp "$BIN/metacrud" "$BIN/mcrud"

# Manual pages: `man metacrud` (and `man mcrud`, which shows the same page),
# `man metacrud-guide`, `man metacrud-examples`, `man metacrud-licenses`.
# This is the per-user counterpart of /usr/share/man; man searches it by
# itself when $BIN is on PATH.
mkdir -p "$DATA/man/man1" "$DATA/man/man7"
cp "$MAN"/man1/metacrud*.1 "$MAN"/man1/mcrud.1 "$DATA/man/man1/"
cp "$MAN"/man7/metacrud*.7 "$DATA/man/man7/"
# Index them so that `whatis metacrud` and `apropos metadata` find the pages
# too.  Reading a page with man does not need the index.
if command -v mandb >/dev/null; then
    mandb -q "$DATA/man" || echo "Note: mandb could not index $DATA/man; 'man metacrud' still works." >&2
fi

# The example set: a commented metacrud.conf, a template and a vocabulary to
# read and copy from.  It is not in use where it lies.  A copy already there
# is left alone, in case it has been edited.
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/metacrud"
[ -e "$CONFIG/examples" ] || "$BIN/metacrud" config --example "$CONFIG/examples"

# Tab completion.  bash loads this folder by itself where the bash-completion
# package is installed; zsh needs the folder on its fpath (see the note below).
mkdir -p "$DATA/bash-completion/completions" "$DATA/zsh/site-functions"
"$BIN/metacrud" completion bash > "$DATA/bash-completion/completions/metacrud"
# bash looks for a command's completion in the file of its name.
cp "$DATA/bash-completion/completions/metacrud" "$DATA/bash-completion/completions/mcrud"
"$BIN/metacrud" completion zsh > "$DATA/zsh/site-functions/_metacrud"

# GNOME Files: appears under right-click > Scripts > Show metadata
mkdir -p "$DATA/nautilus/scripts"
cat > "$DATA/nautilus/scripts/Show metadata" <<WRAP
#!/bin/sh
for f in "\$@"; do "$BIN/metacrud" gui "\$f" & done
WRAP
chmod +x "$DATA/nautilus/scripts/Show metadata"

# Nemo (Cinnamon)
mkdir -p "$DATA/nemo/actions"
cat > "$DATA/nemo/actions/metacrud.nemo_action" <<WRAP
[Nemo Action]
Name=Show metadata
Comment=View and edit metadata embedded in this file
Exec=$BIN/metacrud gui %F
Selection=s
Extensions=nodirs;
WRAP

# KDE Dolphin
mkdir -p "$DATA/kio/servicemenus"
cat > "$DATA/kio/servicemenus/metacrud.desktop" <<WRAP
[Desktop Entry]
Type=Service
MimeType=application/octet-stream;all/allfiles;
Actions=metacrudShow

[Desktop Action metacrudShow]
Name=Show metadata
Icon=document-properties
Exec=$BIN/metacrud gui %f
WRAP
chmod +x "$DATA/kio/servicemenus/metacrud.desktop"

echo "metacrud installed in $BIN"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "note: $BIN is not on your PATH" >&2 ;; esac
python3 -c "import tkinter" 2>/dev/null || echo "note: Tkinter not found; the window needs it" >&2
