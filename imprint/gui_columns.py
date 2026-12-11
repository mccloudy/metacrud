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

"""The window's two views of a table's columns. Importing this module needs Tkinter.

ColumnOutline lists every column with its keys beneath it, one after the
other.  ColumnForm shows the columns as a table and the selected one as a
form of boxes; the box of a key that takes its value from a list, such as
the unit, is a drop-down box that can also be typed in.  Both only show and
collect text: what a change means is decided by MetadataEditor in gui.py, and
the window applies it.

Both take `short`, the window's "Short names" switch: off, keys and values
are shown as they are stored; on, the usual fields go by their labels and
their values lose the prefix.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from .checks import ERROR, WARNING
from .columns import ColumnDescription, ColumnProperty
from .gui import (COLUMN_ROW, MetadataEditor, OutlineRow, line_value, listed_values,
                  value_line)
from .values import ValueChoice

NOT_IN_HEADER = "(not in the header)"
NOT_SET = "(not set)"
NO_HEADER = "This table has no header row."
_NOTE_COLOR = "#8a5a00"
_QUIET_COLOR = "#666"
_UNSET_COLOR = "#888"
# The tint of a row a check has a finding about, by the finding's severity.
_MARK_COLORS = {WARNING: "#fff1c2", ERROR: "#f9d4d4"}

# Called with one of the editor's changes and its arguments; shows any error.
Apply = Callable[..., None]
# Given a key, the values to offer for it on the column the form shows.
ValuesOf = Callable[[str], List[ValueChoice]]


def tint_marked_rows(tree: ttk.Treeview) -> None:
    """Give a table the tags that tint its marked rows; a row's tag is its severity."""
    for severity, color in _MARK_COLORS.items():
        tree.tag_configure(severity, background=color)


def column_label(column: ColumnDescription) -> str:
    """A column's name, marked when the header row does not have it."""
    return column.name if column.in_header else "%s %s" % (column.name, NOT_IN_HEADER)


class NotesLine(tk.Label):
    """The notes about the columns as they stand; they are shown, never stored."""

    def __init__(self, parent) -> None:
        super().__init__(parent, foreground=_NOTE_COLOR, anchor="nw", justify="left")
        self.bind("<Configure>", lambda e: self.configure(wraplength=e.width))

    def show(self, notes: List[str]) -> None:
        """Show the notes, one on each line; nothing when there are none."""
        self.configure(text="\n".join(notes))


class ColumnOutline(ttk.Frame):
    """Every column of the table as a heading, with its keys and values listed beneath.

    A line is changed as a row of "All entries" is: through the window's
    Add, Edit and Delete, or a double click.
    """

    def __init__(self, parent, editor: MetadataEditor, short: tk.BooleanVar) -> None:
        super().__init__(parent)
        self.editor = editor
        self.short = short
        self.notes = NotesLine(self)
        self.notes.pack(side="bottom", fill="x", pady=(4, 0))
        self.tree = ttk.Treeview(self, columns=("value",), show="tree headings",
                                 selectmode="browse")
        self.tree.heading("#0", text="Column and key", anchor="w")
        self.tree.heading("value", text="Value", anchor="w")
        self.tree.column("#0", width=280, stretch=False)
        self.tree.column("value", width=440)
        self.tree.tag_configure("unset", foreground=_UNSET_COLOR)
        tint_marked_rows(self.tree)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

    def refresh(self) -> None:
        """Show the columns as the editor has them, keeping the selection and what is folded."""
        selected = self.selected_row()
        folded = [row for row in self.tree.get_children() if not self.tree.item(row, "open")]
        self.tree.delete(*self.tree.get_children())
        marked = self.editor.row_severities()
        for number, (column, rows) in enumerate(self.editor.outline()):
            heading = COLUMN_ROW + str(number)
            self.tree.insert("", "end", iid=heading, text=column_label(column),
                             open=heading not in folded, tags=_mark_tags(marked, heading))
            for row in rows:
                self._insert(heading, row, _mark_tags(marked, row.row_id))
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)
        self.notes.show(self.editor.column_notes())

    def _insert(self, heading: str, row: OutlineRow, mark: Tuple[str, ...]) -> None:
        short = self.short.get()
        if row.value is None:
            self.tree.insert(heading, "end", iid=row.row_id, text=row.prop.name(short),
                             values=(NOT_SET,), tags=("unset",))
            return
        value = row.prop.shown(row.value, short).replace("\n", " / ")
        self.tree.insert(heading, "end", iid=row.row_id, text=row.prop.name(short),
                         values=(value,), tags=mark)

    def commit(self) -> None:
        """Nothing is typed into the outline itself, so nothing waits to be applied."""

    def selected_row(self) -> str:
        """The id of the selected line, or "" when nothing is selected."""
        selection = self.tree.selection()
        return selection[0] if selection else ""

    def selected_column(self) -> Optional[str]:
        """The name of the column that is selected or holds the selected line, if any."""
        row = self.selected_row()
        heading = row if row.startswith(COLUMN_ROW) else self.tree.parent(row) if row else ""
        if not heading:
            return None
        return self.editor.columns()[int(heading[len(COLUMN_ROW):])].name


