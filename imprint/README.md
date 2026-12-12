# imprint (package)

The application code. Standard library only.

| Module | Purpose |
|---|---|
| `model.py` | The data model: entries, keys, scopes, prefixes, and the `key = value` text form |
| `registry.py` | `Handler` base class, handler registration, format detection, safe atomic writes |
| `xmp.py` | Reads, edits and writes XMP packets (used by the PNG, JPG and PDF handlers) |
| `nested.py` | Scoped keys as descriptions of the parts of a file (`csvw:tableSchema` for columns, `imprint:part` for the rest), and which values are links: shared by the Turtle export, the XMP packets and the JSON-LD form of JSON files |
| `export.py` | Converts metadata to Turtle and JSON |
| `template.py` | Templates: the fields a file is expected to have, and their suggested values |
| `config.py` | Configuration: the `imprint.conf` files (user, project, system), the template library folders and the behavior settings they hold |
| `vocabulary.py` | The vocabularies, bundled and local: what their terms are, which are keys, and which key takes which as values |
| `localvocab.py` | Local vocabularies: a folder per vocabulary holding a Turtle, JSON-LD, JSON index or hand-written file, and the optional `vocabulary.conf` that says which terms are offered |
| `turtle.py`, `jsonld.py` | Readers for the two RDF formats a local vocabulary can be in |
| `rdfterms.py` | What an RDF file says about its terms: properties, labels, definitions, classes and hierarchy |
| `guide.py` | The built-in help: reads the guide, the worked examples, the starter template and the example set, and turns Markdown into plain text for the terminal |
| `help/` | Those texts: `guide.md`, `examples.md`, `starter.template` |
| `example/` | The example set: a commented `imprint.conf`, a template, and a vocabulary with its `vocabulary.conf` |
| `columns.py` | Columns of a CSV or TSV table: reading the header row, and describing a column by short field names (four built in; the configuration can add and remove them) or any full key |
| `checks.py` | Checking a file for likely slips (`imprint check` and the marks in the window): unknown keys, values on no list, units that do not fit their quantity kind, columns not in the header, template fields not set |
| `values.py` | Known values: the units, quantity kinds, data types and document types a key takes, and searching them |
| `keys.py` | Known keys: the ones to offer, what each means, completing a half-typed key, and the likely intended key for a near miss |
| `manpage.py` | The Linux manual pages `imprint(1)`, `imprint-guide(7)` and `imprint-examples(7)`, generated from the command-line parser and the help documents |
| `completion.py` | Shell completion: what Tab offers for a half-typed command (`imprint complete`), and the scripts for bash, zsh and PowerShell |
| `shell/` | Those scripts: `imprint.bash`, `_imprint`, `imprint.ps1` |
| `vocabularies/` | The bundled indexes, one JSON file per prefix; generated, not edited by hand. Also `UCUM-LICENSE.md`, the license of the units' UCUM codes |
| `cli.py` | The `imprint` command |
| `gui.py` | The window's entry point (`imprint gui`) and its editing logic, which needs no Tkinter |
| `gui_columns.py` | The window's two views of a table's columns: the outline and the form, whose unit, kind and type boxes are drop-down lists |
| `gui_window.py` | The window's Tkinter widgets, including the help window and the tooltip that describes a row |
| `handlers/` | One module per format family; see its README |

## How a write happens

1. `registry.handler_for` picks a handler from the file's signature, then its
   extension or name.
2. The handler's `read` returns a `Metadata` object.
3. The caller changes it (`set`, `add`, `delete`, `clear`).
4. `registry.write` asks the handler for the new file content, reads that
   content back to confirm it holds exactly the requested metadata, writes a
   temporary file beside the original and renames it into place.

If any step fails, the original file is untouched.

## Using it from Python

```python
import imprint

md = imprint.read("report.pdf")
md.set("dc:title", ["Q3 Sales"])
md.add("dc:creator", "Jane Doe")
md.set("qudt:hasUnit", ["unit:DEG_C"], scope=("column", "air_temp"))
imprint.write("report.pdf", md)

for entry in imprint.read("report.pdf").entries:
    print(entry.scope, entry.key, entry.value)

imprint.write("report.pdf", md, compact=False)     # keep the PDF's earlier metadata updates
notes = imprint.write("old.gif", md)               # what the user should be told, usually []
imprint.write("data.json", md, json_form="plain")  # the form a JSON file with no metadata gets
imprint.write("data.json", md, json_form="json-ld", keep_form=False)   # convert what is there
imprint.compact("report.pdf")                      # drop them; True if the file changed
```

