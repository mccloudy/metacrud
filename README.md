# metacrud

Embed metadata inside files that survives transfer. Each format uses its
own standard slot (XMP in images and PDFs, document properties in Office
files, the title and `meta` elements of a web page, a comment block in text,
CSV and source code), and one tool gives the same view of all of them. The
reasons behind these choices are under
[Principles and conventions](#principles-and-conventions).

Needs Python 3.8 or later (tested on 3.13). No packages to install, with one
exception: HDF5 and NetCDF-4 files are handled through the h5py package
(`pip install h5py`), and are refused with a sentence saying so where it is
missing. Every other kind of file needs Python alone.

New to this? Read [the guide](metacrud/help/guide.md): it goes from a first
labeled file to a data table with units and a template for a team, and
[the worked examples](metacrud/help/examples.md) show complete cases. Both are
also in the tool itself, as plain text for the terminal: `metacrud help syntax`
and `metacrud help examples`. The window has a Help button (or press F1) that
shows them. On Linux the installer adds manual pages as well: `man metacrud`,
`man metacrud-guide` and `man metacrud-examples`.

## Run it

```
python dist/metacrud.pyz list report.pdf          # single-file build
python -m metacrud list report.pdf                # from this folder
```

Install the `metacrud` command, its short name `mcrud`, and the right-click
"Show metadata" entry:

```
sh integration/linux/install.sh
powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath
```

## Use it from Python

Everything the command does can be done from Python with `import metacrud`.
Nothing else needs installing.

```python
import metacrud

md = metacrud.read("weather.csv")                  # the file's metadata
md.set("dc:title", ["Station 12 weather observations"])
md.add("dc:subject", "weather")
metacrud.set_column_fields(md, "air_temp", {"unit": "DEG_C", "desc": "Air temperature"})
metacrud.write("weather.csv", md)                  # only the metadata in the file changes

for entry in metacrud.read("weather.csv").entries:
    print(metacrud.format_key(entry.scope, entry.key), "=", entry.value)

for finding in metacrud.check("weather.csv"):      # what may be a slip
    print(finding.line("weather.csv"))

print(metacrud.to_turtle(md))                      # the same metadata as RDF
```

Every function and class has a docstring with its arguments, what it
returns, the errors it raises and an example that the tests run:
`help(metacrud)` lists them by what they are for, and `help(metacrud.write)`
shows one. Every error metacrud reports is a `metacrud.MetacrudError`.
[The package's README](metacrud/README.md#using-it-from-python) walks through
templates, vocabularies, columns, known keys and values.

## Commands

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

## Standard fields and templates

A template is a list of fields every file should have. The built-in one,
`dublin-core`, is the 15 Dublin Core elements: title, creator, subject,
description, publisher, contributor, date, type, format, identifier, source,
language, relation, coverage and rights.

A template never puts a blank field into a file. It shows what is missing:

```
metacrud list report.pdf --template
```

prints the file's metadata, then the template fields it has no value for. The
window's "Sectioned" view shows the same fields as gray rows below the stored
ones; double-click a gray row to fill it in.

### Writing your own template

The guide has a fuller section on templates, and `metacrud help template`
prints a commented starter to save and edit
(`metacrud help template > team.template`).

A template is a small text file, one field per line, in the same form as the
metadata itself:

```
# Fields every dataset in the team should have
@prefix acme = http://acme.example/ns/

dc:title
dc:creator
dc:publisher = Acme Ltd
dc:rights = CC BY 4.0
acme:reviewed = no
column[air_temp].qudt:hasUnit = unit:DEG_C
```

- A key on its own is a field that should be filled in.
- `key = value` also suggests a value. A suggestion is shown, and offered in
  the window's edit box, but is not stored until someone confirms it.
- The aliases work here too (`title`, `author`, `publisher`, ...).
- A prefix that is not built in must be declared with an `@prefix` line.
- Lines starting with `#` are comments.
- `@title Weather team` gives the heading the template's fields are shown
  under; without it the heading is the file's name.

Use it by giving its path:

```
metacrud list data.csv --template team.template
metacrud gui  data.csv --template team.template
```

To write every suggested value the file lacks in one go:

```
metacrud apply data.csv --template team.template
```

`apply` never replaces a value the file already has and never writes a blank.
The window's "Apply suggestions" button does the same, and takes effect on Save.

### Several templates on one file

A template you name is used together with the default one (`dublin-core`,
unless `metacrud.conf` says otherwise), and `--template` can be given more
than once:

```
metacrud list notes.md --template ttrpg --template astronomy
metacrud list notes.md --template ttrpg --no-default
```

- The default comes first, then the others in the order named.
  `--no-default` leaves the default out.
- `metacrud list` prints one "Not set" list per template. A field that two
  templates have is listed once, under the first.
- When two templates suggest a value for the same key, the last one wins.
- Two templates that give one prefix different addresses cannot be combined.
- In the window, the Templates button lists the templates with check boxes.
  The "Sectioned" view shows the entries under a heading per template
  ("Template dublin-core"), and those in no template under the name of their
  key's vocabulary; "All entries" lists them with no headings. The Add
  dialog groups the keys it offers by vocabulary only.

Nothing about the templates used is stored in the file.

### A template library and `metacrud.conf`

A team keeps its templates in a folder (on the machine, on a shared drive or in
a checked-out repository) and tells metacrud where it is, once. A template in
such a library is a file `NAME.template` and is used by name:
`--template team`. metacrud never fetches templates from the internet.

The folder is named in a configuration file, `metacrud.conf`:

```
[templates]
library =
    ~/metacrud-templates
    //server/share/team-templates
default = team

[window]
short names = yes

[values]
split = ;

[pdf]
compact = no

[json]
form = plain

[column fields]
source = dcterms:source
type =
```

- `library`: one folder on each line, searched in that order, then the
  built-in template. A relative folder is beside the `metacrud.conf` naming it.
  A library template named `dublin-core` replaces the built-in one.
- `default`: the template used on every file, in the window too, in place of
  `dublin-core`. For several, write one on each line.
- `short names`: whether the window's column views start with "Short names" checked.
- `view`: the view the window opens with: `sectioned` (the default), `all entries`,
  `column outline` or `column form`.
- `sections`: how the sections of the sectioned view start: `expanded` (the
  default) or `collapsed`.
- `split`: a separator `set` and `add` split values at, as if `--split` were
  typed each time; `--no-split` turns it off for one command.
- `compact`: whether a write to a PDF drops the earlier metadata updates
  (`yes` unless set); `--compact` and `--no-compact` decide for one command.
- `form`: the form a JSON file or notebook gets its metadata in: `json-ld`
  (the default: a standard other software reads) or `plain` (two simple
  lists for your own scripts). A file that has metadata keeps its form;
  `--json-form` converts it.
- `form` under `[xmp]`: the form a picture, PDF, sound or video file gets
  its metadata in: `plain` (the default: readable lines) or `rdf` (structures
  and links for RDF tools). A file that shows a form keeps it; `--xmp-form`
  converts it.
- `[column fields]`: the fields every column of a table is described by, in
  the window's column views and by short name in `metacrud column`. Each line
  is a short name, then the key it is stored under; the built-in ones are
  `unit`, `kind`, `type` and `desc`. A name with nothing after the `=` takes
  a field away. Added fields are listed before the description. Taking a
  field away removes nothing from a file: a value already stored is still
  shown, and the key can still be typed in full.

Up to three files are read. The user's wins over the project's, the project's
over the system's, and a command-line option over all of them:

| Level | Linux | Windows |
|---|---|---|
| user | `~/.config/metacrud/metacrud.conf` (or under `$XDG_CONFIG_HOME`) | `%APPDATA%\metacrud\metacrud.conf` |
| project | the nearest `metacrud.conf` in the file's folder or a folder above it | the same |
| system | `/etc/metacrud/metacrud.conf` | `%PROGRAMDATA%\metacrud\metacrud.conf` |

The column fields of all three levels are used together; where two files
give the same short name, the user's wins.

Library folders of all three levels are searched, the user's first, so
sharing a set of templates can be as simple as putting a `metacrud.conf`
with `library = templates` and that folder at the top of a shared drive or
repository. A folder named `templates` beside any of the three files is a
library without being listed, and is searched after the listed ones.
`METACRUD_CONFIG` names one file to read in place of the three (only listed
folders are then searched); `METACRUD_TEMPLATES` adds library folders that
are searched first.

`metacrud templates` lists the names that can be used and the folder each comes
from; `metacrud config` shows which files were looked for and the settings in
force. A setting metacrud does not know is an error naming the file. metacrud
only reads these files; it never writes them.

### Vocabularies of your own

A team can keep its own vocabulary in a folder, and metacrud then offers its
keys and values in the window and in Tab completion, notes near misses, and
knows its prefix without a declaration. Nothing is fetched from the internet.

A vocabulary is a folder inside a vocabulary folder, named after its prefix:

```
vocabularies/
    wx/
        weather.ttl
        vocabulary.conf      optional
```

Vocabulary folders are a folder named `vocabularies` beside any
`metacrud.conf`, the folders listed under `[vocabularies] library` (one to a
line, as for templates), and those in `METACRUD_VOCABULARIES`. The folder
holds one vocabulary file:

| File | What it is |
|---|---|
| `.ttl` | Turtle |
| `.jsonld` | JSON-LD whose `@context` is written in the file |
| `.vocabulary` | a hand-written list: `key NAME = description`, `value NAME = description`, `values of KEY = NAME, NAME` |
| `.json` | an index in the form of the bundled ones (`metacrud/vocabularies/`) |

A template says what a file is expected to have; a vocabulary says where a
key comes from and which values it takes. For Turtle and JSON-LD metacrud
works the second out: a property is a key, and the things whose type is a
property's `rdfs:range` are that key's values. A `vocabulary.conf` beside the
file replaces that with exactly what it names:

```
[vocabulary]
prefix = wx

[keys]
terms =
    station
    sensorType

[values of wx:sensorType]
type = wx:SensorType
except = Prototype

[values of dc:subject]
under = wx:Phenomenon
```

`terms` lists names, `type` takes every term of a class, `under` every term
below one in the hierarchy (`skos:broader`, `rdfs:subClassOf`), `except`
takes names away. `metacrud terms wx` shows the keys and the values of each
key that result. A local vocabulary with the prefix of a bundled one is used
in its place.

The Turtle reader handles what vocabularies are normally written in (not
TriG or quoted statements), and a JSON-LD context given as an address is
refused; either is reported with the file's name, and for Turtle the line.

An example of all of it, with every setting explained in comments, ships
with the tool: `metacrud help config` and `metacrud help vocabulary` print the
two settings files, and `metacrud config --example DIR` writes them into a
folder with a small vocabulary and a template. The installers put the set in
`~/.config/metacrud/examples` (Windows: `%APPDATA%\metacrud\examples`), where
it is not in use until copied or pointed at.

## Looking up terms

The terms of Dublin Core and CSV on the Web and the QUDT units and quantity
kinds are bundled, so
they can be looked up without a network connection:

```
metacrud terms              # the vocabularies, with version and license
metacrud terms dc           # the 15 Dublin Core elements and what each means
metacrud terms dcterms      # the wider DCMI Metadata Terms
metacrud terms csvw         # the CSV on the Web properties, used to describe columns
metacrud terms unit         # QUDT units: name, label, symbol, UCUM code, quantity kinds
metacrud terms quantitykind # QUDT quantity kinds
metacrud terms dcmitype     # the DCMI document types, the values of dc:type

metacrud terms unit hPa                        # search: a name, word, symbol or code
metacrud terms unit celsius --kind Temperature # only the units of one quantity kind
```

A search shows the closest match first. `--json` gives the same information
for other programs.

| Prefix | Vocabulary | Version | License | Source |
|---|---|---|---|---|
| `csvw` | CSVW Namespace Vocabulary Terms | 2017-06-06 | W3C Document License (2023) | https://www.w3.org/ns/csvw |
| `dc` | Dublin Core Metadata Element Set, Version 1.1 | 2020-01-20 | CC BY 4.0 | https://www.dublincore.org/specifications/dublin-core/dcmi-terms/ |
| `dcterms` | DCMI Metadata Terms | 2020-01-20 | CC BY 4.0 | https://www.dublincore.org/specifications/dublin-core/dcmi-terms/ |
| `dcmitype` | DCMI Type Vocabulary | 2020-01-20 | CC BY 4.0 | https://www.dublincore.org/specifications/dublin-core/dcmi-terms/ |
| `unit` | QUDT Units of Measure | 3.5.4 | CC BY 4.0; UCUM codes: UCUM License 1.1 | https://qudt.org/3.5.4/vocab/unit |
| `quantitykind` | QUDT Quantity Kinds | 3.5.4 | CC BY 4.0 | https://qudt.org/3.5.4/vocab/quantitykind |

Each is a trimmed index made from the published files, not the full
vocabulary. For Dublin Core it keeps each property's name, label, definition
and the kind of value it expects, and each document type's name, label and
definition. For QUDT it keeps each current unit's or
quantity kind's name, English label and symbol, and the quantity kinds a unit
measures. Each unit also carries its UCUM code, exactly as QUDT gives it. The
UCUM codes are not under QUDT's license but under the UCUM License, Version
1.1; its full text is in `metacrud/vocabularies/UCUM-LICENSE.md` and is printed
by `metacrud terms --ucum-license`. For CSV on the Web it keeps each property's name, label and
definition, with the wording unchanged. Other vocabularies are not bundled;
their keys still work, but `metacrud terms` cannot describe them unless they
are added as local vocabularies (above).

The bundled vocabularies change only with a new release of this tool. Nothing
is downloaded when it runs.

Attribution (`metacrud help licenses` prints the same notices from the
installed tool):

- Dublin Core - Portions of this software may use RDF schemas Copyright © 2011
  DCMI, the Dublin Core™ Metadata Initiative (http://dublincore.org/). These
  are licensed under the Creative Commons 4.0 Attribution license
  (https://creativecommons.org/licenses/by/4.0/).
- QUDT — Quantities, Units, Dimensions and Types, by QUDT.org
  (https://qudt.org), release 3.5.4, licensed under CC BY 4.0
  (https://creativecommons.org/licenses/by/4.0/).
- UCUM - The UCUM code of each unit is given exactly as QUDT gives it. UCUM
  Copyright 1999-2024 Regenstrief Institute, Inc. All rights reserved. Licensed
  under the UCUM License, Version 1.1; you may not use this file except in
  compliance with the License. You may obtain a copy of the License at
  https://unitsofmeasure.org/license. Unless required by applicable law or
  agreed to in writing, software distributed under the License is distributed
  on an “AS IS” BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either
  express or implied. See the License for the specific language governing
  permissions and limitations under the License. (The long form of the UCUM
  License is printed, as stored, by running `metacrud terms --ucum-license`.)
- CSVW - Copyright © 2017 W3C® (MIT, ERCIM, Keio, Beihang). W3C liability,
  trademark and permissive document license rules apply
  (https://www.w3.org/copyright/document-license-2023/). Copyright © 2023 W3C®.
  This software or document includes material copied from or derived from CSVW
  Namespace Vocabulary Terms (https://www.w3.org/ns/csvw). Status of that
  document: This document is merely a W3C-internal document. It has no official
  standing of any kind and does not represent consensus of the W3C Membership.

## Principles and conventions

Four principles decide how metacrud stores things, and explain most of its
choices:

1. **Metadata is both human-readable and machine-readable.**
2. **Never break a standard.** What is written as XMP is valid XMP, what is
   written as RDF is valid RDF, and so on for every standard metacrud names.
3. **Use the format's own convention for recording metadata where there is
   one**, instead of creating our own or holding two forms in parallel.
4. **Let humans be messy.** Let humans define what they like. Encourage
   but don't force metadata standards.

### Where the metadata goes

Following the third principle, each format falls into one of three cases:

1. **Extensible Metadata Platform (XMP).** XMP is a common way for
   unstructured data (images, video and PDFs in particular) to carry
   metadata. If a format can carry an XMP packet, metacrud writes and edits
   that packet.
2. **Format-specific conventions.** Microsoft Office's document properties,
   FLAC's capitalized comment names, an HTML page's `<title>` and `<meta>`
   elements, a Markdown file's front matter, the tags of an MP3. If a
   format has a convention that can be used, in part or in full, it is.
3. **Invented.** Where there is no convention and the file cannot hold an
   XMP packet, metacrud writes a block of its own design. This is the case
   for CSV and plain text above all. The block is metacrud's convention and
   not a standard.

A file never holds the same value twice. A key that the format has a place
for is kept there and nowhere else; the rest goes in the XMP packet or the
block.

### Human-readable and machine-readable

1. Metadata that makes sense to write in a human-readable way is written
   that way. Most metadata is human-readable first.
2. Metadata that should be an RDF-compliant block is written as one. JSON
   files work this way: JSON-LD is written by default.
3. A human-readable form can always be converted to compliant RDF on
   request. Whatever the conversion needs, such as the prefixes and their
   addresses, is stored in the file with it, and `metacrud export` prints
   the RDF from any file.

An example of the two, for the columns of a table described inside a
picture's XMP packet. Human-readable, as plain key-value lines in one text
property (the default, `--xmp-form plain`):

```xml
<metacrud:scoped><rdf:Seq>
  <rdf:li>column[depth].qudt:hasUnit = unit:M</rdf:li>
  <rdf:li>column[depth].qudt:hasQuantityKind = quantitykind:Depth</rdf:li>
  <rdf:li>column[temp].qudt:hasUnit = unit:DEG_C</rdf:li>
  <rdf:li>column[temp].dc:description = Water temperature</rdf:li>
</rdf:Seq></metacrud:scoped>
```

Machine-readable, as fully compliant, vocabulary-linked RDF
(`--xmp-form rdf`):

```xml
<csvw:tableSchema rdf:parseType="Resource">
  <csvw:column><rdf:Seq>
    <rdf:li rdf:parseType="Resource">
      <csvw:name>depth</csvw:name>
      <qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/M"/>
      <qudt:hasQuantityKind rdf:resource="http://qudt.org/vocab/quantitykind/Depth"/>
    </rdf:li>
    <rdf:li rdf:parseType="Resource">
      <csvw:name>temp</csvw:name>
      <qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/DEG_C"/>
      <dc:description>Water temperature</dc:description>
    </rdf:li>
  </rdf:Seq></csvw:column>
</csvw:tableSchema>
```

The second is much harder for a person to read. An RDF parser recognizes
and understands it; a human has trouble with it. Machines and humans do not
think the same way. Or they might, but the intuition and context we carry
in our heads is quick and messy: the brain hides the housekeeping from us,
and we understand things without working through the epistemological
questions unless we want to. Or at least we think we understand what we
see; quick and messy is also imperfect. Machines need it spelled out, and
the example is not even everything: it shows a portion that links to other
things bearing further, more complete semantics. I could not find a single
common format that both humans and machines read well without making
things unacceptably ambiguous for machines, so metacrud has two forms and
converts between them.

"Readability" is a bit of a misnomer here. What is meant more often is
"understandability".

### Allowing humans to be messy

It would be great if we had standards for all types of metadata across all
types of domains, and people would just use those standards. And while we
have standards in many cases, we can't expect all humans to know those
standards or look through all the standards to see how they should perfectly
structure information. There also may be other good reasons why they don't
want to be constrained to a previous standard. That is why we also need to
let people just slam metadata key-value pairs into their data. It's not
great, but if we can just get people storing metadata, I count it as a win.

The software tries to let people be flexible. We let them put key-value
pairs in that can be largely whatever they want. We'd *like* keys-and-values
that correspond to a formal, RDF-compliant vocabulary, but if we can't get
that, just having metadata present is enough.

The one limit is the second principle. Messy is fine until it would break a
standard the file is written in: a value XMP has no way to hold, such as a
date written as `next week`, is refused in a file that keeps XMP unless the
command is given `--force`.

## Former names

metacrud was called imprint, and before that filemeta. Files labeled under
either name still read as they did, and the next write puts them in the
current form: the block marker (`---imprint 1.0---`, `---filemeta 1.0---`),
the namespaces (`urn:imprint:1.0/`, `urn:imprint:local/`,
`urn:filemeta:1.0/`) and the names of the JSON member, the Vorbis comment,
the tar header entry and the XML instruction all become metacrud's. The
samples in `tests/fixtures/` named `renamed_*`, `former_*` and `legacy_*`
were written by those earlier builds and are what the tests read.

Configuration is not carried over: `imprint.conf`, its folders and the
`IMPRINT_*` environment variables are not looked for. Rename them to
`metacrud.conf`, `metacrud` and `METACRUD_*`. The installers remove an
installation made under either former name.

## Reading without the tool

The metadata is plain text inside the file:

```
grep '^# ' data.csv                                   # CSV, TXT, # languages
sed -n '/---metacrud/,/---end---/p' main.c notes.md    # any source or Markdown file
grep -a -A200 '<?xpacket begin' photo.png             # PNG, JPG, PDF
unzip -p report.docx docProps/core.xml docProps/custom.xml
unzip -p report.odt meta.xml
```

## Where things are

| Path | Contents |
|---|---|
| `metacrud/` | Application code ([README](metacrud/README.md)), including the key syntax reference |
| `metacrud/handlers/` | One module per format family ([README](metacrud/handlers/README.md)) |
| `tests/` | Test suite and sample files ([README](tests/README.md)) |
| `integration/` | Right-click installers for Windows and Linux ([README](integration/README.md)) |
| `build.py` | Builds `dist/metacrud.pyz` and the Linux manual pages in `dist/man/` |
| `metacrud/shell/` | The Tab-completion scripts for bash, zsh and PowerShell, as printed by `metacrud completion` |
| `metacrud/help/` | The guide, the worked examples and the starter template, as shown by `metacrud help` |
| `docs/examples/` | The files the worked examples act on, before and after ([README](docs/examples/README.md)) |
| `tools/` | Development scripts: `build_vocabularies.py` regenerates the bundled vocabulary indexes |

## License

Copyright 2026 John A. McCloud.

metacrud is licensed under the Apache License, Version 2.0; the file `LICENSE`
holds its full text, unaltered. It comes with no warranty.

Anyone who passes metacrud on, changed or unchanged, or builds on it, must
keep the copyright notices in the source files and carry the credit in the
file `NOTICE`:

```
This product includes or is based on the metacrud software by John A. McCloud
(https://github.com/mccloudy/metacrud).
```

The license requires that credit to be readable in at least one of these
places:

- a `NOTICE` text file distributed with the work;
- the source or the documentation, if those are provided with the work;
- a display the work generates, such as an "About" box, where such notices
  normally appear.

Both files are also inside `dist/metacrud.pyz`. The bundled vocabularies keep
their own licenses, listed under "Looking up terms" above.

## Tests

```
python -m unittest discover -s tests -v
```
