"""The window's two views of a table's columns. Importing this module needs Tkinter.

ColumnGrid shows every column as a row of boxes to type into.  ColumnForm
shows the columns as a table and the selected one as a form beneath it.  Both
only show and collect text: what a change means is decided by MetadataEditor
in gui.py, and the window applies it.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from .columns import COLUMN_FIELDS, ColumnDescription, ColumnField
from .gui import MetadataEditor

NOT_IN_HEADER = "(not in the header)"
# The width of each field's box in characters; the last one takes the room left over.
BOX_WIDTHS: Dict[str, int] = {"unit": 16, "kind": 22, "type": 10, "desc": 28}
_NOTE_COLOUR = "#8a5a00"
_QUIET_COLOUR = "#666"

# Called with one of the editor's changes and its arguments; shows any error.
Apply = Callable[..., None]


def other_keys_text(column: ColumnDescription) -> str:
    """What a column view says about the keys of a column that are not one of the fields."""
    if not column.other_keys:
        return ""
    return "also: %s" % ", ".join(column.other_keys)


def column_label(column: ColumnDescription) -> str:
    """A column's name, marked when the header row does not have it."""
    return column.name if column.in_header else "%s %s" % (column.name, NOT_IN_HEADER)


class NotesLine(tk.Label):
    """The notes about the columns as they stand; they are shown, never stored."""

    def __init__(self, parent) -> None:
        super().__init__(parent, foreground=_NOTE_COLOUR, anchor="nw", justify="left")
        self.bind("<Configure>", lambda e: self.configure(wraplength=e.width))

    def show(self, notes: List[str]) -> None:
        """Show the notes, one on each line; nothing when there are none."""
        self.configure(text="\n".join(notes))


class FieldBox:
    """One box of a column view: a field of a column, and the text typed for it."""

    def __init__(self, parent, field: ColumnField, apply: Callable[["FieldBox"], None]) -> None:
        self.field = field
        self.column = ""
        self.text = tk.StringVar()
        self.entry = ttk.Entry(parent, textvariable=self.text, width=BOX_WIDTHS[field.name])
        self.entry.bind("<FocusOut>", lambda e: apply(self))
        self.entry.bind("<Return>", lambda e: apply(self))

    def show(self, column: ColumnDescription) -> None:
        """Show a column's value; a field holding several values cannot be typed over."""
        self.column = column.name
        self.text.set(column.shown(self.field))
        several = len(column.values.get(self.field.name, ())) > 1
        self.entry.state(["readonly"] if several else ["!readonly"])


class ColumnGrid(ttk.Frame):
    """Every column of the table as a row of boxes, one box for each field."""

    def __init__(self, parent, editor: MetadataEditor, apply: Apply) -> None:
        super().__init__(parent)
        self.editor = editor
        self.apply = apply
        self.boxes: List[FieldBox] = []
        # What the rows were built for; they are built again only when this changes.
        self.shape: List[Tuple[str, str]] = []
        self.notes = NotesLine(self)
        self.notes.pack(side="bottom", fill="x", pady=(4, 0))
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.rows = ttk.Frame(self.canvas)
        self.rows.columnconfigure(len(COLUMN_FIELDS), weight=1)
        window = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            window, width=e.width))

    def refresh(self) -> None:
        """Show the columns as the editor has them, keeping the box being typed in."""
        columns = self.editor.columns()
        shape = [(column_label(column), other_keys_text(column)) for column in columns]
        if shape != self.shape:
            self._build(columns)
            self.shape = shape
        for number, column in enumerate(columns):
            for box in self.boxes[number * len(COLUMN_FIELDS):(number + 1) * len(COLUMN_FIELDS)]:
                box.show(column)
        self.notes.show(self.editor.column_notes())

    def commit(self) -> None:
        """Apply every box whose text has not yet been applied."""
        pending = [(box.column, box.field, box.text.get()) for box in self.boxes]
        for name, field, text in pending:
            self._change(name, field, text)

    def _change(self, name: str, field: ColumnField, text: str) -> None:
        """Hand one box's text to the editor, which ignores text that has not changed."""
        self.apply(self.editor.set_column_field, name, field, text)

    def _apply_box(self, box: FieldBox) -> None:
        # A box that has been replaced may still report losing the focus.
        if box in self.boxes:
            self._change(box.column, box.field, box.text.get())

    def _build(self, columns: List[ColumnDescription]) -> None:
        self.boxes = []
        for child in self.rows.winfo_children():
            child.destroy()
        ttk.Label(self.rows, text="Column").grid(row=0, column=0, sticky="w", padx=(0, 8))
        for position, field in enumerate(COLUMN_FIELDS):
            ttk.Label(self.rows, text=field.label).grid(row=0, column=position + 1, sticky="w")
        if not columns:
            ttk.Label(self.rows, text="This table has no header row.",
                      foreground=_QUIET_COLOUR).grid(row=1, column=0, columnspan=3, sticky="w")
        for number, column in enumerate(columns):
            self._build_row(number + 1, column)

    def _build_row(self, row: int, column: ColumnDescription) -> None:
        ttk.Label(self.rows, text=column_label(column)).grid(
            row=row, column=0, sticky="w", padx=(0, 8), pady=1)
        for position, field in enumerate(COLUMN_FIELDS):
            box = FieldBox(self.rows, field, self._apply_box)
            box.entry.grid(row=row, column=position + 1, sticky="ew", padx=(0, 4), pady=1)
            box.entry.bind("<FocusIn>", lambda e: self._bring_into_view(e.widget), add="+")
            self.boxes.append(box)
        ttk.Label(self.rows, text=other_keys_text(column), foreground=_QUIET_COLOUR).grid(
            row=row, column=len(COLUMN_FIELDS) + 1, sticky="w")

    def _bring_into_view(self, widget) -> None:
        """Scroll so that the box now being typed in can be seen."""
        self.update_idletasks()
        height = max(self.rows.winfo_height(), 1)
        top, bottom = widget.winfo_y(), widget.winfo_y() + widget.winfo_height()
        seen_from = self.canvas.canvasy(0)
        seen_to = seen_from + self.canvas.winfo_height()
        if top < seen_from:
            self.canvas.yview_moveto(top / height)
        elif bottom > seen_to:
            self.canvas.yview_moveto((bottom - self.canvas.winfo_height()) / height)