`imprint.parse_key("title")` turns what a user types into `(scope, key)`,
resolving aliases and bare names. `imprint.split_values("dc:subject",
"sales, finance", ",")` gives `["sales", "finance"]`, as `--split ,` does on
the command line; a key that holds one value is returned whole.

The columns of a CSV or TSV table can be described by short field names
(`unit`, `kind`, `type`, `desc`; the table is `imprint.COLUMN_FIELDS`) or by
any full key (`"dcterms:source"`):

```python
header = imprint.column_names("weather.csv")       # the headings of the header row
md = imprint.read("weather.csv")
notes = imprint.set_column_fields(md, "air_temp", {"unit": "DEG_C", "type": "decimal"},
                                  header)
imprint.write("weather.csv", md)
for note in notes:                                 # an unknown unit or column: stored, and
    print(note)                                    # reported here, never in the file

for column in imprint.describe_columns(md, header):
    print(column.name, column.in_header, column.text("unit"), column.other_keys)
    for prop in column.properties():               # every key: the four fields, then the rest
        print(prop.key, prop.values, prop.text(short=True))
```

The configuration can add to those fields and take some away
(`[column fields]` in `imprint.conf`). `imprint.column_fields(config)` gives
the fields in force, which the functions above take as `usual`:

```python
usual = imprint.column_fields(imprint.load_config("weather.csv"))
imprint.set_column_fields(md, "air_temp", {"source": "Station log"}, header, usual)
columns = imprint.describe_columns(md, header, usual)
```

`Metadata.by_scope()` gives the entries grouped by the part of the file they
describe, and `imprint.format_scope(("column", "air_temp"))` writes a part as
it appears in a key.

Templates say which fields a file should have:

```python
template = imprint.load_template()                 # the 15 Dublin Core elements
template = imprint.load_template("team.template")  # or a template file
template = imprint.load_template("team")           # or one in a configured library

config = imprint.load_config("report.pdf")         # the imprint.conf files that apply to a file
config.libraries, config.default_templates         # also vocabulary_folders, short_names, split,
                                                   # compact, json_form, column_fields, files
imprint.available_templates(config)                # each name and the folder it comes from
template = imprint.load_template(None, config)     # the configured default templates

both = imprint.load_templates(["ttrpg", "astronomy"], config)   # the default, then these two
only = imprint.load_templates(["ttrpg"], config, include_default=False)
both = imprint.combine_templates([template, only]) # or combine templates already loaded
for title, fields in both.sections():              # each template's heading and own fields
    print(title, [field.label() for field in fields])

md = imprint.read("report.pdf")
for field in template.missing(md):                 # fields with no value in the file
    print(field.label(), field.suggestion)

template.fill(md, template.fields[0], "Q3 Sales")  # set one field
template.apply_suggestions(md)                     # set every suggested value md lacks
imprint.write("report.pdf", md)
```

The vocabularies say what a term means:

```python
term = imprint.find_term("dc:title")               # None if no vocabulary has the term
print(term.label, term.definition, term.value)     # value: "text", "date", "resource" or ""

unit = imprint.find_term("unit:DEG_C")
print(unit.label, unit.symbol, unit.quantity_kinds)

for prefix in imprint.vocabulary_names():          # csvw, dc, dcmitype, dcterms, quantitykind, unit
    vocabulary = imprint.load_vocabulary(prefix)
    print(vocabulary.title, vocabulary.version, vocabulary.license, len(vocabulary.terms))

config = imprint.load_config("weather.csv")        # local vocabularies come from its folders
for source in imprint.local_vocabularies(config):  # prefix, folder, hidden_by
    vocabulary = imprint.load_vocabulary(source.prefix, config)
    print(vocabulary.path, [term.key() for term in vocabulary.keys()])
    for key in vocabulary.value_keys():            # the keys that take its terms as values
        print(key, [term.key() for term in vocabulary.values_of(key)])
```

`find_term`, `load_vocabulary`, `vocabulary_names`, `known_keys`,
`describe_key`, `suggest_key` and `value_choices` take the configuration as
`config`; without it they read the one of the current folder.

The example configuration, template and vocabulary:

```python
for name, text in imprint.example_files():         # "imprint.conf", "templates/weather.template", ...
    print(name, len(text))
imprint.write_examples("examples")                 # never replaces a file
```

The built-in help is available as text:

