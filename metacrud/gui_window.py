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

"""The Tkinter widgets of the metadata window. Importing this module needs Tkinter."""
from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .gui import (HEADING_ROW, HELP_BUTTONS, HELP_TITLE, MISSING_ROW, MetadataEditor, StepTimer, WINDOW_TITLE,
                  ROW_MARKS, UNSET_ROW, VALUE_LIST_LIMIT, COLUMN_VIEWS, ENTRY_VIEWS,
                  VIEW_FORM, VIEW_OUTLINE, VIEW_SECTIONED, VIEWS,
                  KeyCompleter, filter_choices, grouped_choices, groups_start_open, key_description, listed_values,
                  picked_key, shortened)
from .columns import COLUMN_FIELDS, ColumnField
from .config import Config, WINDOW_SECTIONS
from .gui_columns import ColumnForm, ColumnOutline, tint_marked_rows
from .guide import help_text
from .keys import KeyChoice
from .model import MetacrudError
from .template import Template, TemplateField
from .values import ValueChoice

# Given a key as typed, the values to offer for it.
ValuesOf = Callable[[str], List[ValueChoice]]
# The width in pixels of the column that holds a row's mark.
_MARK_WIDTH = 48



class Dialog(tk.Toplevel):
    """A window over the main one that takes the input until it is closed."""

    def __init__(self, parent, timer: StepTimer, title: str) -> None:
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.timer = timer
        self.bind("<Escape>", lambda e: self.destroy())

    def _center_over(self, parent) -> None:
        self.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_reqwidth()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry("+%d+%d" % (x, y))

    def _take_input_grab(self) -> None:
        # Only once the window is really on screen: grabbing an unmapped window
        # can stall on X11.
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            # The dialog still works without a grab; it is just not modal.
            self.timer.log("no input grab available")


class TemplatesDialog(Dialog):
    """Chooses which templates apply: a check box for each one there is.

    Built by its constructor and shown by ask(), which returns the names
    checked, in the order listed, or None if the dialog was closed another way.
    """

    def __init__(self, parent, timer: StepTimer, choices: List[Tuple[str, bool]]) -> None:
        super().__init__(parent, timer, "Templates")
        self.result: Optional[List[str]] = None
        self.boxes: Dict[str, tk.BooleanVar] = {}
        for name, chosen in choices:
            self.boxes[name] = tk.BooleanVar(value=chosen)
            ttk.Checkbutton(self, text=name, variable=self.boxes[name]).pack(
                anchor="w", padx=12, pady=(6, 0))
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="right", padx=4)
        self.bind("<Return>", lambda e: self._ok())
        self._center_over(parent)

    def ask(self) -> Optional[List[str]]:
        """Show the dialog, wait until it is closed, and return its result."""
        self._take_input_grab()
        self.lift()
        self.wait_window(self)
        return self.result

    def _ok(self) -> None:
        self.result = [name for name, box in self.boxes.items() if box.get()]
        self.destroy()


