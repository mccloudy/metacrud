#!/bin/sh
# Install imprint for the current user on Linux: the command, and a right-click
# "Show metadata" entry for GNOME Files (Nautilus), Nemo and KDE Dolphin.
# Nothing is installed system-wide.  Run uninstall.sh to remove it all.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PYZ="$HERE/../../dist/imprint.pyz"
[ -f "$PYZ" ] || { echo "dist/imprint.pyz not found; run: python3 build.py" >&2; exit 1; }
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

echo "Installed. Command: $BIN/imprint"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Note: add $BIN to your PATH to type 'imprint' directly." ;; esac
python3 -c "import tkinter" 2>/dev/null || echo "Note: the window needs Tkinter (e.g. sudo apt install python3-tk). The command line works without it."