class ColumnForm(ttk.Frame):
    """The columns as a table, and the selected one as a form of labelled boxes."""

    def __init__(self, parent, editor: MetadataEditor, apply: Apply) -> None:
        super().__init__(parent)
        self.editor = editor
        self.apply = apply
        # The column the form shows; what is typed is applied to this one.
        self.current: Optional[str] = None
        self.notes = NotesLine(self)
        self.notes.pack(side="bottom", fill="x", pady=(4, 0))
        self.form = ttk.Frame(self)
        self.form.pack(side="bottom", fill="x", pady=(6, 0))
        self.form.columnconfigure(1, weight=1)
        self.heading = tk.StringVar()
        ttk.Label(self.form, textvariable=self.heading).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 2))
        self.boxes = [self._build_box(row + 1, field) for row, field in enumerate(COLUMN_FIELDS)]
        self.others = tk.StringVar()
        ttk.Label(self.form, textvariable=self.others, foreground=_QUIET_COLOUR).grid(
            row=len(COLUMN_FIELDS) + 1, column=1, columnspan=2, sticky="w")
        self.tree = self._build_table()

    def _build_box(self, row: int, field: ColumnField) -> FieldBox:
        ttk.Label(self.form, text=field.label).grid(row=row, column=0, sticky="w", padx=(12, 8))
        box = FieldBox(self.form, field, self._apply_box)
        box.entry.grid(row=row, column=1, sticky="ew", pady=1)
        # The key the field is stored under, for those who also use "All entries".
        ttk.Label(self.form, text=field.key, foreground=_QUIET_COLOUR).grid(
            row=row, column=2, sticky="w", padx=(8, 0))
        return box

    def _build_table(self) -> ttk.Treeview:
        names = ["column"] + [field.name for field in COLUMN_FIELDS]
        tree = ttk.Treeview(self, columns=names, show="headings", selectmode="browse", height=5)
        tree.heading("column", text="Column")
        tree.column("column", width=180, stretch=False)
        for field in COLUMN_FIELDS:
            tree.heading(field.name, text=field.label)
            tree.column(field.name, width=BOX_WIDTHS[field.name] * 8)
        scroll = ttk.Scrollbar(self, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", lambda e: self._selection_changed())
        return tree

    def refresh(self) -> None:
        """Show the columns as the editor has them, keeping the selected one selected."""
        columns = self.editor.columns()
        names = [column.name for column in columns]
        if self.current not in names:
            self.current = names[0] if names else None
        self.tree.delete(*self.tree.get_children())
        for number, column in enumerate(columns):
            values = [column_label(column)] + [column.shown(field) for field in COLUMN_FIELDS]
            self.tree.insert("", "end", iid=str(number), values=values)
        if self.current is not None:
            self.tree.selection_set(str(names.index(self.current)))
        self._show_current(columns)
        self.notes.show(self.editor.column_notes())

    def commit(self) -> None:
        """Apply every box whose text has not yet been applied."""
        if self.current is None:
            return
        pending = [(box.field, box.text.get()) for box in self.boxes]
        for field, text in pending:
            self.apply(self.editor.set_column_field, self.current, field, text)

    def _apply_box(self, box: FieldBox) -> None:
        if self.current is not None:
            self.apply(self.editor.set_column_field, self.current, box.field, box.text.get())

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

    def _show_current(self, columns: List[ColumnDescription]) -> None:
        shown = [column for column in columns if column.name == self.current]
        for box in self.boxes:
            box.entry.state(["!disabled"] if shown else ["disabled"])
        if not shown:
            self.heading.set("This table has no header row.")
            self.others.set("")
            return
        self.heading.set(column_label(shown[0]))
        self.others.set(other_keys_text(shown[0]))
        for box in self.boxes:
            box.show(shown[0])

