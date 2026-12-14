# metacrud

Embed metadata inside files that survives transfer. Each format uses its
own standard slot (XMP in images and PDFs, document properties in Office
files, the title and `meta` elements of a web page, a comment block in text,
CSV and source code), and one tool gives the same view of all of them: on
the command line (`metacrud`, or `mcrud` for short), in a window, and from
Python. The reasons behind these choices are under
[Principles and conventions](#principles-and-conventions).

```
$ metacrud set report.pdf title="Q3 sales report" author="Jane Doe"
$ metacrud list report.pdf
dc:title    Q3 sales report
dc:creator  Jane Doe
```

## Install

metacrud needs Python 3.8 or later and no packages. The one exception: HDF5
and NetCDF-4 files are handled through h5py (`pip install h5py`), and are
refused with a sentence saying so where it is missing.

**With pip:** `pip install metacrud` gives the `metacrud` and `mcrud`
commands and the library, and `pip install "metacrud[hdf5]"` brings h5py
with it. The versions so far are pre-releases. From a copy of this
repository, `pip install .` does the same.

**Run it without installing.** The whole tool is one file:

```
python dist/metacrud.pyz list report.pdf          # single-file build
python -m metacrud list report.pdf                # from this folder
```

**Install the commands and the right-click entry**, for the current user
only: `metacrud`, its short name `mcrud`, a "Show metadata" entry in the file
manager, Tab completion, and on Linux the manual pages.

```
sh integration/linux/install.sh
powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath
```

[integration/README.md](https://github.com/mccloudy/metacrud/blob/main/integration/README.md) says where everything is put,
how to load Tab completion on Windows, and how to uninstall.

## Use it

### On the command line

```
metacrud set report.docx title="Q3 Sales" author="Jane Doe" project=Apollo
metacrud add report.docx keywords=sales keywords=finance
metacrud list report.docx                    # everything the file holds
metacrud get report.docx title               # one key
metacrud delete report.docx project          # remove a key
metacrud clear report.docx                   # remove all of it

metacrud column data.csv air_temp unit=DEG_C kind=Temperature desc="Air temperature at 2 m"
metacrud columns data.csv                    # the columns and what is said of each
metacrud check data.csv                      # what may be a slip
metacrud export data.csv --format turtle     # the same metadata as RDF
metacrud terms unit celsius                  # look up a unit
```

A key is a name from a shared vocabulary, `prefix:name`: `dc:title`,
`dcterms:license`, `qudt:hasUnit`. Short names stand for the common ones
(`title`, `author`, `keywords`), and a name with no prefix is your own
(`project` is stored as `local:project`). A key can be about one part of a
file: `column[air_temp].qudt:hasUnit`. Any key and any value may be stored.

`metacrud --help` lists every command, `metacrud COMMAND --help` its options,
and `metacrud help` the built-in guide.

### In the window

`metacrud gui FILE`, or right-click a file and choose "Show metadata". The
window lists the entries under their templates and vocabularies, offers the
known keys and values as you type, marks what `metacrud check` would report,
and has views for the columns of a table. Help is under F1. It needs
Tkinter, which most Python installations have.

### From Python

Everything the command does can be done from Python with `import metacrud`.
Nothing else needs installing.

```python
import metacrud

md = metacrud.read("weather.csv")                  # the file's metadata
md.set("dc:title", ["Station 12 weather observations"])
md.add("dc:subject", "weather")
metacrud.set_column_fields(md, "air_temp", {"unit": "DEG_C", "desc": "Air temperature"})
metacrud.write("weather.csv", md)                  # only the metadata in the file changes

for entry in md.entries:                           # each key and its value
    print(entry.key, "=", entry.value)

# An entry about one part of the file, such as a column, keeps that part in
# entry.scope. format_key writes the key with it: column[air_temp].qudt:hasUnit
for entry in md.entries:
    print(metacrud.format_key(entry.scope, entry.key), "=", entry.value)

# Things that look like mistakes: a unit that doesn't fit its quantity kind,
# a misspelled key, a template field left empty. Nothing is refused.
for finding in metacrud.check("weather.csv"):
    print(finding.severity, finding.subject(), finding.message)

print(metacrud.to_turtle(md))                      # the same metadata as RDF
```

Every function and class has a docstring with its arguments, what it
returns, the errors it raises and an example that the tests run:
`help(metacrud)` lists them by what they are for, and `help(metacrud.write)`
shows one. Every error metacrud reports is a `metacrud.MetacrudError`.
[docs/site/library.md](https://mccloudy.github.io/metacrud/library.html) walks through templates,
vocabularies, columns, known keys and values, and the site's reference page
is made from the docstrings.

## Documentation

| Where | What |
|---|---|
| `metacrud help syntax` | The guide, from a first labeled file to a data table with units and a template for a team ([as Markdown](https://github.com/mccloudy/metacrud/blob/main/metacrud/help/guide.md)) |
| `metacrud help examples` | Worked examples, as commands with their output ([as Markdown](https://github.com/mccloudy/metacrud/blob/main/metacrud/help/examples.md)) |
| `metacrud help template`, `config`, `vocabulary`, `licenses` | A starter template, a commented `metacrud.conf`, a commented vocabulary, and the notices of the bundled vocabularies |
| `man metacrud`, `man metacrud-guide`, `man metacrud-examples` | The same on Linux, once installed |
| The window's Help button (F1) | The same text |
| [docs/site/](https://mccloudy.github.io/metacrud/) | The documentation site, as Markdown pages: [installing](https://mccloudy.github.io/metacrud/install.html), [commands](https://mccloudy.github.io/metacrud/commands.html), [the window](https://mccloudy.github.io/metacrud/window.html), [templates](https://mccloudy.github.io/metacrud/templates.html), [configuration](https://mccloudy.github.io/metacrud/configuration.html), [vocabularies of your own](https://mccloudy.github.io/metacrud/vocabularies.html), [looking up terms](https://mccloudy.github.io/metacrud/terms.html), [supported formats](https://mccloudy.github.io/metacrud/formats.html), [using metacrud from Python](https://mccloudy.github.io/metacrud/library.html) and the library reference |

To read the site in a browser, with the library reference made from the
docstrings:

```
pip install -r docs/site/requirements.txt
python tools/build_docs.py                        # writes docs/site/_build/html/index.html
```

[CHANGELOG.md](https://github.com/mccloudy/metacrud/blob/main/CHANGELOG.md) says what changed from one version to the next.

`metacrud formats` lists the supported formats and where each keeps its
metadata: pictures (PNG, JPEG, GIF, WebP, TIFF, SVG, HEIC, AVIF), PDF, sound
and video (WAV, MP3, FLAC, Ogg, MP4, QuickTime, AVI), Office and
OpenDocument files, EPUB, CSV and TSV, JSON and Jupyter notebooks, XML and
web pages, Markdown and other text formats, source code in most languages,
ZIP and tar archives, and NetCDF, HDF5 and Parquet data files.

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
| `metacrud/` | Application code ([README](https://github.com/mccloudy/metacrud/blob/main/metacrud/README.md)), including the key syntax reference |
| `metacrud/handlers/` | One module per format family ([README](https://github.com/mccloudy/metacrud/blob/main/metacrud/handlers/README.md)) |
| `tests/` | Test suite and sample files ([README](https://github.com/mccloudy/metacrud/blob/main/tests/README.md)) |
| `integration/` | Right-click installers for Windows and Linux ([README](https://github.com/mccloudy/metacrud/blob/main/integration/README.md)) |
| `build.py` | Builds `dist/metacrud.pyz` and the Linux manual pages in `dist/man/` |
| `metacrud/shell/` | The Tab-completion scripts for bash, zsh and PowerShell, as printed by `metacrud completion` |
| `metacrud/help/` | The guide, the worked examples and the starter template, as shown by `metacrud help` |
| `docs/site/` | The documentation site's pages and its Sphinx configuration; `tools/build_docs.py` builds it |
| `CHANGELOG.md` | [What changed](https://github.com/mccloudy/metacrud/blob/main/CHANGELOG.md) from one version to the next |
| `pyproject.toml`, `MANIFEST.in` | The package for pip; [RELEASING.md](https://github.com/mccloudy/metacrud/blob/main/RELEASING.md) has the steps of a release |
| `docs/examples/` | The files the worked examples act on, before and after ([README](https://github.com/mccloudy/metacrud/blob/main/docs/examples/README.md)) |
| `tools/` | Development scripts: `build_vocabularies.py` regenerates the bundled vocabulary indexes, `build_docs.py` builds the documentation site, `check_packages.py` looks through the packages for pip before an upload |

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
their own licenses, listed below.

### Bundled vocabularies

The terms of Dublin Core and CSV on the Web and the QUDT units and quantity
kinds come with metacrud, so they can be looked up without a network
connection (`metacrud terms`).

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
are added as local vocabularies (`metacrud help vocabulary`).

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

## Tests

```
python -m unittest discover -s tests -v
```