class EntryDialog(Dialog):
    """Ask for a key and a value.

    With choices, the key can be typed freely, completed with Tab, or picked
    from a list of known keys that narrows as it is typed.  `ask` shows the
    dialog and returns (key, value), or None if it was canceled.

    With `values_of`, a key that takes its value from a list shows that list
    under the value box.  It narrows as the value is typed and a double click
    puts a value in the box; any other text can still be typed.  The value box is
    one line high for such a key and several for any other.

    A long description of the key is cut to a few lines; resting the mouse on
    it shows the whole of it.  `config` is the configuration whose
    vocabularies describe the key.
    """

    # The height of the value box in lines: for free text, and for a value from a list.
    TEXT_LINES = 6
    LISTED_VALUE_LINES = 1

    def __init__(self, parent, timer: StepTimer, title, key="", value="",
                 choices: Optional[List[KeyChoice]] = None,
                 values_of: Optional[ValuesOf] = None,
                 config: Optional[Config] = None):
        super().__init__(parent, timer, title)
        self.result = None
        self.choices = choices
        self.values_of = values_of
        self.config = config
        self.completer = KeyCompleter(choices or [])
        self.listed: Dict[str, KeyChoice] = {}
        # The values offered for the key in the box, and the rows that show them.
        self.offered: List[ValueChoice] = []
        self.listed_values: Dict[str, ValueChoice] = {}
        self.columnconfigure(1, weight=1)
        self.key_var = tk.StringVar(value=key)
        self.description = tk.StringVar()
        # The description in full; the dialog shows it shortened.
        self.full_description = ""
        self._build_key_row()
        if choices is not None:
            self._build_key_list()
        self._build_value_rows(value)
        self.bind("<Control-Return>", lambda e: self._ok())
        self.key_var.trace_add("write", lambda *args: self._key_changed())
        self._key_changed()
        self._center_over(parent)
        timer.log("dialog built")

    def ask(self) -> Optional[Tuple[str, str]]:
        """Show the dialog, wait until it is closed, and return its result."""
        self._take_input_grab()
        self.lift()
        (self.key_entry if self.choices is not None else self.text).focus_set()
        self.key_entry.icursor("end")
        self.timer.log("dialog shown")
        self.wait_window(self)
        self.timer.log("dialog closed")
        return self.result

    def _build_key_row(self) -> None:
        ttk.Label(self, text="Key").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
        self.key_entry = ttk.Entry(self, textvariable=self.key_var, width=60)
        self.key_entry.grid(row=0, column=1, sticky="ew", padx=8, pady=(8, 4))
        if self.choices is None:
            self.key_entry.state(["readonly"])
            return
        # Tab completes here, as in a terminal, so Enter is the way on to the value.
        self.key_entry.bind("<Tab>", lambda e: self._complete())
        self.key_entry.bind("<Return>", lambda e: self._to_value())
        self.key_entry.bind("<Down>", lambda e: self._enter_list())

    def _build_key_list(self) -> None:
        frame = ttk.Frame(self)
        frame.grid(row=1, column=1, sticky="nsew", padx=8)
        frame.columnconfigure(0, weight=1)
        self.key_list = ttk.Treeview(frame, columns=("label",), show="tree", height=8,
                                     selectmode="browse")
        self.key_list.column("#0", width=260, stretch=False)
        self.key_list.column("label", width=220)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.key_list.yview)
        self.key_list.configure(yscrollcommand=scroll.set)
        self.key_list.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.key_list.bind("<<TreeviewSelect>>", lambda e: self._describe_selected())
        self.key_list.bind("<Return>", lambda e: self._pick())
        self.key_list.bind("<ButtonRelease-1>", lambda e: self._clicked(self.key_list.identify_row(e.y)))
        self.key_list.bind("<Double-1>", lambda e: self._double_clicked())

    def _build_value_rows(self, value: str) -> None:
        # A fixed height, so the dialog does not change size as the text changes.
        label = tk.Label(self, textvariable=self.description, foreground="#555", height=3,
                         anchor="nw", justify="left", wraplength=470)
        label.grid(row=2, column=1, sticky="ew", padx=8, pady=(4, 0))
        self.description_note = HoverNote(label, self._cut_description)
        ttk.Label(self, text="Value").grid(row=3, column=0, sticky="nw", padx=8, pady=4)
        self.text = tk.Text(self, width=60, height=self.TEXT_LINES, wrap="word")
        self.text.grid(row=3, column=1, sticky="nsew", padx=8, pady=4)
        self.text.insert("1.0", value)
        self.text.bind("<KeyRelease>", lambda e: self._list_values())
        self.value_frame = self._build_value_list()
        buttons = ttk.Frame(self)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(4, 0))
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="right")

    def _build_value_list(self) -> ttk.Frame:
        """The list of values, put on show only for a key that takes its value from one."""
        frame = ttk.Frame(self)
        frame.columnconfigure(0, weight=1)
        self.value_list = ttk.Treeview(frame, columns=("what",), show="tree", height=6,
                                       selectmode="browse")
        self.value_list.column("#0", width=220, stretch=False)
        self.value_list.column("what", width=260)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.value_list.yview)
        self.value_list.configure(yscrollcommand=scroll.set)
        self.value_list.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.value_list.bind("<Return>", lambda e: self._pick_value())
        self.value_list.bind("<Double-1>", lambda e: self._pick_value())
        # A line of the list may be too narrow for what the value is.
        self.value_note = RowTooltip(self.value_list, self._value_description)
        return frame

    def _key_changed(self) -> None:
        """Show what is known about the typed key, and the choices that match it."""
        self._describe(key_description(self.key_var.get(), self.choices, self.config))
        self._offer_values()
        if self.choices is None:
            return
        if self.listed and self.completer.stepping(self.key_var.get()):
            # A match or a picked key: the list is the same, with its groups as opened.
            self._show_in_list(self.key_var.get())
            return
        self.key_list.delete(*self.key_list.get_children())
        self.listed = {}
        typed = self.completer.listing_text(self.key_var.get())
        groups = grouped_choices(filter_choices(typed, self.choices))
        opened = groups_start_open(typed)
        for number, (group, choices) in enumerate(groups):
            parent = self.key_list.insert("", "end", iid="group:%d" % number, text=group,
                                          open=opened)
            for choice in choices:
                row = self.key_list.insert(parent, "end", text=choice.key,
                                           values=(choice.label,))
                self.listed[row] = choice
        if typed != self.key_var.get():
            self._show_in_list(self.key_var.get())

    def _show_in_list(self, key: str) -> None:
        """Select the row of a key, so stepping through matches can be followed."""
        for row, choice in self.listed.items():
            if picked_key(key, choice) == key:
                self.key_list.selection_set(row)
                self.key_list.see(row)
                return

    def _selected_choice(self) -> Optional[KeyChoice]:
        selection = self.key_list.selection()
        return self.listed.get(selection[0]) if selection else None

    def _describe_selected(self) -> None:
        choice = self._selected_choice()
        if choice is not None:
            self._describe(choice.description())

    def _complete(self) -> str:
        """Tab in the key box: complete the key, or step to the next match.

        The cursor never leaves the box; with nothing to complete, the bell sounds.
        """
        completed = self.completer.press(self.key_var.get())
        if completed is None:
            self.bell()
        else:
            self.key_var.set(completed)
            self.key_entry.icursor("end")
        return "break"

    def _to_value(self) -> str:
        """Enter in the key box: go on to the value."""
        self.text.focus_set()
        return "break"

    def _enter_list(self) -> str:
        """Down in the key box: move to the first key in the list."""
        if self.listed:
            first = next(iter(self.listed))
            self.key_list.focus_set()
            self.key_list.selection_set(first)
            self.key_list.focus(first)
            self.key_list.see(first)
        return "break"

    def _clicked(self, row: str) -> None:
        """One click on a key's row puts it in the key box; the cursor goes nowhere else."""
        choice = self.listed.get(row)
        if choice is not None:
            self._take(choice)

    def _double_clicked(self) -> Optional[str]:
        """A double click picks a key; on a group it is left to open or close it."""
        if self._selected_choice() is None:
            return None
        return self._pick()

    def _pick(self) -> str:
        """Put the key selected in the list into the key box, ready for its value."""
        choice = self._selected_choice()
        if choice is not None:
            self._take(choice)
            self.text.focus_set()
        return "break"

    def _take(self, choice: KeyChoice) -> None:
        """Put a listed key into the key box, leaving the list as it is shown."""
        key = picked_key(self.key_var.get(), choice)
        self.completer.pick(self.key_var.get(), key)
        self.key_var.set(key)

    def _describe(self, text: str) -> None:
        """Show a description under the key box, cut short if it is long."""
        self.full_description = text
        self.description.set(shortened(text))

    def _cut_description(self) -> str:
        """The whole description when the dialog shows only part of it, otherwise nothing."""
        cut = self.description.get() != self.full_description
        return self.full_description if cut else ""

    def _value_description(self, row: str) -> str:
        """A listed value and what it is, in full."""
        choice = self.listed_values.get(row)
        if choice is None or not choice.description():
            return ""
        return "%s  %s" % (choice.value, choice.description())

    def _offer_values(self) -> None:
        """Show the value list if the key in the box takes its value from one.

        Such a value is a single name, so the value box shrinks to one line and
        the list takes the room; for any other key the box is several lines.
        """
        self.offered = self.values_of(self.key_var.get()) if self.values_of else []
        if self.offered:
            self.value_frame.grid(row=4, column=1, sticky="nsew", padx=8, pady=(0, 4))
            self.text.configure(height=self.LISTED_VALUE_LINES)
        else:
            self.value_frame.grid_remove()
            self.text.configure(height=self.TEXT_LINES)
        self.rowconfigure(3, weight=0 if self.offered else 1)
        self.rowconfigure(4, weight=1 if self.offered else 0)
        self._list_values()

    def _list_values(self) -> None:
        """List the offered values that the text in the value box finds."""
        self.value_list.delete(*self.value_list.get_children())
        self.listed_values = {}
        found = listed_values(self.text.get("1.0", "end-1c"), self.offered)
        for choice in found[:VALUE_LIST_LIMIT]:
            row = self.value_list.insert("", "end", text=choice.value,
                                         values=(choice.description(),))
            self.listed_values[row] = choice
        if len(found) > VALUE_LIST_LIMIT:
            self.value_list.insert("", "end", text="(%d more: type to narrow the list)"
                                   % (len(found) - VALUE_LIST_LIMIT))

    def _pick_value(self) -> str:
        """Put the value selected in the list into the value box."""
        selection = self.value_list.selection()
        choice = self.listed_values.get(selection[0]) if selection else None
        if choice is not None:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", choice.value)
            self.text.focus_set()
        return "break"

    def _ok(self):
        self.result = (self.key_var.get().strip(), self.text.get("1.0", "end-1c"))
        self.destroy()


