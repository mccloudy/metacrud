# Commands

```
metacrud set    FILE KEY=VALUE ...     create or replace
metacrud add    FILE KEY=VALUE ...     append another value to a key
metacrud list   FILE [--json]          show everything, each part of the file under a heading
metacrud list   FILE --flat            one entry on each line, with full keys
metacrud list   FILE --template [NAME] also show the template fields the file lacks
metacrud apply  FILE --template NAME   write the templates' suggested values
                                      (--template may be repeated; --no-default
                                      leaves the default template out)
metacrud get    FILE KEY               print one key's values
metacrud delete FILE KEY ...           remove keys
metacrud clear  FILE                   remove all metadata
metacrud column FILE NAME [FIELD=VALUE ...]  describe a column of a table, or of a
                                      workbook's sheet with --sheet NAME
metacrud columns FILE [--json]         the columns of a table and their descriptions
metacrud check  FILE ...               report likely slips: mistyped keys and values, a unit
                                      that does not fit its quantity kind, a described
                                      column the table lacks, template fields not set
metacrud prefix FILE [NAME=IRI ...]    list or declare prefixes
metacrud compact FILE ...              drop the earlier metadata updates kept in PDFs
metacrud copy   SOURCE TARGET          copy metadata between files, any formats
metacrud export FILE --format turtle   Turtle, RDF/XML (rdfxml), json or lines
metacrud templates [FILE]              the templates that can be used by name, and their folders
metacrud config [FILE]                 the configuration files and the settings in force
metacrud config --example DIR          write an example configuration, template and vocabulary
metacrud formats                       supported formats
metacrud terms  [PREFIX [SEARCH]]      the vocabularies, the terms of one, or a search
metacrud gui    [FILE]                 open the window
metacrud help   [TOPIC] [--markdown]   the guide, worked examples, a starter template,
                                      an example configuration
metacrud completion SHELL              a Tab-completion script: bash, zsh or powershell
```

**Help with keys.** You can type any key, but you do not have to remember
them. In the window, the Add dialog lists the known keys as you type, shows
what each means, and completes a half-typed key when you press Tab. For a key
that takes its value from a list (units, quantity kinds, data types, document
types) the dialog also lists the values, searchable by name, word or symbol;
a double click picks. In the
main window, resting the mouse on a row, or selecting it, shows what its key
means. On the
command line, Tab completes commands, options, keys, and the values of the
keys that take them from a list (units, quantity kinds, data types, document
types) once completion is
loaded for your shell: `eval "$(metacrud completion bash)"` (or `zsh`), or in
PowerShell `metacrud completion powershell | Out-String | Invoke-Expression`.
The Linux installer sets it up for bash and zsh. A key that looks like a slip
is stored as typed with a note (`dc:creater is not a dc term; did you mean
dc:creator?`), and an unknown prefix is refused with the nearest known one.

`set`, `add`, `delete`, `clear`, `column`, `prefix`, `apply` and `copy` accept `--backup`
to keep the original as `FILE.bak`, and `--force` to write what the file's
format does not allow, which is otherwise refused: removing the identifier,
title or language of an EPUB book, an empty value in an EPUB 3 book, or
storing in a file that keeps XMP a value XMP has no place for (a date such
as `next week`, a second `dc:identifier`). In Python, `metacrud.write(path, metadata, force=True)`,
and `metacrud.objections(path, metadata)` says beforehand what a write would
be refused for.

**PDFs do not grow.** A PDF is changed by adding an update to its end; the
pages are never rewritten. Left alone, every edit would stay in the file, so
each write first drops the updates at the end of the file that changed
nothing but metadata and adds one in their place. The file stays about one
update larger than the original however often it is edited, and a deleted
value is gone from it. An update that changed anything else (a filled form, a
signature) is kept, with everything before it, so signed content is never
touched. `--no-compact` on a command that writes, or `compact = no` in
`metacrud.conf`, keeps the earlier updates; `--compact` overrides that setting
for one command, and `metacrud compact FILE ...` drops them without changing
the metadata.

**JSON files and notebooks.** The metadata is one member named `metacrud` of
the file's top-level object (of a notebook's `metadata`); nothing else in the
file is rewritten. It is JSON-LD by default, which any RDF or JSON-LD tool
reads as statements about the file. A plain form (`entries` and `prefixes`)
is there for whoever wants a shape a few lines of script can read: set
`form = plain` under `[json]` in `metacrud.conf`. Both forms are always read,
a file keeps the form it has, and `--json-form plain|json-ld` on a command
that writes converts it. The guide shows both side by side.

