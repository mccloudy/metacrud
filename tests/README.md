# Tests

```
python -m unittest discover -s tests -v
```

Standard library only. Runs in a few seconds and writes only to temporary
folders.

## What is covered

| Test class | Checks |
|---|---|
| `ModelTests` | Key parsing, the text form, prefixes, Turtle export |
| `CrudTests` | Create, read, update, delete on every sample file; idempotent writes; clearing restores the original bytes |
| `PayloadIntegrityTests` | Image data, PDF bytes, Office parts and text bodies are unchanged; other software's metadata is kept |
| `SourceAndMarkdownTests` | `#!`, `<?php`, front matter and similar stay first; tagged programs still run and compile; config files still parse; Markdown renders the same; reStructuredText (one comment of indented lines) renders the same with docutils and AsciiDoc with asciidoctor; a value cannot close the comment of an MDX block, and the MDX compiler and React draw the same page but for white space between elements; AsciiDoc and Org blocks are their comment lines; the property drawer of a whole Org file, and comment lines above it, stay above the block, and Emacs reads the same properties and exports the same page |
| `LegacyNameTests` | Files tagged by the earlier `filemeta` versions still read and are upgraded on save |
| `FormerToolNameTests` | Files written while the tool was called imprint, one for each place a file holds the name (block marker, namespaces, XML instruction, JSON member in both forms, notebook, Vorbis comment, tar header entry, ZIP comment, XMP in both forms, EPUB 2 and 3, Office and OpenDocument properties, NetCDF, Parquet and HDF5 attributes): read as they were, written in the current form with nothing of the old left, a JSON member renamed where it is, a file with both members refused |
| `DocstringFormTests` | Everything the package exports, and every public method of its classes, has a docstring with a one-line summary, each argument described under `Args:`, what comes back under `Returns:`, the fields of a class under `Attributes:`, and an example; the package docstring lists every exported name |
| `DocstringExampleTests` | The examples in those docstrings are run as doctests and give what they say |
| `DocumentationSiteTests` | The documentation site in `docs/site/`: the guide and examples are the help files themselves, the reference names everything the package exports, the formats page is what `metacrud formats` prints, every page is in the contents, and the site builds without a warning (skipped where Sphinx, MyST or the theme is not installed: `pip install -r docs/site/requirements.txt`) |
| `PackageTests` | The package for pip: the wheel and the source package build; the wheel holds every module and data file byte for byte, the license, the credit and the typing marker, and nothing else; it says what `pyproject.toml` says; installed into a fresh environment, `metacrud` and `mcrud` run and the library finds its help, vocabularies and scripts; `twine check` accepts both (skipped where `build` or setuptools 77 is not installed) |
| `PackageCheckTests` | `tools/check_packages.py`, run on the packages before an upload: a file an editor left, an email address in the package details, an owner other than root in a source package, a path in its compression header, and the login name, host name or home folder of the machine that built it, in a file's name or content, are each reported |
| `ChangelogTests` | `CHANGELOG.md` begins with `Unreleased`, has well-formed version headings in order, newest first, and has an entry for the version being worked toward |
| `SafetyTests` | Encrypted, truncated, mislabeled and unsupported files are refused and left unchanged |
| `PdfCompactTests` | A PDF does not grow with edits and a deleted value is gone from it; `metacrud compact`; updates that changed more than metadata, and everything before them, are kept byte for byte, signed samples included; other software's metadata survives; `--compact`, `--no-compact` and the `[pdf] compact` setting on every command that writes and in the window's logic |
| `JpegExtendedTests` | Metadata over 64 KB in a JPEG: divided as the XMP specification lays down, largest values first; one segment as before when it fits; image and other segments untouched; pieces read in any order and size; segments that do not match the packet are not read and such a file is not written to; a file exiftool wrote is read and changed |
| `GifTests` | GIF: one block added, laid out as the XMP specification says, which a reader unaware of XMP steps over; after the loop count of an animation; every other block and bytes after the trailer untouched; a GIF 87a file given metadata is marked as GIF 89a and the user is told, on the command line, from `metacrud.write` and in the window's status line; damaged files are refused |
| `WebpTests` | WebP: one chunk added at the end and announced in the `VP8X` chunk, the RIFF length corrected; a file in the simple layout gets a `VP8X` chunk of its image's own size and transparency, which stays when the metadata is cleared; a file that had one is given back byte for byte; every other chunk and bytes after the container untouched; damaged files and images not understood are refused |
| `TiffTests` | TIFF, both byte orders and several pages: the packet and a copy of the first directory are added at the end and nothing else moves; the copy differs in tag 700 alone and still leads to the other pages; the file does not grow with edits and a deleted value is gone from it; clearing leaves a directory without the tag; a packet other software left elsewhere is blanked; camera raw and mislabeled files are not taken for TIFF; BigTIFF, damaged files and unreadable packets are refused |
| `SvgTests` | SVG: the packet goes in the `<metadata>` child of the outer `<svg>`, added as its first child when there is none, and the rest of the text is untouched; what else that element holds (Inkscape's RDF) survives; `<title>` and `<desc>` are left alone; encoding, byte-order mark and line endings kept; a prefixed outer element, an empty `<metadata/>`, a packet without its wrapper; a file Inkscape saved, with the packet's namespace declarations moved to the elements around it, is read and changed; look-alikes in comments, CDATA, attribute values and inner drawings are not taken for it; files that are not SVG, not well-formed, compressed or in an encoding that cannot hold the packet are refused |
| `NotebookTests` | Jupyter notebooks: the title and the authors go to the notebook's own `title` and `authors`, everything else to one `metacrud` member, which is absent when there is nothing for it; only the text of the `metadata` object changes, in the file's own indentation, line endings and member order; a title and authors other software wrote are read, and an author object with more than a name is kept; notebooks that are not valid, older than format 4 or not understood are refused |
| `XmlTests` | XML and XHTML: the block is a `<?metacrud ... ?>` processing instruction below the XML declaration and DOCTYPE and the file stays well-formed; no value can end it, for an XML parser or an HTML one; a block in the comment form earlier versions wrote into `.xhtml` files is read and replaced; HTML files keep the comment form; the declared encoding is kept, and one that cannot hold a value or is not supported is refused; files that are not well-formed are refused |
| `OdfTests` | OpenDocument files: only `meta.xml` changes and `mimetype` stays first and stored; standard keys go to the fields LibreOffice shows, the author to its "Created by"; the fields and custom properties of other software survive; a signed document is read but not written to; encrypted, damaged and mislabeled packages are refused; a package with no `meta.xml` gets one |
| `RiffMediaTests` | WAV and AVI: one chunk added after the others and the RIFF length corrected; the sound read back is the same; a last chunk written without its padding byte gets it, and it stays; a chunk elsewhere is replaced where it is; bytes after the container kept; an AVI in several RIFF parts is read but not changed; damaged files and files over 4 GB (RF64) are refused |
| `Mp3Tests` | MP3: one frame added after the tag's others, lengths written as the tag's version wants, the other frames, the padding and the sound untouched; a file with no tag gets one and comes back byte for byte; the frame is replaced where it is; private frames of other software are left alone; an ID3v2.2 tag is read as empty and not written; tags not understood and damaged files are refused; other files beginning with an ID3 tag are not taken for MP3 |
| `VorbisCommentTests` | The comments of FLAC and Ogg files: the title, creators and description under `TITLE`, `ARTIST` and `DESCRIPTION`, one comment a value; every other key in one `METACRUD` comment, absent when there is none; names read in any case and kept as written; comments of other names kept where they are; headers built and parsed |
| `FlacTests` | FLAC: only the comment block changes, the vendor string kept; a file with no comment block gets one after the first block and comes back byte for byte; tags already there are the title and creator; damaged files and more than a block holds are refused |
| `OggTests` | Ogg Vorbis and Opus: only the header's pages change, with Ogg's own checksum; the sound's pages, the setup packet and the vendor string untouched; a header that needs more pages has the later pages renumbered, their content the same, and the file comes back byte for byte when cleared; tags already there are the title and creator; several streams, other codecs and damaged files are refused |
| `Mp4Tests` | MP4: one box added after everything else and nothing before it moved; the index of a fragmented file stays last; the box is replaced where it is; a box other software put before the sound and pictures is blanked in place and nothing moves; other `uuid` boxes and boxes with a long length are left alone; cut files, a last box with no length, and QuickTime and HEIF files under any name are refused |
| `EpubTests` | EPUB books: every value comes back; only the package file changes, and outside its `<metadata>` nothing but the declared prefixes; other software's elements, comments and attributes stay; EPUB 3 books get `<meta property>` elements and declared prefixes, EPUB 2 books `<meta name>` elements; adding and removing gives the package file back; a changed value keeps its element's attributes and a removed element takes what refines it along; the identifier, title, language and modified date are not removed unless forced, from the command line, the API and the window's logic; signed books are read only, books under rights management refused |
| `ZipTests` | ZIP archives: only the archive comment and its length change, every member where and as it was; the block is the text form; a comment someone else wrote is kept and comes back byte for byte; more than a comment holds is refused, and so are damaged archives; Office and OpenDocument files keep their own handlers |
| `TransferTests` | Metadata survives a content-only copy, a ZIP round trip and a TAR round trip |
| `CliTests` | The same operations through the `metacrud` command; every command and option parses |
| `TemplateTests` | Template files parse or are refused with the line number; missing fields are reported without changing any sample file; suggested values are applied only where a value is lacking |
| `VocabularyTests` | The bundled vocabularies record their source, version and license and hold the expected terms; units carry their UCUM codes with the UCUM notices and the full license; `metacrud terms`; the single-file build carries them; the generator script on small samples |
| `GuideTests` | `metacrud help`; every command shown in the guide and the worked examples is run on copies of `docs/examples/before/` and must print what the text shows; the results match `docs/examples/after/`; every vocabulary term the help names exists; the starter template is valid |
| `ManualPageTests` | The Linux manual pages: `metacrud(1)` names every command and option and the exit statuses the commands really give; the guide and example pages hold the help's headings and code; Markdown to roff; `dist/man/` is current; the pages format in `groff` without warnings and `lexgrog` reads their names, when those are installed; the Linux installer puts the pages where `man` finds them and the uninstaller removes them |
| `RdfReaderTests` | The Turtle and JSON-LD readers: statements, errors naming file and line, nothing fetched; the same statements as rdflib reads, when rdflib is installed |
| `LocalVocabularyTests` | Vocabularies in folders: keys and values worked out from Turtle and JSON-LD, `vocabulary.conf` replacing that, the hand-written and JSON index formats, a local vocabulary in place of a bundled one, prefixes that need no declaring, and their use by `set`, `terms`, `config`, templates, completion and the window's logic |
| `ExampleSetTests` | The shipped example configuration, template and vocabulary: written by `metacrud config --example` and never over a file, printed by `metacrud help`, commented, naming every setting, and offering what the comments say |
| `KeyTests` | Known keys: which are offered, their descriptions, completing a half-typed key, suggestions for near misses and unknown prefixes; `metacrud complete` for every command; the completion scripts, with the bash one run in bash and the zsh one loaded in zsh when those shells are installed |
| `WindowLogicTests` | The window's editing logic and the Add dialog's key list without a display; the description of each row's key; the window itself, its Add dialog, its row tooltip and its help window when Tkinter and a display are present |
| `IndependentParserTests` | Tagged files open in other libraries and show the values; JPEGs with more than 64 KB of metadata are read in full by exiftool, and one exiftool enlarged is read here; GIFs are read by exiftool, one exiftool wrote is read and changed, and Pillow shows the same frames; the same three checks for WebP and for TIFF, where exiftool finds nothing it did not find before; SVG files are read by exiftool and, parsed by the standard library, hold the same drawing; xmllint takes them, rsvg-convert draws them pixel for pixel as before, and a file Inkscape saves again keeps every value; tiffinfo reads the TIFFs without complaint; xmllint takes XML and XHTML files, which in canonical form differ by the one instruction; a notebook is valid to nbformat, which sees the title and authors and the same cells, and keeps every value when it saves the notebook again; OpenDocument files are read by odfpy, and keep every value when LibreOffice opens and saves them again; exiftool reads WAV and AVI files, ffmpeg decodes the same sound and frames from them as before, and mutagen finds the same sound; the same three checks for MP3, where mutagen sees the other frames unchanged and keeps the packet when it saves the file; FLAC files pass `flac -t`, show their title and artists in metaflac, are read and changed after metaflac tags them, decode the same in ffmpeg, and keep every value when mutagen saves them; Ogg files draw no new complaint from ogginfo, decode the same in ffmpeg, with a header of one page or several, keep every value when mutagen or vorbiscomment writes them, and are changed again afterwards; MP4 files are read by exiftool, are read and changed after exiftool writes them, decode the same in ffmpeg, and show mutagen the same tags and length; EPUB books are as valid to epubcheck as before; `unzip` shows the block of a ZIP archive and lists the same members, and `zip -T` finds the archive sound; compacted PDFs pass `qpdf --check` and keep their pages; signed PDFs changed after signing still validate, with the same verdict whether or not updates were dropped; ncdump shows NetCDF files' values and the same data; h5dump shows HDF5 and NetCDF-4 files' attributes; DuckDB reads Parquet files' rows unchanged and their key-value pairs |

Some checks use other software when it is installed and are skipped when it is
not: Pillow, pypdf, python-docx, python-pptx, openpyxl, odfpy, nbformat, docutils, asciidoctor, Emacs, LibreOffice, Inkscape, xmllint, rsvg-convert, tiffinfo, PyYAML, markdown-it-py, rdflib,
pyHanko, qpdf, pdfsig (poppler-utils), exiftool, ncdump, h5dump, DuckDB, bsdtar, the MDX
compiler with React (`npm install -g @mdx-js/mdx react react-dom`), and the interpreters and compilers for the source samples (sh, node, php,
ruby, perl, make, gcc, rustc, go, javac).

## Sample files

`fixtures/` holds one real file per format or comment style. The `legacy_*`
files were written by an earlier build under the name filemeta, the
`former_*` files by a later one that kept keys typed without a prefix in the
tool's own namespace, and the `renamed_*` files by the last build under the
name imprint (each is a sample of the same name given a title, a key without
a prefix, a key under a declared prefix and two keys about a column). None
of them can be made again by the code as it is, and none may be regenerated:
they are the proof that such files still read.

`make_fixtures.py` recreates the binary samples (images, PDFs, Office files).
It needs Pillow, reportlab, pikepdf, python-docx, python-pptx and openpyxl; the
tests themselves do not.

`make_signed_fixtures.py` recreates the two signed PDFs from `sample.pdf`:
`sample_signed.pdf`, and `sample_signed_after_metadata.pdf`, which was given
metadata before it was signed. It needs pyHanko and cryptography, and signs
with a certificate made for the purpose whose key is thrown away, so the
files differ on every run.

`make_odf_fixtures.py` recreates the OpenDocument samples with LibreOffice:
`sample.odt`, `sample.ods` and `sample.odp` are the Office samples saved as
OpenDocument, and `sample_encrypted.odt` is `sample.odt` saved with the
password `secret`. It needs LibreOffice and its Python bridge, and the files
differ on every run.

`sample.wav` and `sample_8bit.wav` were written by Python's `wave` module;
the second has an odd number of bytes of sound and no padding byte after
them. `sample_info.wav` (with a `LIST` chunk of tags) and `sample.avi` (one
second of test picture and tone) were written by ffmpeg.

`sample.mp3` (no tag), `sample_id3v23.mp3` and `sample_id3v24.mp3` (a tag
of each version) were written by ffmpeg; `sample_padded.mp3` is the first
given a tag with padding by mutagen 1.48.

`sample.flac` was encoded from `sample.wav` by flac 1.5.0;
`sample_tags.flac` the same with four tags and no padding, and
`sample_bare.flac` is that file with its comment block and seek table
removed by metaflac.

`sample.ogg` and `sample_tags.ogg` (with three tags) were encoded from
`sample.wav` by oggenc; `sample.opus` is half a second of tone encoded by
ffmpeg with libopus.

`sample.mp4` (one second of test picture and tone), `sample_faststart.mp4`
(the same with the movie box before the pictures and sound),
`sample_fragmented.mp4` (in fragments, with an index at the end),
`sample.m4a` (sound alone) and `sample.mov` (QuickTime, for refusing) were
written by ffmpeg. `sample_exiftool.mp4` is `sample.mp4` given a title by
exiftool 13.50, which put its XMP box before the pictures and sound.

`sample.epub` is LibreOffice's export of `sample.odt` (an EPUB 3 book, its
package file on one line). `make_epub_fixtures.py` writes the other two by
hand, the same on every run: `sample_epub2.epub`, an EPUB 2 book with the
attributes and `<meta name>` elements older software writes, and
`sample_refined.epub`, an EPUB 3 book with refining elements, a declared
prefix and a link.

