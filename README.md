# imprint

Embed key-value metadata inside files so it travels with them. Each format uses
its own standard slot (XMP in images and PDFs, document properties in Office
files, a comment block in text, CSV, source code and Markdown), and one tool
gives the same view of all of them.

Needs Python 3.8 or later (tested on 3.13). No packages to install.

## Run it

```
python dist/imprint.pyz list report.pdf          # single-file build
python -m imprint list report.pdf                # from this folder
```

Install the `imprint` command and the right-click "Show metadata" entry:

```
sh integration/linux/install.sh
powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath
```

## Commands

```
imprint set    FILE KEY=VALUE ...     create or replace
imprint add    FILE KEY=VALUE ...     append another value to a key
imprint list   FILE [--json]          show everything
imprint get    FILE KEY               print one key's values
imprint delete FILE KEY ...           remove keys
imprint clear  FILE                   remove all metadata
imprint prefix FILE [NAME=IRI ...]    list or declare prefixes
imprint copy   SOURCE TARGET          copy metadata between files, any formats
imprint export FILE --format turtle   Turtle, json or lines
imprint formats                       supported formats
imprint gui    [FILE]                 open the window
```

`set`, `add`, `delete`, `clear`, `prefix` and `copy` accept `--backup` to keep
the original as `FILE.bak`.

## Examples

```
imprint set report.docx title="Q3 Sales" author="Jane Doe" owner=Finance project=Apollo
imprint add report.docx keywords=sales keywords=finance
imprint list report.docx

imprint set data.csv title="Station 12 weather observations" \
    "column[air_temp].qudt:hasUnit=unit:DEG_C" \
    "column[pressure].qudt:hasUnit=unit:HectoPA"

imprint set main.py title="Ingest job" owner="Data team" dcterms:license=MIT
imprint set notes.md author="Jane Doe" keywords=design

imprint prefix photo.jpg acme=http://acme.example/ns/
imprint set photo.jpg acme:assetId=A-1042
```

Keys are `prefix:name`. Bare names work too: `title`, `author`, `summary`,
`keywords`, `owner`, `rights` map to Dublin Core and XMP terms, and anything
else goes in the default `imprint:` namespace.

## Reading without the tool

The metadata is plain text inside the file:

```
grep '^# ' data.csv                                   # CSV, TXT, # languages
sed -n '/---imprint/,/---end---/p' main.c notes.md    # any source or Markdown file
grep -a -A200 '<?xpacket begin' photo.png             # PNG, JPG, PDF
unzip -p report.docx docProps/core.xml docProps/custom.xml
```

## Where things are

| Path | Contents |
|---|---|
| `imprint/` | Application code ([README](imprint/README.md)), including the key syntax reference |
| `imprint/handlers/` | One module per format family ([README](imprint/handlers/README.md)) |
| `tests/` | Test suite and sample files ([README](tests/README.md)) |
| `integration/` | Right-click installers for Windows and Linux ([README](integration/README.md)) |
| `build.py` | Builds `dist/imprint.pyz` |

## Tests

```
python -m unittest discover -s tests -v
```