class FieldBox:
    """One box of the column form: a key of the column, and the text typed for it.

    A key that takes its value from a list gets a drop-down box.  Its list is
    made when it is opened: narrowed by half-typed text, otherwise complete.
    Picking a line puts in its value and applies it; other text can be typed.
    """

    def __init__(self, parent, prop: ColumnProperty, apply: Callable[["FieldBox"], None],
                 values_of: ValuesOf) -> None:
        self.key = prop.key
        self.apply = apply
        self.values_of = values_of
        self.short = False
        self.text = tk.StringVar()
        self.label = ttk.Label(parent)
        self.has_list = bool(values_of(prop.key))
        if self.has_list:
            self.entry = ttk.Combobox(parent, textvariable=self.text, postcommand=self.fill_list)
            self.entry.bind("<<ComboboxSelected>>", lambda e: self._picked())
        else:
            self.entry = ttk.Entry(parent, textvariable=self.text)
        # The key a usual field is stored under, shown while it goes by its label.
        self.stored_as = ttk.Label(parent, foreground=_QUIET_COLOR)
        self.entry.bind("<FocusOut>", lambda e: self._left())
        self.entry.bind("<Return>", lambda e: apply(self))

    def place(self, row: int) -> None:
        """Put the box in a row of the form."""
        self.label.grid(row=row, column=0, sticky="w", padx=(12, 8))
        self.entry.grid(row=row, column=1, sticky="ew", pady=1)
        self.stored_as.grid(row=row, column=2, sticky="w", padx=(8, 0))

    def show(self, prop: ColumnProperty, short: bool) -> None:
        """Show the key's value; a key holding several values cannot be typed over."""
        self.short = short
        self.label.configure(text=prop.name(short))
        self.stored_as.configure(text=prop.key if prop.name(short) != prop.key else "")
        self.text.set(prop.text(short))
        several = len(prop.values) > 1
        if self.has_list:
            # A read-only drop-down box could still be picked from, so it is switched off.
            self.entry.state(["disabled"] if several else ["!disabled"])
        else:
            self.entry.state(["readonly"] if several else ["!readonly"])

    def fill_list(self) -> None:
        """Fill the drop-down list for the text now in the box."""
        found = listed_values(self.text.get(), self.values_of(self.key))
        self.entry.configure(values=[value_line(choice, self.short) for choice in found])

    def _left(self) -> None:
        """The box lost the focus: apply its text, unless its own list was just opened."""
        # The open list is a child window of the box; half-typed text is not final yet.
        if self._focused().startswith(str(self.entry) + "."):
            return
        self.apply(self)

    def _focused(self) -> str:
        """Tk's name for the widget the keyboard is in; empty when it is in none of ours."""
        return str(self.entry.tk.call("focus"))

    def _picked(self) -> None:
        """A line was picked from the list: keep its value, drop its description, apply."""
        self.text.set(line_value(self.text.get()))
        self.entry.selection_clear()
        self.apply(self)