`sample.zip` was made by Info-ZIP's `zip` 3.0 from three small files, one
deflated and two stored; `sample_comment.zip` is the same archive given a
two-line comment with `zip -z`.

`sample_extended.jpg` is `sample.jpg` given a title, two subjects and an
80 KB description by exiftool 13.50, which stored the description as
Extended XMP. It shows that such a file from other software is read.

## Adding a format

Add a sample to `fixtures/` and its name to `ALL` (or `TEXT_FAMILY`) at the top
of `test_metacrud.py`. The CRUD, idempotence, transfer and command-line tests
then cover it. Add one test of its own showing the file's real content is
untouched.

## The changelog

`CHANGELOG.md` in the repository root says what changed between versions, in
the form of Keep a Changelog. A pull request that changes what a user sees
or what is stored adds a line under `Unreleased`, in the section it belongs
to (Added, Changed, Deprecated, Removed, Fixed, Security), written for
someone who uses metacrud and has not read the code. At a release the
`Unreleased` lines move under a heading with the version and the date.

## On GitHub's machines

`.github/workflows/tests.yml` runs the suite on Ubuntu and on Windows, with
Python 3.8 and 3.14, and then repeats the window tests to show any that fail
only now and then. It is started by hand and by nothing else:

```
gh workflow run tests.yml --ref BRANCH
gh workflow run tests.yml --ref BRANCH -f window_runs=30
```

