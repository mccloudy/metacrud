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

The walk-through of the library, with templates, vocabularies, columns,
known keys and values, is [docs/site/library.md](../docs/site/library.md),
and the reference made from the docstrings is the site's `api` page.

Each function and class has a docstring in Google style (`Args:`,
`Returns:`, `Raises:`, `Example:`); `help(metacrud)` lists them by what they
are for. The examples are doctests, and the suite runs them
(`DocstringExampleTests`); `DocstringFormTests` fails when something exported
lacks a docstring, an example, an argument's description or what it returns.
Write a new function's docstring the same way.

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