**Pictures, PDF, sound and video.** These keep the metadata as XMP, in one of
two forms that are both always read. Plain, the default, keeps a key about a
part of the file as one readable line and a value as the text you gave, with
a list of what each prefix stands for so it can always be turned into RDF.
RDF describes each column as a structure of its own and writes a value that
names a term as a link. Set `form = rdf` under `[xmp]` in `metacrud.conf`, or
give `--xmp-form plain|rdf` to a command that writes to convert a file.
`metacrud export` gives full RDF from either.

**Large metadata in a JPEG.** One JPEG segment holds under 64 KB. A larger
packet is stored as Extended XMP, the XMP specification's way: the largest
values move to further segments and the rest stay in the standard packet,
which every reader finds. A reader that knows only the standard packet does
not see the values that moved. A file whose extended segments do not match
its packet is read from the standard packet alone, with a note, and is not
written to.

**Checking.** `metacrud check FILE ...` changes nothing and prints one line for
each thing that looks like a slip, or nothing for a clean file:

```
data.csv: dc:creater: warning: not a dc term; did you mean dc:creator?
data.csv: column[depth].qudt:hasUnit: error: unit:M not a unit of quantitykind:Mass
```

The exit status is 1 when there is an error, and with `--strict` when there
is a warning too, so it can run in a script. Template fields are checked as
`metacrud list --template` shows them (`--template NAME`, `--no-default`). The
window marks the same rows, `!` for a warning and `!!` for an error.

## Examples

```
metacrud set report.docx title="Q3 Sales" author="Jane Doe" owner=Finance project=Apollo
metacrud add report.docx keywords=sales keywords=finance
metacrud add --split , report.docx keywords=budget,forecast    # the same, typed as one
metacrud list report.docx

metacrud set data.csv title="Station 12 weather observations"
metacrud column data.csv air_temp unit=DEG_C kind=Temperature desc="Air temperature at 2 m"
metacrud column data.csv pressure unit=HectoPA type=decimal
metacrud columns data.csv

metacrud set main.py title="Ingest job" owner="Data team" dcterms:license=MIT
metacrud set notes.md author="Jane Doe" keywords=design

metacrud prefix photo.jpg acme=http://acme.example/ns/
metacrud set photo.jpg acme:assetId=A-1042
```

**Columns of a table.** `metacrud column` describes one column of a CSV or TSV
file, or of a sheet of a workbook, by four fields: `unit` and `kind` (a QUDT unit and quantity kind), `type`
(the kind of value) and `desc` (a description). It writes ordinary keys about
that column, such as `column[air_temp].qudt:hasUnit = unit:DEG_C`, which
`metacrud set` can also write directly, in any format. A field with nothing
after the `=` is removed. Any other key of a column is given in full in place
of a field's name (`dcterms:source="Sensor 4"`). A column that is not in the header row, or a unit or
quantity kind that is not in the bundled QUDT lists, is stored as typed and
reported with a note; the note is never written into the file.
`metacrud columns` lists every column of the header row with what is known
about it, and marks a described column the header row no longer has.
This works on `.csv`, `.tsv` and `.tab` files, read as comma-separated or, for
the last two, tab-separated, and on workbooks (`.xlsx`, `.ods`). A workbook
has a table on each sheet, so a column there is a part of its sheet,
`sheet[Summary].column[depth].qudt:hasUnit`, and both commands take
`--sheet NAME` (not needed when the workbook has one sheet). A sheet's header
row is its first row with content; the cells are never changed. As RDF a
sheet is a `csvw:table` of CSV on the Web's group of tables, named by an
`rdfs:label`; CSV on the Web itself has no word for a sheet.

In the window, a table has four views, chosen in the View bar; for a workbook
a "Sheet" box in a row under it chooses the sheet whose columns the column
views show. "Sectioned" and
"All entries" are the lists of keys and values that every file has: the first
under a heading per template and vocabulary, with the fields not yet set, the
second only what is stored. Both list keys in alphabetical order; under a
heading, the fields that are set come before those that are not. "Column outline" shows
each column of the table as a heading with its keys listed beneath it, changed
with Add, Edit and Delete as in "All entries". "Column form" lists the columns
and shows the selected one as a form with a box for each key; a box is applied
when you leave it or press Enter, and an empty box removes the key. The boxes
for the unit, the quantity kind and the data type open a list of values to
pick from, narrowed by what is half typed; any other value can still be
typed. Both
always list the four fields and then any other key the column has, and Add
puts any key on the selected column. Keys and values are shown as stored
(`qudt:hasUnit`, `unit:DEG_C`); "Short names" shows `Unit` and `DEG_C`
instead, and a unit may be typed either way. Notes about a column, unit or
quantity kind that looks like a slip appear under the view and are not stored.
Nothing is written until Save.

Keys are `prefix:name`. Bare names work too: `title`, `author`, `summary`,
`keywords`, `owner`, `rights` map to Dublin Core and XMP terms, and anything
else goes under `local:`, a namespace for your own words.