class HelpWindow(tk.Toplevel):
    """The built-in help as scrolling, read-only text.

    It is not modal, so it can stay open beside the main window.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.title(HELP_TITLE)
        self.geometry("760x560")
        self.minsize(420, 240)
        self.topic = ""
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        for topic, label in HELP_BUTTONS:
            ttk.Button(bar, text=label, command=lambda t=topic: self.show(t)).pack(
                side="left", padx=(0, 4))
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        # A fixed-width font keeps the help's columns aligned; long output lines
        # are not wrapped, so there is a horizontal scrollbar too.
        self.text = tk.Text(body, wrap="none", font="TkFixedFont", padx=6, pady=4)
        down = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        across = ttk.Scrollbar(body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.bind("<Escape>", lambda e: self.destroy())
        self.show(HELP_BUTTONS[0][0])

    def show(self, topic: str) -> None:
        """Replace the text with one help topic, scrolled to its start."""
        self.topic = topic
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", help_text(topic))
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)
        self.text.xview_moveto(0)


class Tooltip:
    """A small window by the pointer that shows a few lines about what the mouse rests on.

    It appears once the pointer has stayed put for a moment.  The subclasses
    say what counts as staying put and what the text is.
    """

    DELAY_MS = 600
    # How far below and to the right of the pointer the window is placed.
    OFFSET = (14, 18)

    def __init__(self, widget) -> None:
        self.widget = widget
        self.pending: Optional[str] = None
        self.window: Optional[tk.Toplevel] = None
        self.text = tk.StringVar()
        widget.bind("<Destroy>", lambda e: self._stop_waiting(), add="+")

    def show_soon(self) -> None:
        """Call `show` once the pointer has rested for a moment."""
        self.pending = self.widget.after(self.DELAY_MS, self.show)

    def show(self) -> None:
        """Show the text by the pointer; a subclass decides what it is."""
        raise NotImplementedError

    def show_text(self, text: str) -> None:
        """Put the window by the pointer with this text; empty text shows nothing."""
        self._stop_waiting()
        if not text:
            return
        if self.window is None:
            self.window = self._build()
        self.text.set(text)
        x, y = self.widget.winfo_pointerxy()
        self.window.geometry("+%d+%d" % (x + self.OFFSET[0], y + self.OFFSET[1]))
        self.window.deiconify()
        self.window.lift()

    def hide(self) -> None:
        """Take the window away and stop waiting to show it."""
        self._stop_waiting()
        if self.window is not None:
            self.window.withdraw()

    def _stop_waiting(self) -> None:
        """Drop the wait to show the window; a widget that is gone must not be called."""
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None

    def visible(self) -> bool:
        """Whether the window is on screen."""
        return self.window is not None and self.window.state() == "normal"

    def _build(self) -> tk.Toplevel:
        window = tk.Toplevel(self.widget)
        window.withdraw()
        # No title bar or border from the window manager: it is only a label.
        window.overrideredirect(True)
        tk.Label(window, textvariable=self.text, justify="left", wraplength=420,
                 background="#ffffe0", foreground="#000", relief="solid", borderwidth=1,
                 padx=6, pady=4).pack()
        return window


class RowTooltip(Tooltip):
    """Describes the row of a list or table that the mouse rests on.

    It goes when the pointer moves to another row or `hide` is called.  Rows
    with no description show nothing.
    """

    def __init__(self, tree: ttk.Treeview, describe: Callable[[str], str]) -> None:
        super().__init__(tree)
        self.tree = tree
        self.describe = describe
        self.row = ""
        tree.bind("<Motion>", self.pointer_moved)
        for event in ("<Leave>", "<ButtonPress>", "<KeyPress>"):
            tree.bind(event, lambda e: self.hide(), add="+")

    def pointer_moved(self, event) -> None:
        """Follow the pointer to the row it is on."""
        self.over_row(self.tree.identify_row(event.y))

    def over_row(self, row: str) -> None:
        """Start waiting when the pointer enters a row; "" is no row at all."""
        if row == self.row:
            return
        self.hide()
        self.row = row
        if row:
            self.show_soon()

    def show(self) -> None:
        """Show the description of the row the pointer is on, if it has one."""
        self.show_text(self.describe(self.row) if self.row else "")

    def hide(self) -> None:
        """Take the description away and stop waiting to show one."""
        super().hide()
        self.row = ""


class HoverNote(Tooltip):
    """Shows a widget's fuller text while the mouse rests on it; nothing when there is none."""

    def __init__(self, widget, describe: Callable[[], str]) -> None:
        super().__init__(widget)
        self.describe = describe
        widget.bind("<Enter>", lambda e: self.show_soon())
        for event in ("<Leave>", "<ButtonPress>"):
            widget.bind(event, lambda e: self.hide(), add="+")

    def show(self) -> None:
        """Show the fuller text, if there is any."""
        self.show_text(self.describe())


