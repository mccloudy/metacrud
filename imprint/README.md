# imprint (package)

The application code. Standard library only.

| Module | Purpose |
|---|---|
| `model.py` | The data model: entries, keys, scopes, prefixes, and the `key = value` text form |
| `registry.py` | `Handler` base class, handler registration, format detection, safe atomic writes |
| `xmp.py` | Reads, edits and writes XMP packets (used by the PNG, JPG and PDF handlers) |
| `export.py` | Converts metadata to Turtle and JSON |
| `template.py` | Templates: the fields a file is expected to have, and their suggested values |
| `cli.py` | The `imprint` command |
| `gui.py` | The window's entry point (`imprint gui`) and its editing logic, which needs no Tkinter |
| `gui_window.py` | The window's Tkinter widgets |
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

## Key syntax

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