`.github/workflows/full.yml` is the full run: Ubuntu and Windows with
Python 3.14, every package and program the tests look for installed, and the
suite run by `tools/run_full.py`. There a skipped test is a check that did not
run, so the run fails on any skip not allowed for that system (the table
`ALLOWED_SKIPS`, with the reason for each), and on any interpreter, compiler or
module that the tests would pass over without a word (`REQUIRED_PROGRAMS`,
`REQUIRED_MODULES`). It is started by hand too:

```
gh workflow run full.yml --ref BRANCH
```

`python tools/run_full.py` gives the same report on your own machine.

The full run also has a trial job for compressed tar archives (GitHub issue
98), which metacrud does not handle yet: `tools/try_compressed_tar.py` builds a
`.tar.gz`, `.tar.bz2` and `.tar.xz` with metacrud's header as a compressed
member of its own in front of the original stream, and has each system's tar
programs and 7-Zip list and extract them. On Linux it also tries readers that
may stop after the first compressed member: p7zip 16.02, and small programs
using Apache Commons Compress (Java), Rust's `tar`, `flate2`, `bzip2` and `xz2`
crates, node-tar, Go's standard library and .NET's `System.Formats.Tar`. That
step may fail without failing the run, since which of them fail is what it is
there to find out. To run the trial alone:

