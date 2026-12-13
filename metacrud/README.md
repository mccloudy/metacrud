# metacrud (package)

The application code. Standard library only.

| Module | Purpose |
|---|---|
| `model.py` | The data model: entries, keys, scopes, prefixes, and the `key = value` text form |
| `registry.py` | `Handler` base class, handler registration, format detection, safe atomic writes |
| `xmp.py` | Reads, edits and writes XMP packets (used by the PNG, JPG and PDF handlers) |
| `nested.py` | Scoped keys as descriptions of the parts of a file (`csvw:tableSchema` for columns, `metacrud:part` for the rest), and which values are links: shared by the Turtle export, the XMP packets and the JSON-LD form of JSON files |
| `export.py` | Converts metadata to Turtle and JSON |
| `template.py` | Templates: the fields a file is expected to have, and their suggested values |
| `config.py` | Configuration: the `metacrud.conf` files (user, project, system), the template library folders and the behavior settings they hold |
| `vocabulary.py` | The vocabularies, bundled and local: what their terms are, which are keys, and which key takes which as values |
| `localvocab.py` | Local vocabularies: a folder per vocabulary holding a Turtle, JSON-LD, JSON index or hand-written file, and the optional `vocabulary.conf` that says which terms are offered |
| `turtle.py`, `jsonld.py` | Readers for the two RDF formats a local vocabulary can be in |
| `rdfterms.py` | What an RDF file says about its terms: properties, labels, definitions, classes and hierarchy |
| `guide.py` | The built-in help: reads the guide, the worked examples, the starter template and the example set, and turns Markdown into plain text for the terminal |
| `help/` | Those texts: `guide.md`, `examples.md`, `starter.template` |
| `example/` | The example set: a commented `metacrud.conf`, a template, and a vocabulary with its `vocabulary.conf` |
| `columns.py` | Columns of a CSV or TSV table: reading the header row, and describing a column by short field names (four built in; the configuration can add and remove them) or any full key |
| `checks.py` | Checking a file for likely slips (`metacrud check` and the marks in the window): unknown keys, values on no list, units that do not fit their quantity kind, columns not in the header, template fields not set |
| `values.py` | Known values: the units, quantity kinds, data types and document types a key takes, and searching them |
| `keys.py` | Known keys: the ones to offer, what each means, completing a half-typed key, and the likely intended key for a near miss |
| `manpage.py` | The Linux manual pages `metacrud(1)`, `metacrud-guide(7)` and `metacrud-examples(7)`, generated from the command-line parser and the help documents |
| `completion.py` | Shell completion: what Tab offers for a half-typed command (`metacrud complete`), and the scripts for bash, zsh and PowerShell |
| `shell/` | Those scripts: `metacrud.bash`, `_metacrud`, `metacrud.ps1` |
| `vocabularies/` | The bundled indexes, one JSON file per prefix; generated, not edited by hand. Also `UCUM-LICENSE.md`, the license of the units' UCUM codes |
| `cli.py` | The `metacrud` command |
| `gui.py` | The window's entry point (`metacrud gui`) and its editing logic, which needs no Tkinter |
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
import metacrud

md = metacrud.read("report.pdf")
md.set("dc:title", ["Q3 Sales"])
md.add("dc:creator", "Jane Doe")
md.set("qudt:hasUnit", ["unit:DEG_C"], scope=("column", "air_temp"))
metacrud.write("report.pdf", md)

for entry in metacrud.read("report.pdf").entries:
    print(entry.scope, entry.key, entry.value)

metacrud.write("report.pdf", md, compact=False)     # keep the PDF's earlier metadata updates
notes = metacrud.write("old.gif", md)               # what the user should be told, usually []
metacrud.write("data.json", md, json_form="plain")  # the form a JSON file with no metadata gets
metacrud.write("data.json", md, json_form="json-ld", keep_form=False)   # convert what is there
metacrud.compact("report.pdf")                      # drop them; True if the file changed
```

Each function and class has a docstring in Google style (`Args:`,
`Returns:`, `Raises:`, `Example:`); `help(metacrud)` lists them by what they
are for. The examples are doctests, and the suite runs them
(`DocstringExampleTests`); `DocstringFormTests` fails when something exported
lacks a docstring, an example, an argument's description or what it returns.
Write a new function's docstring the same way.

Looking for slips, and writing the metadata as RDF:

```python
for finding in metacrud.check("weather.csv"):       # Finding: severity, scope, key, message
    print(finding.line("weather.csv"))
