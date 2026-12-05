"""A small window for viewing and editing a file's metadata (Tkinter, standard library).

Opened by the right-click "Show metadata" entry, or with:  imprint gui FILE
"""
from __future__ import annotations

import os
import sys
from typing import List, Optional

from .model import Metadata, Entry, ImprintError, parse_key, format_key
from .registry import read, write, handler_for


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


def main(path: Optional[str] = None, debug: bool = False) -> int:
    import time
    t0 = time.perf_counter()
    debug = debug or bool(os.environ.get("IMPRINT_DEBUG"))

    def log(what: str) -> None:
        """With --debug, print how long after start each step finished."""
        if debug:
            print("[imprint %7.3fs] %s" % (time.perf_counter() - t0, what),
                  file=sys.stderr, flush=True)

    try:
        import tkinter as tk
        from tkinter import ttk, messagebox, filedialog
    except ImportError:
        print("imprint: " + _missing_tk_message(), file=sys.stderr)
        return 3
    log("tkinter imported")

    class EntryDialog(tk.Toplevel):
        """Ask for a key and a value."""

        def __init__(self, parent, title, key="", value="", key_editable=True):
            super().__init__(parent)
            self.title(title)
            self.transient(parent)
            self.result = None
            self.columnconfigure(1, weight=1)
            self.rowconfigure(1, weight=1)
            ttk.Label(self, text="Key").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
            self.key_var = tk.StringVar(value=key)
            key_entry = ttk.Entry(self, textvariable=self.key_var, width=50)
            key_entry.grid(row=0, column=1, sticky="ew", padx=8, pady=(8, 4))
            if not key_editable:
                key_entry.state(["readonly"])
            ttk.Label(self, text="Value").grid(row=1, column=0, sticky="nw", padx=8, pady=4)
            self.text = tk.Text(self, width=50, height=6, wrap="word")
            self.text.grid(row=1, column=1, sticky="nsew", padx=8, pady=4)
            self.text.insert("1.0", value)
            hint = ("Examples:  title    dc:creator    qudt:hasUnit    "
                    "column[air_temp].qudt:hasUnit")
            ttk.Label(self, text=hint, foreground="#666").grid(
                row=2, column=0, columnspan=2, sticky="w", padx=8)
            buttons = ttk.Frame(self)
            buttons.grid(row=3, column=0, columnspan=2, sticky="e", padx=8, pady=8)
            ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(4, 0))
            ttk.Button(buttons, text="OK", command=self._ok).pack(side="right")
            self.bind("<Escape>", lambda e: self.destroy())
            self.bind("<Control-Return>", lambda e: self._ok())
            # Centre over the parent, and only take the input grab once the window
            # is really on screen: grabbing an unmapped window can stall on X11.
            self.update_idletasks()
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_reqwidth()) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_reqheight()) // 3)
            self.geometry("+%d+%d" % (x, y))
            log("dialog built")
            try:
                self.wait_visibility()
                self.grab_set()
            except tk.TclError:
                pass  # no grab available: the dialog still works, just not modal
            self.lift()
            (key_entry if key_editable else self.text).focus_set()
            log("dialog shown")
            self.wait_window(self)
            log("dialog closed")

        def _ok(self):
            self.result = (self.key_var.get().strip(), self.text.get("1.0", "end-1c"))
            self.destroy()

    class App(tk.Tk):
        def __init__(self, path):
            super().__init__()
            self.title("File metadata")
            self.geometry("760x460")
            self.minsize(520, 300)
            self.path: Optional[str] = None
            self.md = Metadata()
            self.dirty = False

            top = ttk.Frame(self)
            top.pack(fill="x", padx=8, pady=(8, 4))
            self.path_var = tk.StringVar(value="No file open")
            ttk.Label(top, textvariable=self.path_var).pack(side="left", fill="x", expand=True)
            ttk.Button(top, text="Open...", command=self.open_dialog).pack(side="right")

            middle = ttk.Frame(self)
            middle.pack(fill="both", expand=True, padx=8, pady=4)
            self.tree = ttk.Treeview(middle, columns=("key", "value"), show="headings",
                                     selectmode="browse")
            self.tree.heading("key", text="Key")
            self.tree.heading("value", text="Value")
            self.tree.column("key", width=260, stretch=False)
            self.tree.column("value", width=460)
            scroll = ttk.Scrollbar(middle, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=scroll.set)
            self.tree.pack(side="left", fill="both", expand=True)
            scroll.pack(side="right", fill="y")
            self.tree.bind("<Double-1>", lambda e: self.edit())
            self.tree.bind("<Delete>", lambda e: self.delete())

            bottom = ttk.Frame(self)
            bottom.pack(fill="x", padx=8, pady=(4, 8))
            ttk.Button(bottom, text="Add", command=self.add).pack(side="left")
            ttk.Button(bottom, text="Edit", command=self.edit).pack(side="left", padx=4)
            ttk.Button(bottom, text="Delete", command=self.delete).pack(side="left")
            ttk.Button(bottom, text="Delete all", command=self.clear).pack(side="left", padx=4)
            self.save_button = ttk.Button(bottom, text="Save", command=self.save)
            self.save_button.pack(side="right")
            ttk.Button(bottom, text="Revert", command=self.reload).pack(side="right", padx=4)
            self.status = tk.StringVar()
            ttk.Label(self, textvariable=self.status, foreground="#666").pack(
                fill="x", padx=8, pady=(0, 6))

            self.protocol("WM_DELETE_WINDOW", self.close)
            self.bind("<Control-s>", lambda e: self.save())
            if path:
                self.load(path)
            self._refresh()

        # -- file ----------------------------------------------------------
        def open_dialog(self):
            if not self._confirm_discard():
                return
            path = filedialog.askopenfilename(title="Choose a file")
            if path:
                self.load(path)

        def load(self, path):
            log("reading %s" % path)
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
                handler = handler_for(path, data)
                md = handler.read(data)
                storage = handler.storage
            except (ImprintError, OSError) as exc:
                messagebox.showerror("File metadata", str(exc), parent=self)
                return
            self.path, self.md, self.dirty = path, md, False
            self.path_var.set(os.path.abspath(path))
            self.status.set("Stored as: " + storage)
            self._refresh()
            log("file loaded (%d entries)" % len(md.entries))

        def reload(self):
            if self.path and self._confirm_discard():
                self.load(self.path)

        def save(self):
            if not self.path or not self.dirty:
                return
            log("saving")
            self.status.set("Saving...")
            self.update_idletasks()
            try:
                write(self.path, self.md)
            except (ImprintError, OSError) as exc:
                self.status.set("")
                messagebox.showerror("File metadata", str(exc), parent=self)
                return
            log("saved")
            self.load(self.path)
            self.status.set("Saved.")

        def close(self):
            if self._confirm_discard():
                self.destroy()

        def _confirm_discard(self):
            if not self.dirty:
                return True
            answer = messagebox.askyesnocancel(
                "File metadata", "Save changes before continuing?", parent=self)
            if answer is None:
                return False
            if answer:
                self.save()
                return not self.dirty
            return True

        # -- rows ----------------------------------------------------------
        def _refresh(self):
            self.tree.delete(*self.tree.get_children())
            for i, e in enumerate(self.md.entries):
                self.tree.insert("", "end", iid=str(i),
                                 values=(format_key(e.scope, e.key), e.value.replace("\n", " / ")))
            state = ["!disabled"] if self.dirty else ["disabled"]
            self.save_button.state(state)
            title = "File metadata"
            if self.path:
                title = "%s%s - File metadata" % ("*" if self.dirty else "",
                                                 os.path.basename(self.path))
            self.title(title)

        def _selected(self) -> Optional[int]:
            sel = self.tree.selection()
            return int(sel[0]) if sel else None

        def _apply(self, action):
            try:
                action()
            except ImprintError as exc:
                messagebox.showerror("File metadata", str(exc), parent=self)
                return
            self.dirty = True
            self._refresh()

        def add(self):
            if not self.path:
                return
            dlg = EntryDialog(self, "Add metadata")
            if not dlg.result or not dlg.result[0]:
                return
            raw_key, value = dlg.result

            def action():
                scope, key = parse_key(raw_key)
                self.md.add(key, value, scope)
            self._apply(action)

        def edit(self):
            i = self._selected()
            if i is None:
                return
            entry = self.md.entries[i]
            dlg = EntryDialog(self, "Edit metadata", format_key(entry.scope, entry.key),
                              entry.value, key_editable=False)
            if not dlg.result:
                return
            value = dlg.result[1]

            def action():
                values = self.md.get(entry.key, entry.scope)
                position = [j for j, e in enumerate(self.md.entries)
                            if e.key == entry.key and e.scope == entry.scope].index(i)
                values[position] = value
                self.md.set(entry.key, values, entry.scope)
            self._apply(action)

        def delete(self):
            i = self._selected()
            if i is None:
                return
            entry = self.md.entries[i]

            def action():
                del self.md.entries[i]
            self._apply(action)

        def clear(self):
            if not self.path or not self.md.entries:
                return
            if messagebox.askyesno("File metadata", "Delete all metadata from this file?",
                                   parent=self):
                self._apply(self.md.clear)

    try:
        app = App(path)
    except tk.TclError as exc:
        print("imprint: cannot open a window (%s)" % exc, file=sys.stderr)
        return 3
    log("window created")
    app.after_idle(lambda: log("window on screen"))
    app.mainloop()
    return 0
