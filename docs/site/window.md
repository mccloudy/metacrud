# The window

`metacrud gui FILE` opens a window on a file's metadata, and so does the
right-click "Show metadata" entry the installers add. `metacrud gui` alone
opens it empty, with an Open button. The window needs Tkinter, which comes
with most Python installations; the command line works without it.

Everything the window does is also a command: it reads and writes the same
entries, and nothing is stored about the window itself.

## Views

The View bar chooses how the entries are shown.

| View | What it shows |
|---|---|
| Sectioned | The entries under a heading for each template in use, then under the name of the vocabulary each key comes from. A template's fields that have no value yet are gray rows; double-click one to fill it in. A heading folds its rows away. |
| All entries | The stored entries alone, one to a row, in order of key. |
| Column outline | For a table: each column as a heading with its keys beneath. |
| Column form | For a table: a list of the columns, and a box for each key of the one selected. |

The two column views are offered for CSV and TSV files and for workbooks.
For a workbook a "Sheet" box, in a row of its own under the View bar,
chooses the sheet whose columns they show. "Short names" shows the column
views by field labels and without prefixes; otherwise they show keys and
values as stored.

## Adding and changing

Add, Edit and Delete work on the selected row, and a double click edits it.
In the Add dialog the known keys are listed as you type, each with what it
means; Tab completes a half-typed key, as in a terminal, and Enter goes on
to the value. For a key that takes its value from a list (units, quantity
kinds, data types, document types) the values are listed too and can be
searched by name, word or symbol. Any key and any value may be typed all the
same.

Resting the pointer on a row, or selecting it, shows what its key means.

"Templates..." chooses the templates whose fields are expected of the file.

## Marks

A row that `metacrud check` would report is marked: `!` and an amber tint for
a warning, `!!` and a red tint for an error. The description line and the
note shown on hover say what was found.

## Saving

Save writes the file the same way the commands do: only its metadata
changes, and what was written is read back before the file is replaced.
When a format objects to a change, such as an EPUB left without its title,
the window asks before going on. Anything the user should know about the
write is shown after "Saved." in the status line.

## Help

The Help button, or F1, shows the guide, the worked examples and the other
help topics, the same text as `metacrud help`.

## Settings

`[window]` in `metacrud.conf` sets how the window starts:

```text
[window]
short names = no
view = sectioned
sections = expanded
```

`view` is one of `sectioned`, `all entries`, `column outline` and `column
form`; a column view named for a file that is not a table falls back to
`sectioned`. `sections` is `expanded` or `collapsed`.