class ColumnForm(ttk.Frame):
    """The columns as a table, and the selected one as a form with a box for each key."""

    def __init__(self, parent, editor: MetadataEditor, short: tk.BooleanVar,
                 apply: Apply) -> None:
        super().__init__(parent)
        self.editor = editor
        self.short = short
        self.apply = apply
        # The column the form shows; what is typed is applied to this one.
        self.current: Optional[str] = None
        self.boxes: List[FieldBox] = []
        self.notes = NotesLine(self)
        self.notes.pack(side="bottom", fill="x", pady=(4, 0))
        self.form = ttk.Frame(self)
        self.form.pack(side="bottom", fill="x", pady=(6, 0))
        self.form.columnconfigure(1, weight=1)
        self.heading = tk.StringVar()
        ttk.Label(self.form, textvariable=self.heading).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 2))
        self.tree = self._build_table()

    def _build_table(self) -> ttk.Treeview:
        names = ["column"] + [field.name for field in self.editor.usual] + ["others"]
        tree = ttk.Treeview(self, columns=names, show="headings", selectmode="browse", height=4)
        tree.heading("column", text="Column", anchor="w")
        tree.column("column", width=150, stretch=False)
        for field in self.editor.usual:
            tree.column(field.name, width=120)
        tree.heading("others", text="Other keys", anchor="w")
        tree.column("others", width=120)
        scroll = ttk.Scrollbar(self, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", lambda e: self._selection_changed())
        return tree

    def refresh(self) -> None:
        """Show the columns as the editor has them, keeping the selected one selected."""
        short = self.short.get()
        columns = self.editor.columns()
        names = [column.name for column in columns]
        if self.current not in names:
            self.current = names[0] if names else None
        for field in self.editor.usual:
            self.tree.heading(field.name, text=field.label if short else field.key, anchor="w")
        self.tree.delete(*self.tree.get_children())
        for number, column in enumerate(columns):
            self.tree.insert("", "end", iid=str(number), values=_table_row(column, short))
        if self.current is not None:
            self.tree.selection_set(str(names.index(self.current)))
        self._show_current(columns, short)
        self.notes.show(self.editor.column_notes())

    def commit(self) -> None:
        """Apply every box whose text has not yet been applied."""
        if self.current is None:
            return
        pending = [(box.key, box.text.get()) for box in self.boxes]
        for key, text in pending:
            self.apply(self.editor.set_column_value, self.current, key, text)

    def selected_column(self) -> Optional[str]:
        """The name of the column the form shows, if any."""
        return self.current

    def _apply_box(self, box: FieldBox) -> None:
        # A box that has been replaced may still report losing the focus.
        if self.current is not None and box in self.boxes:
            self.apply(self.editor.set_column_value, self.current, box.key, box.text.get())

    def _values_of(self, key: str) -> List[ValueChoice]:
        """The values to offer for a key of the column shown; its kind's units come first."""
        if self.current is None:
            return []
        return self.editor.value_choices(self.editor.column_key_start(self.current) + key)

    def _selection_changed(self) -> None:
        """Turn the form to the column now selected, applying what was typed for the last."""
        selection = self.tree.selection()
        names = [column.name for column in self.editor.columns()]
        if not selection or int(selection[0]) >= len(names):
            return
        chosen = names[int(selection[0])]
        if chosen == self.current:
            return
        self.commit()
        self.current = chosen
        self.refresh()

    def _show_current(self, columns: List[ColumnDescription], short: bool) -> None:
        shown = [column for column in columns if column.name == self.current]
        properties = shown[0].properties() if shown else []
        self.heading.set(column_label(shown[0]) if shown else NO_HEADER)
        if [prop.key for prop in properties] != [box.key for box in self.boxes]:
            self._build_boxes(properties)
        for box, prop in zip(self.boxes, properties):
            box.show(prop, short)

    def _build_boxes(self, properties: List[ColumnProperty]) -> None:
        """A box for each key of the column shown, replacing the boxes of the last one."""
        for box in self.boxes:
            for widget in (box.label, box.entry, box.stored_as):
                widget.destroy()
        self.boxes = [FieldBox(self.form, prop, self._apply_box, self._values_of)
                      for prop in properties]
        for row, box in enumerate(self.boxes):
            box.place(row + 1)


def _mark_tags(marked: Dict[str, str], row_id: str) -> Tuple[str, ...]:
    """The tags that tint a row: its severity when a check has a finding about it."""
    return (marked[row_id],) if row_id in marked else ()


def _table_row(column: ColumnDescription, short: bool) -> List[str]:
    """A column as a row of the form's table: its name, the usual fields, its other keys."""
    usual = [prop.text(short) for prop in column.properties() if prop.field is not None]
    return [column_label(column)] + usual + [", ".join(column.other_keys)]