problems = metacrud.find_problems(md, template, header)   # the same for metadata in hand

turtle = metacrud.to_turtle(md)                     # RDF in Turtle
rdfxml = metacrud.to_rdfxml(md)                     # the same statements as RDF/XML
listing = metacrud.to_json(md)                      # the plain listing of `list --json`
```

`metacrud.parse_key("title")` turns what a user types into `(scope, key)`,
resolving aliases and bare names. `metacrud.split_values("dc:subject",
"sales, finance", ",")` gives `["sales", "finance"]`, as `--split ,` does on
the command line; a key that holds one value is returned whole.

The columns of a CSV or TSV table can be described by short field names
(`unit`, `kind`, `type`, `desc`; the table is `metacrud.COLUMN_FIELDS`) or by
any full key (`"dcterms:source"`):

```python
header = metacrud.column_names("weather.csv")       # the headings of the header row
md = metacrud.read("weather.csv")
notes = metacrud.set_column_fields(md, "air_temp", {"unit": "DEG_C", "type": "decimal"},
                                  header)
metacrud.write("weather.csv", md)
for note in notes:                                 # an unknown unit or column: stored, and
    print(note)                                    # reported here, never in the file

for column in metacrud.describe_columns(md, header):
    print(column.name, column.in_header, column.text("unit"), column.other_keys)
    for prop in column.properties():               # every key: the four fields, then the rest
        print(prop.key, prop.values, prop.text(short=True))
```

The configuration can add to those fields and take some away
(`[column fields]` in `metacrud.conf`). `metacrud.column_fields(config)` gives
the fields in force, which the functions above take as `usual`:

```python
usual = metacrud.column_fields(metacrud.load_config("weather.csv"))
metacrud.set_column_fields(md, "air_temp", {"source": "Station log"}, header, usual)
columns = metacrud.describe_columns(md, header, usual)
```

`Metadata.by_scope()` gives the entries grouped by the part of the file they
describe, and `metacrud.format_scope(("column", "air_temp"))` writes a part as
it appears in a key.

Templates say which fields a file should have:

```python
template = metacrud.load_template()                 # the 15 Dublin Core elements
template = metacrud.load_template("team.template")  # or a template file
template = metacrud.load_template("team")           # or one in a configured library

config = metacrud.load_config("report.pdf")         # the metacrud.conf files that apply to a file
config.libraries, config.default_templates         # also vocabulary_folders, short_names, split,
                                                   # compact, json_form, column_fields, files
metacrud.available_templates(config)                # each name and the folder it comes from
template = metacrud.load_template(None, config)     # the configured default templates

both = metacrud.load_templates(["ttrpg", "astronomy"], config)   # the default, then these two
only = metacrud.load_templates(["ttrpg"], config, include_default=False)
both = metacrud.combine_templates([template, only]) # or combine templates already loaded
for title, fields in both.sections():              # each template's heading and own fields
    print(title, [field.label() for field in fields])

md = metacrud.read("report.pdf")
for field in template.missing(md):                 # fields with no value in the file
    print(field.label(), field.suggestion)

template.fill(md, template.fields[0], "Q3 Sales")  # set one field
template.apply_suggestions(md)                     # set every suggested value md lacks
metacrud.write("report.pdf", md)
```

The vocabularies say what a term means:

```python
term = metacrud.find_term("dc:title")               # None if no vocabulary has the term
print(term.label, term.definition, term.value)     # value: "text", "date", "resource" or ""

unit = metacrud.find_term("unit:DEG_C")
print(unit.label, unit.symbol, unit.quantity_kinds)

for prefix in metacrud.vocabulary_names():          # csvw, dc, dcmitype, dcterms, quantitykind, unit
    vocabulary = metacrud.load_vocabulary(prefix)
    print(vocabulary.title, vocabulary.version, vocabulary.license, len(vocabulary.terms))

