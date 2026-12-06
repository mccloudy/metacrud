# imprint (package)

The application code. Standard library only.

| Module | Purpose |
|---|---|
| `model.py` | The data model: entries, keys, scopes, prefixes, and the `key = value` text form |
| `registry.py` | `Handler` base class, handler registration, format detection, safe atomic writes |
| `xmp.py` | Reads, edits and writes XMP packets (used by the PNG, JPG and PDF handlers) |
| `export.py` | Converts metadata to Turtle and JSON |
| `template.py` | Templates: the fields a file is expected to have, and their suggested values |
| `vocabulary.py` | The bundled vocabularies: what the terms of Dublin Core, CSV on the Web and QUDT are |
| `guide.py` | The built-in help: reads the guide, the worked examples and the starter template, and turns their Markdown into plain text for the terminal |
| `help/` | Those texts: `guide.md`, `examples.md`, `starter.template` |
| `vocabularies/` | The bundled indexes, one JSON file per prefix; generated, not edited by hand |
| `cli.py` | The `imprint` command |
| `gui.py` | The window's entry point (`imprint gui`) and its editing logic, which needs no Tkinter |
| `gui_window.py` | The window's Tkinter widgets, including the help window |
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
```

`imprint.parse_key("title")` turns what a user types into `(scope, key)`,
resolving aliases and bare names.

Templates say which fields a file should have:

```python
template = imprint.load_template()                 # the 15 Dublin Core elements
template = imprint.load_template("team.template")  # or a template file

md = imprint.read("report.pdf")
for field in template.missing(md):                 # fields with no value in the file
    print(field.label(), field.suggestion)

template.fill(md, template.fields[0], "Q3 Sales")  # set one field
template.apply_suggestions(md)                     # set every suggested value md lacks
imprint.write("report.pdf", md)
```

The bundled vocabularies say what a term means:

```python
term = imprint.find_term("dc:title")               # None if the term is not bundled
print(term.label, term.definition, term.value)     # value: "text", "date", "resource" or ""

unit = imprint.find_term("unit:DEG_C")
print(unit.label, unit.symbol, unit.quantity_kinds)

for prefix in imprint.vocabulary_names():          # csvw, dc, dcterms, quantitykind, unit
    vocabulary = imprint.load_vocabulary(prefix)
    print(vocabulary.title, vocabulary.version, vocabulary.licence, len(vocabulary.terms))
```

The built-in help is available as text:

```python
for topic, description in imprint.help_topics():   # syntax, examples, template
    print(topic, description)
guide = imprint.help_text("syntax")                # the guide, as plain text
source = imprint.help_text("syntax", markdown=True)  # the Markdown it is written in
```

There is one copy of each help text, in `help/`, written in Markdown. The
plain text for the terminal is made from it by `plain_text` in `guide.py`, so
the two versions always have the same sections and wording. To change the
help, edit the Markdown; never keep a separate terminal version.

`value` is what the vocabulary says a property expects: `text`, a `date`, a
`resource` (something described in its own right, such as a person or a
licence, given by name or IRI), or empty where the vocabulary does not say.
Whether a key holds one value or several is decided by the file format, not by
this index.

### Updating a bundled vocabulary

The indexes in `vocabularies/` are written by `tools/build_vocabularies.py`,
which reads the published Turtle files. It is a development tool and needs
`rdflib`; the application does not.

```
pip install rdflib
python tools/build_vocabularies.py
```

To move to a newer release, change the version and address in the script's
`SOURCES` table, run it, check the licence terms are unchanged, update the
table in the top-level README, and commit the JSON files.

## Key syntax

A short reference. [The guide](help/guide.md) explains the same things step by
step, with examples.

| Form | Meaning |
|---|---|
| `dc:title` | A key: prefix, colon, name |
| `title`, `author`, `summary`, `keywords`, `owner`, `rights` | Aliases for common Dublin Core and XMP keys |
| `project` | Any other bare name goes in the default namespace: `imprint:project` |
| `column[air_temp].qudt:hasUnit` | A key about one named part of the file (here, a CSV column) |
| the same key several times | Several values (`dc:creator`, `dc:subject`) |
| `@prefix qudt = http://qudt.org/schema/qudt/` | A prefix declaration |

In stored text, a newline in a value is written `\n`, a carriage return `\r`
and a backslash `\\`. In a scope name, `]` is written `\]`.

Well-known prefixes are declared automatically. Others must be declared first
with `imprint prefix FILE name=IRI`.
