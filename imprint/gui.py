"""The metadata window's entry point and its widget-free logic.

Opened by the right-click "Show metadata" entry, or with:  imprint gui FILE

The widgets are in gui_window.py, which needs Tkinter. Everything here works
without it, so the editing logic can be used and tested with no display.
"""
from __future__ import annotations

import os
import sys
import time
from typing import List, Optional, Tuple

from .model import Metadata, parse_key, format_key
from .registry import write, handler_for
from .template import Template, TemplateField, load_template

WINDOW_TITLE = "File metadata"
HELP_TITLE = "imprint help"
# The buttons of the help window: a help topic and the words on its button.
HELP_BUTTONS: Tuple[Tuple[str, str], ...] = (
    ("syntax", "Guide"),
    ("examples", "Examples"),
    ("template", "Starter template"),
)


def _missing_tk_message() -> str:
    if sys.platform.startswith("linux"):
        return ("The metadata window needs Tkinter, which is not installed.\n"
                "Install it with your package manager, for example:\n"
                "  Debian/Ubuntu:  sudo apt install python3-tk\n"
                "  Fedora/RHEL:    sudo dnf install python3-tkinter\n"
                "  Arch:           sudo pacman -S tk\n"
                "The command line (imprint list/set/delete) works without it.")
    return ("The metadata window needs Tkinter, which this Python installation lacks.\n"
            "Reinstall Python from python.org with the 'tcl/tk' option ticked.\n"
            "The command line (imprint list/set/delete) works without it.")


class StepTimer:
    """With --debug, prints how long after start each step finished."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self.started = time.perf_counter()

    def log(self, what: str) -> None:
        """Print the step and the seconds since start, when enabled."""
        if self.enabled:
            print("[imprint %7.3fs] %s" % (time.perf_counter() - self.started, what),
                  file=sys.stderr, flush=True)


class MetadataEditor:
    """What the window is editing: the open file, its metadata and unsaved changes.

    The template decides which fields are shown as not yet set.
    """

    def __init__(self, template: Optional[Template] = None) -> None:
        self.template = template or load_template()
        self.path: Optional[str] = None
        self.md = Metadata()
        self.storage = ""
        self.dirty = False

    def load(self, path: str) -> None:
        """Read a file's metadata, dropping any unsaved changes.

        Raises ImprintError or OSError and keeps the current file if it fails.
        """
        with open(path, "rb") as fh:
            data = fh.read()
        handler = handler_for(path, data)
        md = handler.read(data)
        self.path, self.md, self.storage, self.dirty = path, md, handler.storage, False

    def save(self) -> None:
        """Write the metadata to the open file. Raises ImprintError or OSError."""
        write(self.path, self.md)

    def add(self, raw_key: str, value: str) -> None:
        """Add a value under a key as the user typed it. Raises ImprintError."""
        scope, key = parse_key(raw_key)
        self.md.add(key, value, scope)
        self.dirty = True

    def edit(self, index: int, value: str) -> None:
        """Replace the value of the entry in the given row. Raises ImprintError."""
        entry = self.md.entries[index]
        values = self.md.get(entry.key, entry.scope)
        same_key_rows = [row for row, other in enumerate(self.md.entries)
                         if other.key == entry.key and other.scope == entry.scope]
        values[same_key_rows.index(index)] = value
        self.md.set(entry.key, values, entry.scope)
        self.dirty = True

    def delete(self, index: int) -> None:
        """Remove the entry in the given row."""
        del self.md.entries[index]
        self.dirty = True

    def clear(self) -> None:
        """Remove all metadata."""
        self.md.clear()
        self.dirty = True

    def missing_fields(self) -> List[TemplateField]:
        """The template fields the open file has no value for."""
        if not self.path:
            return []
        return self.template.missing(self.md)

    def has_suggestions(self) -> bool:
        """Whether the template suggests a value for any field the file lacks."""
        return any(field.suggestion for field in self.missing_fields())

    def fill(self, field: TemplateField, value: str) -> None:
        """Give a template field a value.  A blank value is not stored.

        Raises ImprintError.
        """
        if not value.strip():
            return
        self.template.fill(self.md, field, value)
        self.dirty = True

    def apply_suggestions(self) -> None:
        """Set every missing field the template suggests a value for.  Raises ImprintError."""
        if self.template.apply_suggestions(self.md):
            self.dirty = True

    def rows(self) -> List[Tuple[str, str]]:
        """The key and one-line value to show for each entry, in order."""
        return [(format_key(entry.scope, entry.key), entry.value.replace("\n", " / "))
                for entry in self.md.entries]

    def title(self) -> str:
        """The window title: the file name, starred while there are unsaved changes."""
        if not self.path:
            return WINDOW_TITLE
        return "%s%s - %s" % ("*" if self.dirty else "", os.path.basename(self.path),
                              WINDOW_TITLE)


def main(path: Optional[str] = None, debug: bool = False,
         template: Optional[str] = None) -> int:
    """Open the window, on a file if one is given. Returns the exit status.

    template is a template file or a built-in name; the default is the built-in
    standard fields.  Raises ImprintError if it cannot be loaded.
    """
    timer = StepTimer(debug or bool(os.environ.get("IMPRINT_DEBUG")))
    fields = load_template(template)
    try:
        # Imported here because Tkinter is optional: the command line works without it.
        from . import gui_window
    except ImportError:
        print("imprint: " + _missing_tk_message(), file=sys.stderr)
        return 3
    timer.log("tkinter imported")
    return gui_window.run(path, timer, fields)