config = metacrud.load_config("weather.csv")        # local vocabularies come from its folders
for source in metacrud.local_vocabularies(config):  # prefix, folder, hidden_by
    vocabulary = metacrud.load_vocabulary(source.prefix, config)
    print(vocabulary.path, [term.key() for term in vocabulary.keys()])
    for key in vocabulary.value_keys():            # the keys that take its terms as values
        print(key, [term.key() for term in vocabulary.values_of(key)])
```

`find_term`, `load_vocabulary`, `vocabulary_names`, `known_keys`,
`describe_key`, `suggest_key` and `value_choices` take the configuration as
`config`; without it they read the one of the current folder.

The example configuration, template and vocabulary:

```python
for name, text in metacrud.example_files():         # "metacrud.conf", "templates/weather.template", ...
    print(name, len(text))
metacrud.write_examples("examples")                 # never replaces a file
```

The built-in help is available as text:

```python
for topic, description in metacrud.help_topics():   # syntax, examples, template, config, vocabulary
    print(topic, description)
guide = metacrud.help_text("syntax")                # the guide, as plain text
source = metacrud.help_text("syntax", markdown=True)  # the Markdown it is written in
```

Known keys can be listed, described, completed and suggested, as the window
and shell completion do:

```python
choices = metacrud.known_keys()                        # KeyChoice: key, label, definition, group, single
metacrud.describe_key("author").description()          # "Creator  Short for dc:creator.  An entity ..."
metacrud.complete_key("dc:cre", choices).text          # "dc:creator"
metacrud.suggest_key("dc:creater")                     # "dc:creator"; None when nothing is close
script = metacrud.completion_script("bash")            # also "zsh", "powershell"
```

Some keys take their value from a list, which can be asked for and searched:

```python
units = metacrud.value_choices("qudt:hasUnit")         # ValueChoice: value, label, symbol, ...
metacrud.matching_values("hPa", units)[0].value        # "unit:HectoPA"; the closest first
metacrud.value_choices("dc:type")                      # dcmitype:Dataset, dcmitype:Image, ...
metacrud.value_choices("csvw:datatype")                # string, integer, decimal, ...
metacrud.value_choices("dc:title")                     # []: any text

md = metacrud.read("weather.csv")                      # a column that has a quantity kind
metacrud.value_choices("qudt:hasUnit", ("column", "air_temp"), md)   # gets its units first
```

A value that is on no list is still accepted. `values.py` is the only place
that says which key takes which values; shell completion, `metacrud terms` and
the window's value lists ask there.

`known_keys` also takes a template and a file's metadata, whose keys are then
offered too. None of this restricts what can be stored: a key that is not
known is still accepted. The completion scripts hold no knowledge of their
own; each passes the words typed so far to `metacrud complete`, which answers
from `completion.py`, so the three shells always offer the same things.

The manual pages are generated too: `metacrud.manpage.manual_pages(parser)`
gives each page's roff text by file name, from the command line's parser
(`metacrud.cli.build_parser()`) and the same Markdown. `python build.py` writes
them to `dist/man/`. A new command or option reaches `metacrud(1)` by itself;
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
(`metacrud.find_term("unit:DEG_C").ucum_codes` is `("Cel",)`). They are under
the UCUM License, not QUDT's: the notices are in the unit index's attribution,
`load_vocabulary("unit").other_licenses` names the license and its address,
and the full license is `vocabularies/UCUM-LICENSE.md`, returned by
`metacrud.ucum_license_text()`. Never edit a code or that file.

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
| `project` | Any other bare name goes in the namespace for your own words: `local:project` (`urn:metacrud:local/`) |
| `column[air_temp].qudt:hasUnit` | A key about one named part of the file (here, a CSV column) |
| the same key several times | Several values (`dc:creator`, `dc:subject`) |
| `--split ,` with `keywords=sales,finance` | Several values typed as one (`set` and `add`); nothing is split without the option |
| `@prefix qudt = http://qudt.org/schema/qudt/` | A prefix declaration |

In stored text, a newline in a value is written `\n`, a carriage return `\r`
and a backslash `\\`. In a scope name, `]` is written `\]`.

Well-known prefixes are declared automatically. Others must be declared first
with `metacrud prefix FILE name=IRI`.