```
gh workflow run full.yml --ref BRANCH -f trial-only=true
```

The window tests do not ask the display whether a widget is drawn, where a row
is on screen or which box has the keyboard: a display may answer late or not
at all, and WSL's does. They ask the layout, and call what a key press or a
click reaches. A new window test should do the same.

## Not covered here

The suite opens the window only where Tkinter and a display are present, and
never opens its dialogs. The right-click entries and other software's view of
a tagged file need a desktop. Check these by hand.

On Linux:

1. `sh integration/linux/install.sh`, then `metacrud set` and `metacrud list` on
   your own files.
2. `metacrud gui somefile.png`: add, edit, delete, save, close and reopen.
3. Right-click a file in the file manager and choose "Show metadata" (GNOME
   Files: under Scripts).
4. Open an edited PDF, `.docx` and `.pptx` in your usual viewers.

On Windows:

1. `powershell -ExecutionPolicy Bypass -File integration\windows\install.ps1 -AddToPath`.
2. Right-click a file and choose "Show metadata" (Windows 11: under "Show more
   options").
3. Explorer > Properties > Details shows title, authors and tags for an edited
   `.jpg` and `.docx`.
4. Open an edited `.docx` and `.pptx` in Word and PowerPoint: no repair
   prompt, and File > Info > Properties > Advanced Properties > Custom lists
   the custom keys. Save from Word, then `metacrud list` again.
5. Open an edited PDF in Acrobat or Edge: Document Properties shows the title
   and author.

Across systems: tag files on one system, copy them to the other (USB stick,
network share, `scp`, email), and run `metacrud list` there. Edit on the second
system, copy back, and list again.