class App(tk.Tk):
    """The main window: a table of keys and values with buttons to change them.

    The table is shown under headings or as the entries alone, chosen in the
    view bar.  For a table there are two more views, of its columns: an
    outline of the columns with their keys beneath, and a form of boxes.
    """

    def __init__(self, path: Optional[str], timer: StepTimer, template: Template,
                 short_names: bool = False, usual: Sequence[ColumnField] = COLUMN_FIELDS,
                 config: Optional[Config] = None, view: str = VIEW_SECTIONED):
        super().__init__()
        # Where the "Short names" switch and the view start; the configuration says.
        self.short_names = short_names
        self.start_view = view
        # Whether a section not seen before starts open, and how each was left, by heading.
        self.sections_open = config is None or config.sections != WINDOW_SECTIONS[1]
        self.section_open: Dict[str, bool] = {}
        self.title(WINDOW_TITLE)
        self.geometry("760x460")
        self.minsize(520, 300)
        self.editor = MetadataEditor(template, usual, config)
        self.timer = timer
        self.help_window: Optional[HelpWindow] = None
        self._build_file_bar()
        self._build_views()
        self._build_buttons()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Control-s>", lambda e: self.save())
        self.bind("<F1>", lambda e: self.show_help())
        if path:
            self.load(path)
        self._refresh()

    def _build_file_bar(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 4))
        self.path_var = tk.StringVar(value="No file open")
        ttk.Label(top, textvariable=self.path_var).pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="Help", command=self.show_help).pack(side="right", padx=(4, 0))
        ttk.Button(top, text="Templates...", command=self.choose_templates).pack(
            side="right", padx=(4, 0))
        ttk.Button(top, text="Open...", command=self.open_dialog).pack(side="right")

    def _build_views(self) -> None:
        """The view bar, and the views it chooses between; one of them is shown at a time."""
        self.view = tk.StringVar(value=self.start_view)
        self.shown_view = self.start_view
        # Off: the column views show keys and values as stored.  On: by label, without prefixes.
        self.short = tk.BooleanVar(value=self.short_names)
        self.view_bar = ttk.Frame(self)
        ttk.Label(self.view_bar, text="View:").pack(side="left")
        self.view_buttons: Dict[str, ttk.Radiobutton] = {}
        for name, label in VIEWS:
            self.view_buttons[name] = ttk.Radiobutton(
                self.view_bar, text=label, value=name, variable=self.view,
                command=self.show_view)
            self.view_buttons[name].pack(side="left", padx=(8, 0))
        self.short_button = ttk.Checkbutton(self.view_bar, text="Short names",
                                            variable=self.short, command=self._short_changed)
        self.short_button.pack(side="right")
        self.view_bar.pack(fill="x", padx=8)
        # For a workbook: the sheet whose columns the column views show, in a
        # row of its own so that its label has room at any width.
        self.sheet = tk.StringVar()
        self.sheet_bar = ttk.Frame(self)
        self.sheet_label = ttk.Label(self.sheet_bar, text="Sheet:")
        self.sheet_label.pack(side="left")
        self.sheet_box = ttk.Combobox(self.sheet_bar, textvariable=self.sheet, state="readonly",
                                      width=24)
        self.sheet_box.pack(side="left", padx=(8, 0))
        self.sheet_box.bind("<<ComboboxSelected>>", lambda e: self.show_sheet())
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=8, pady=4)
        self.outline = ColumnOutline(self.body, self.editor, self.short)
        table = self._build_table()
        # The table of entries serves both of its views; they differ in the rows it is given.
        self.views: Dict[str, ttk.Frame] = {
            VIEW_OUTLINE: self.outline,
            VIEW_FORM: ColumnForm(self.body, self.editor, self.short, self._apply),
        }
        self.views.update((name, table) for name in ENTRY_VIEWS)
        # The tables whose rows are entries, by view; the selected row is asked of these.
        self.trees: Dict[str, ttk.Treeview] = {VIEW_OUTLINE: self.outline.tree}
        self.trees.update((name, self.tree) for name in ENTRY_VIEWS)
        self.tooltip = self._describe_rows(self.tree)
        self.tooltips = [self.tooltip, self._describe_rows(self.outline.tree)]
        self.views[self.shown_view].pack(fill="both", expand=True)

    def _describe_rows(self, tree: ttk.Treeview) -> RowTooltip:
        """Make a table of entries act on its rows: describe, edit and delete them."""
        tree.bind("<Double-1>", lambda e: self.edit())
        tree.bind("<Delete>", lambda e: self.delete())
        tree.bind("<<TreeviewSelect>>", lambda e: self._describe_selected())
        return RowTooltip(tree, self.editor.row_note)

    def _short_changed(self) -> None:
        """Show the column views the other way, keeping what was typed."""
        self._commit_view()
        self._refresh()

    def show_view(self) -> None:
        """Show the view chosen in the view bar, keeping what was typed in the last one."""
        self._commit_view()
        self.views[self.shown_view].pack_forget()
        self.shown_view = self.view.get()
        self.views[self.shown_view].pack(fill="both", expand=True)
        self._refresh()

    def show_sheet(self) -> None:
        """Show the columns of the sheet chosen in the Sheet box, keeping what
        was typed about the last one."""
        # Applying what was typed shows the window again, which sets the
        # box back to the sheet still shown: so the choice is read first.
        chosen = self.sheet.get()
        self._commit_view()
        self._apply(self.editor.choose_sheet, chosen)

    def _refresh_sheets(self) -> None:
        """Offer the sheets of an open workbook, in a row under the view bar;
        for any other file the row is not shown."""
        names = self.editor.sheet_names()
        self.sheet_box.configure(values=names)
        self.sheet.set(self.editor.sheet or "")
        self.sheet_bar.pack_forget()
        if names:
            self.sheet_bar.pack(fill="x", padx=8, pady=(4, 0), after=self.view_bar)

    def _commit_view(self) -> None:
        """Apply text typed in a column view that has not been applied yet."""
        if self.shown_view in COLUMN_VIEWS:
            self.views[self.shown_view].commit()

    def _build_table(self) -> ttk.Frame:
        middle = ttk.Frame(self.body)
        self.tree = ttk.Treeview(middle, columns=("key", "value"), show="tree headings",
                                 selectmode="browse")
        # The first column holds a heading's arrow for folding its section, and the
        # mark of a row a check has a finding about.
        self.tree.column("#0", width=_MARK_WIDTH, minwidth=_MARK_WIDTH, stretch=False)
        self.tree.heading("key", text="Key")
        self.tree.heading("value", text="Value")
        self.tree.column("key", width=260, stretch=False)
        self.tree.column("value", width=460)
        self.tree.tag_configure("missing", foreground="#888")
        self.tree.tag_configure("heading", background="#e4e4e4")
        tint_marked_rows(self.tree)
        scroll = ttk.Scrollbar(middle, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return middle

    def _build_buttons(self) -> None:
        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=8, pady=(4, 8))
        ttk.Button(bottom, text="Add", command=self.add).pack(side="left")
        # The buttons that act on the selected row; the column form has boxes instead.
        self.row_buttons = [ttk.Button(bottom, text="Edit", command=self.edit),
                            ttk.Button(bottom, text="Delete", command=self.delete)]
        self.row_buttons[0].pack(side="left", padx=4)
        self.row_buttons[1].pack(side="left")
        ttk.Button(bottom, text="Delete all", command=self.clear).pack(side="left", padx=4)
        self.apply_button = ttk.Button(bottom, text="Apply suggestions",
                                       command=self.apply_suggestions)
        self.apply_button.pack(side="left")
        self.save_button = ttk.Button(bottom, text="Save", command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(bottom, text="Revert", command=self.reload).pack(side="right", padx=4)
        # The selected row's findings, or what its key means; two lines high so the
        # window keeps its shape.
        self.described = tk.StringVar()
        described = tk.Label(self, textvariable=self.described, foreground="#444", height=2,
                             anchor="nw", justify="left")
        described.pack(fill="x", padx=8)
        described.bind("<Configure>", lambda e: described.configure(wraplength=e.width))
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, foreground="#666").pack(
            fill="x", padx=8, pady=(0, 6))

    def show_help(self):
        """Open the help window, or bring it forward if it is already open."""
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_set()
            return
        self.help_window = HelpWindow(self)
        self.timer.log("help shown")

    def choose_templates(self) -> None:
        """Let the user check the templates that apply; the views follow at once."""
        self._commit_view()
        chosen = TemplatesDialog(self, self.timer, self.editor.template_choices()).ask()
        if chosen is not None:
            self._apply(self.editor.use_templates, chosen)

    def open_dialog(self):
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Choose a file")
        if path:
            self.load(path)

    def load(self, path):
        self.timer.log("reading %s" % path)
        try:
            self.editor.load(path)
        except (MetacrudError, OSError) as exc:
            messagebox.showerror(WINDOW_TITLE, str(exc), parent=self)
            return
        self.path_var.set(os.path.abspath(path))
        self.status.set(self.editor.load_status())
        self._refresh()
        self.timer.log("file loaded (%d entries)" % len(self.editor.md.entries))

    def reload(self):
        if self.editor.path and self._confirm_discard():
            self.load(self.editor.path)

    def save(self):
        self._commit_view()
        if not self.editor.path or not self.editor.dirty:
            return
        self.timer.log("saving")
        try:
            objections = self.editor.objections()
        except (MetacrudError, OSError) as exc:
            messagebox.showerror(WINDOW_TITLE, str(exc), parent=self)
            return
        if objections and not messagebox.askyesno(
                WINDOW_TITLE, self.editor.force_question(objections), parent=self):
            return
        self.status.set("Saving...")
        self.update_idletasks()
        try:
            notes = self.editor.save(force=bool(objections))
        except (MetacrudError, OSError) as exc:
            self.status.set("")
            messagebox.showerror(WINDOW_TITLE, str(exc), parent=self)
            return
        self.timer.log("saved")
        self.load(self.editor.path)
        self.status.set(self.editor.saved_status(notes))

    def close(self):
        self.timer.log("close requested")
        if self._confirm_discard():
            self.destroy()
            self.timer.log("window destroyed")

    def _confirm_discard(self):
        self._commit_view()
        if not self.editor.dirty:
            return True
        answer = messagebox.askyesnocancel(
            WINDOW_TITLE, "Save changes before continuing?", parent=self)
        if answer is None:
            return False
        if answer:
            self.save()
            return not self.editor.dirty
        return True

    def _describe_selected(self) -> None:
        """Show what there is to say about the selected row, for those not using the mouse."""
        row = self._selected_row()
        self.described.set(self.editor.row_line(row) if row else "")

    def _refresh(self):
        for tooltip in self.tooltips:
            tooltip.hide()
        self._fill_table()
        self._refresh_views()
        self.save_button.state(["!disabled"] if self.editor.dirty else ["disabled"])
        self.apply_button.state(
            ["!disabled"] if self.editor.has_suggestions() else ["disabled"])
        self.title(self.editor.title())
        self._describe_selected()

    def _fill_table(self) -> None:
        """Show the entries as the view chosen has them: under headings, or alone."""
        self._keep_folds()
        self.tree.delete(*self.tree.get_children())
        stored = self.editor.rows()
        missing = self.editor.missing_fields()
        marked = self.editor.row_severities()
        for number, (heading, rows) in enumerate(self.editor.table_sections(self.shown_view)):
            section = self._insert_heading(HEADING_ROW + str(number), heading) if heading else ""
            for row in rows:
                self._insert_row(section, row, stored, missing, marked.get(row, ""))

    def _keep_folds(self) -> None:
        """Remember which sections are folded, so that filling the table again keeps them so."""
        for heading in self.tree.get_children():
            if heading.startswith(HEADING_ROW):
                title = self.tree.item(heading, "values")[0]
                self.section_open[title] = bool(self.tree.item(heading, "open"))

    def _insert_heading(self, row: str, title: str) -> str:
        """Show a section's heading, open as it was left or as sections start; gives its row."""
        return self.tree.insert("", "end", iid=row, tags=("heading",), values=(title, ""),
                                open=self.section_open.get(title, self.sections_open))

    def _insert_row(self, section: str, row: str, stored: List[Tuple[str, str]],
                    missing: List[TemplateField], severity: str) -> None:
        """Show one row under its section's heading, or alone when `section` is "";
        `severity` is that of a stored entry a check has a finding about."""
        if row.isdigit():
            self.tree.insert(section, "end", iid=row, values=stored[int(row)],
                             text=ROW_MARKS.get(severity, ""),
                             tags=(severity,) if severity else ())
            return
        field = missing[int(row[len(MISSING_ROW):])]
        self.tree.insert(section, "end", iid=row, tags=("missing",),
                         values=(field.label(), _missing_hint(field)))

    def _refresh_views(self) -> None:
        """Offer the views that suit the open file, and bring the one shown up to date."""
        offered = [name for name, _ in self.editor.views()]
        if self.shown_view not in offered:
            self.view.set(VIEW_SECTIONED)
            self.views[self.shown_view].pack_forget()
            self.shown_view = VIEW_SECTIONED
            self.views[VIEW_SECTIONED].pack(fill="both", expand=True)
        for name, button in self.view_buttons.items():
            button.state(["!disabled"] if name in offered else ["disabled"])
        self.short_button.state(["!disabled"] if self.editor.tabular else ["disabled"])
        self._refresh_sheets()
        if self.shown_view in COLUMN_VIEWS:
            self.views[self.shown_view].refresh()
        for button in self.row_buttons:
            button.state(["!disabled"] if self.shown_view in self.trees else ["disabled"])

    def _selected_row(self) -> str:
        """The id of the row selected in the view shown, or "" when there is none."""
        tree = self.trees.get(self.shown_view)
        selection = tree.selection() if tree is not None else ()
        return selection[0] if selection else ""

    def _selected(self) -> Optional[int]:
        """The index of the selected stored entry, if one is selected."""
        row = self._selected_row()
        return int(row) if row.isdigit() else None

    def _selected_missing(self) -> Optional[TemplateField]:
        """The selected template field that is not yet set, if one is selected."""
        row = self._selected_row()
        if not row.startswith(MISSING_ROW):
            return None
        return self.editor.missing_fields()[int(row[len(MISSING_ROW):])]

    def _in_columns(self) -> bool:
        """Whether a column view is shown, where a usual field's value may be typed short."""
        return self.shown_view in COLUMN_VIEWS

    def _apply(self, change, *args):
        """Run one of the editor's changes; show the error if the input is refused.

        The window is brought up to date either way, so a box whose text was
        refused shows the stored value again.
        """
        try:
            change(*args)
        except MetacrudError as exc:
            messagebox.showerror(WINDOW_TITLE, str(exc), parent=self)
        self._refresh()

    def add(self):
        if not self.editor.path:
            return
        self._commit_view()
        result = EntryDialog(self, self.timer, "Add metadata", self._key_start(),
                             choices=self.editor.key_choices(),
                             values_of=self.editor.value_choices,
                             config=self.editor.config).ask()
        if not result or not result[0]:
            return
        self._apply(self.editor.add_in_columns if self._in_columns() else self.editor.add,
                    *result)

    def _key_start(self) -> str:
        """What the Add dialog's key begins with: the column selected in a column view."""
        if not self._in_columns():
            return ""
        column = self.views[self.shown_view].selected_column()
        return self.editor.column_key_start(column) if column is not None else ""

    def edit(self):
        field = self._selected_missing()
        if field is not None:
            self._fill(field)
            return
        if self._selected_row().startswith(UNSET_ROW):
            self._set_unset(self.editor.unset_key(self._selected_row()))
            return
        index = self._selected()
        if index is None:
            return
        key, value = self.editor.rows()[index][0], self.editor.md.entries[index].value
        result = EntryDialog(self, self.timer, "Edit metadata", key, value,
                             values_of=self.editor.value_choices,
                             config=self.editor.config).ask()
        if result:
            self._apply(self.editor.edit_in_columns if self._in_columns() else self.editor.edit,
                        index, result[1])

    def _set_unset(self, key: str):
        """Ask for the value of a usual field that a column has none for."""
        result = EntryDialog(self, self.timer, "Set metadata", key,
                             values_of=self.editor.value_choices,
                             config=self.editor.config).ask()
        if result and result[1].strip():
            self._apply(self.editor.add_in_columns, key, result[1])

    def _fill(self, field: TemplateField):
        result = EntryDialog(self, self.timer, "Set metadata", field.label(),
                             field.suggestion, values_of=self.editor.value_choices,
                             config=self.editor.config).ask()
        if result:
            self._apply(self.editor.fill, field, result[1])

    def apply_suggestions(self):
        self._apply(self.editor.apply_suggestions)

    def delete(self):
        index = self._selected()
        if index is None:
            return
        self._apply(self.editor.delete, index)

    def clear(self):
        if not self.editor.path or not self.editor.md.entries:
            return
        if messagebox.askyesno(WINDOW_TITLE, "Delete all metadata from this file?",
                               parent=self):
            self._apply(self.editor.clear)


def _missing_hint(field: TemplateField) -> str:
    """What the value column shows for a template field that is not set."""
    if not field.suggestion:
        return "(not set)"
    return "(not set; suggested: %s)" % field.suggestion.replace("\n", " / ")


def run(path: Optional[str], timer: StepTimer, template: Template,
        short_names: bool = False, usual: Sequence[ColumnField] = COLUMN_FIELDS,
        config: Optional[Config] = None, view: str = VIEW_SECTIONED) -> int:
    """Show the window and wait until it is closed. Returns the exit status."""
    try:
        app = App(path, timer, template, short_names, usual, config, view)
    except tk.TclError as exc:
        print("metacrud: cannot open a window (%s)" % exc, file=sys.stderr)
        return 3
    timer.log("window created")
    app.after_idle(lambda: timer.log("window on screen"))
    app.mainloop()
    timer.log("main loop ended")
    return 0
