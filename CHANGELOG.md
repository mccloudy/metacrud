# Changelog

What changed in metacrud from one version to the next, newest first.

The form is that of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Version numbers follow [PEP 440](https://peps.python.org/pep-0440/): `0.1.0a1`
is the first alpha of 0.1.0. While the version begins with 0, anything may
still change between versions; what is stored in files is the exception,
because every form metacrud has ever written is still read.

## [Unreleased]

Nothing yet.

## [0.1.0a2] - 2026-12-14

### Changed

- `metacrud check` reports a template field that is not set as a warning,
  not an error, so a file is no longer failed for leaving out fields that
  nothing requires. `--strict` still counts it as a failure.
- The install instructions no longer ask for `pip install --pre`: pip
  installs a pre-release without it while there is no other release.
- The README's Python example shows a plain loop over the entries beside
  the one that writes each key in full.

## [0.1.0a1] - 2026-12-13

The first pre-release. There is no earlier version to compare with, so this
entry says what metacrud does.

### Added

**Storing metadata in files**

- Metadata is stored inside the file, as `prefix:name = value` pairs, in the
  place the file's format has for it, and the rest of the file is copied
  byte for byte. Every write is built in memory, read back and checked, and
  only then put in place of the file.
- Keys come from shared vocabularies (`dc:title`, `dcterms:license`,
  `qudt:hasUnit`), have short names for the common ones (`title`, `author`),
  or are the user's own (`project` is `local:project`). A key can be about a
  part of a file: `column[depth].qudt:hasUnit`,
  `sheet[Summary].column[depth].qudt:hasUnit`. Any key and any value may be
  stored.
- Pictures: PNG, JPEG (with Extended XMP past 64 KB), GIF, WebP, TIFF, SVG,
  HEIC and AVIF, as XMP.
- PDF, as XMP and the Info dictionary, added as an update at the end of the
  file. Earlier updates that changed nothing but metadata are dropped on
  each write, so the file does not grow; signed content is never touched.
- Sound and video: WAV, AVI, MP3, MP4 and QuickTime as XMP, kept in step
  with the file's own tags where it has them; FLAC and Ogg (Vorbis, Opus) as
  Vorbis comments.
- Documents: Word, Excel and PowerPoint (`.docx`, `.xlsx`, `.pptx` and the
  older `.doc`, `.xls`, `.ppt`), OpenDocument (`.odt`, `.ods`, `.odp`), as
  their document properties; EPUB 2 and 3, in the package's metadata.
- Data: CSV and TSV, in comment lines above the header row; JSON (as JSON-LD
  by default, or a plain form) and Jupyter notebooks, in one member; NetCDF,
  HDF5 (needs h5py) and Parquet, in each format's own attributes or
  key-value list.
- Text: HTML and XHTML, XML, Markdown and MDX, reStructuredText, AsciiDoc,
  Org, CSS, YAML, TOML and other configuration files, and source code in
  most languages. The format's own fields (a page's title, front matter) are used
  where they hold the value exactly; the rest is a block of comment lines.
- Archives: ZIP, in the archive comment, and tar, in a pax global header.
- XMP and JSON each have a plain form and an RDF form; both are always read,
  and a file keeps the form it has.
- A value that would break the standard a file is written in is refused
  unless forced: a date XMP has no form for, an EPUB without its title.
- Files labeled by earlier builds, under the names imprint and filemeta, are
  read, and move to the current form when next written.

**The command line**

- `metacrud`, or `mcrud` for short: `set`, `add`, `get`, `list`, `delete`,
  `clear`, `copy`, `prefix`, `column`, `columns`, `apply`, `check`,
  `compact`, `export`, `templates`, `config`, `formats`, `terms`, `help`,
  `completion` and `gui`.
- `metacrud check` reports what may be a slip: a mistyped key or value, a
  unit that does not fit its quantity kind, a described column the table
  lacks, a template's field that is not set.
- `metacrud export` writes the metadata of any file as RDF, in Turtle or
  RDF/XML, or as JSON or plain lines.
- Tab completion of commands, options, keys and listed values for bash, zsh
  and PowerShell.
- A built-in guide, worked examples, a starter template and a commented
  example configuration (`metacrud help`), and manual pages on Linux.
- Installers for Linux and Windows that add the commands and a right-click
  "Show metadata" entry for the current user.

**The window**

- `metacrud gui`: the entries of a file under their templates and
  vocabularies, or as a flat list; an outline and a form for the columns of
  a table or of a workbook's sheet.
- Known keys and values are offered while typing, with what each means, and
  rows that `metacrud check` would report are marked.

**Templates, vocabularies and configuration**

- Templates say which fields a file is expected to have and suggest values;
  several apply together. The 15 Dublin Core elements are the default.
- Bundled vocabularies, looked up without a network connection: Dublin Core
  and DCMI Metadata Terms, the DCMI types, CSV on the Web, and the QUDT
  units and quantity kinds with their UCUM codes.
- Vocabularies of one's own, as Turtle, JSON-LD or a hand-written list, in a
  folder beside the configuration.
- `metacrud.conf` for a user, a project and the system: template libraries
  and defaults, column fields, how typed values are split, the stored forms,
  PDF compaction, and how the window starts.

**The library**

- `import metacrud` gives everything the command does: `read`, `write`,
  `check`, `to_turtle`, templates, vocabularies, known keys and values.
  Everything exported has a docstring with an example.
- Python 3.8 or later and the standard library alone; h5py only for HDF5 and
  NetCDF-4 files.
- A package for pip, with the commands `metacrud` and `mcrud` and type
  hints marked for type checkers.

[Unreleased]: https://github.com/mccloudy/metacrud/commits/main