```python
for topic, description in imprint.help_topics():   # syntax, examples, template, config, vocabulary
    print(topic, description)
guide = imprint.help_text("syntax")                # the guide, as plain text
source = imprint.help_text("syntax", markdown=True)  # the Markdown it is written in
```

Known keys can be listed, described, completed and suggested, as the window
and shell completion do:

```python
choices = imprint.known_keys()                        # KeyChoice: key, label, definition, group, single
imprint.describe_key("author").description()          # "Creator  Short for dc:creator.  An entity ..."
imprint.complete_key("dc:cre", choices).text          # "dc:creator"
imprint.suggest_key("dc:creater")                     # "dc:creator"; None when nothing is close
script = imprint.completion_script("bash")            # also "zsh", "powershell"
```

Some keys take their value from a list, which can be asked for and searched:

```python
units = imprint.value_choices("qudt:hasUnit")         # ValueChoice: value, label, symbol, ...
imprint.matching_values("hPa", units)[0].value        # "unit:HectoPA"; the closest first
imprint.value_choices("dc:type")                      # dcmitype:Dataset, dcmitype:Image, ...
imprint.value_choices("csvw:datatype")                # string, integer, decimal, ...
imprint.value_choices("dc:title")                     # []: any text

md = imprint.read("weather.csv")                      # a column that has a quantity kind
imprint.value_choices("qudt:hasUnit", ("column", "air_temp"), md)   # gets its units first
```

A value that is on no list is still accepted. `values.py` is the only place
that says which key takes which values; shell completion, `imprint terms` and
the window's value lists ask there.

`known_keys` also takes a template and a file's metadata, whose keys are then
offered too. None of this restricts what can be stored: a key that is not
known is still accepted. The completion scripts hold no knowledge of their
own; each passes the words typed so far to `imprint complete`, which answers
from `completion.py`, so the three shells always offer the same things.

The manual pages are generated too: `imprint.manpage.manual_pages(parser)`
gives each page's roff text by file name, from the command line's parser
(`imprint.cli.build_parser()`) and the same Markdown. `python build.py` writes
them to `dist/man/`. A new command or option reaches `imprint(1)` by itself;
give every option a `help` text, since that is what the page says about it.

There is one copy of each help text, in `help/`, written in Markdown. The
plain text for the terminal is made from it by `plain_text` in `guide.py`, so
the two versions always have the same sections and wording. To change the
help, edit the Markdown; never keep a separate terminal version.

`value` is what the vocabulary says a property expects: `text`, a `date`, a
`resource` (something described in its own right, such as a person or a
license, given by name or IRI), or empty where the vocabulary does not say.
Whether a key holds one value or several is decided by the file format, not by
this index.

A unit also has `ucum_codes`, its UCUM codes exactly as QUDT gives them
(`imprint.find_term("unit:DEG_C").ucum_codes` is `("Cel",)`). They are under
the UCUM License, not QUDT's: the notices are in the unit index's attribution,
`load_vocabulary("unit").other_licenses` names the license and its address,
and the full license is `vocabularies/UCUM-LICENSE.md`, returned by
`imprint.ucum_license_text()`. Never edit a code or that file.

### Updating a bundled vocabulary

The indexes in `vocabularies/` are written by `tools/build_vocabularies.py`,
which reads the published Turtle files. It is a development tool and needs
`rdflib`; the application does not.

```
pip install rdflib
python tools/build_vocabularies.py
```

To move to a newer release, change the version and address in the script's
`SOURCES` table, run it, check the license terms are unchanged, update the
table in the top-level README, and commit the JSON files.

## Key syntax

A short reference. [The guide](help/guide.md) explains the same things step by
step, with examples.

| Form | Meaning |
|---|---|
| `dc:title` | A key: prefix, colon, name |
| `title`, `author`, `summary`, `keywords`, `owner`, `rights` | Aliases for common Dublin Core and XMP keys |
| `project` | Any other bare name goes in the namespace for your own words: `local:project` (`urn:imprint:local/`) |
| `column[air_temp].qudt:hasUnit` | A key about one named part of the file (here, a CSV column) |
| the same key several times | Several values (`dc:creator`, `dc:subject`) |
| `--split ,` with `keywords=sales,finance` | Several values typed as one (`set` and `add`); nothing is split without the option |
| `@prefix qudt = http://qudt.org/schema/qudt/` | A prefix declaration |

In stored text, a newline in a value is written `\n`, a carriage return `\r`
and a backslash `\\`. In a scope name, `]` is written `\]`.

Well-known prefixes are declared automatically. Others must be declared first
with `imprint prefix FILE name=IRI`.
