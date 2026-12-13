# Format handlers

One module per format family. Each knows where that format keeps metadata and
how to change it without disturbing anything else.

| Module | Formats | Where the metadata goes |
|---|---|---|
| `png.py` | PNG | XMP packet in an `iTXt` chunk |
| `jpeg.py` | JPG | XMP packet in an APP1 segment; past 64 KB, Extended XMP in further APP1 segments |
| `gif.py` | GIF | XMP packet in an application extension; a GIF 87a file is marked as GIF 89a |
| `webp.py` | WebP | XMP packet in an `XMP ` chunk, announced in the `VP8X` chunk |
| `wav.py`, `avi.py` | WAV, AVI | XMP packet in a `_PMX` chunk after the other chunks; five keys also in the `LIST/INFO` tags players show |
| `riff.py` | (no format) | The RIFF container that WebP, WAV and AVI share, and the handler for a `_PMX` chunk and the `INFO` list |
| `mp3.py` | MP3 | XMP packet in a `PRIV` frame of the ID3v2 tag; a file with no tag gets one; five keys also in the frames players show |
| `id3text.py` | (no format) | Those frames (`TIT2`, `TPE1`, `TCOP`, `TDRC` or `TYER`, `COMM`) to and from entries |
| `nativeattrs.py` | (no format) | Entries as the named text values of a data format's own store: a key in full as the name, several values one to a line, the prefixes in `metacrud:prefixes` |
| `thriftcompact.py` | (no format) | Thrift's compact protocol, as much as changing one field of a structure needs: where each field begins and ends, and writing a header, a number, a string and a list header |
| `nativetags.py` | (no format) | A format's own tags beside an XMP packet: the packet wins, a tag supplies a key it lacks; what to refuse and say where the tags cannot be written |
| `flac.py` | FLAC | Vorbis comments: `TITLE`, `ARTIST`, `DESCRIPTION`, `DATE`, `COPYRIGHT`, `ORGANIZATION` and `LICENSE` for the title, creators, description, date, rights, publisher and license, every other key in one `METACRUD` comment |
| `ogg.py` | Ogg Vorbis, Opus | The same comments, in the stream's comment packet; the header's pages are laid out again |
| `vorbiscomment.py` | (no format) | Vorbis comments to and from entries, for FLAC and Ogg |
| `mp4.py` | MP4 (`.mp4`, `.m4v`, `.m4a`) | XMP packet in a `uuid` box after everything else, so nothing the file's tables point at moves; the item list (`moov/udta/meta/ilst`) is read, never written |
| `quicktime.py` | QuickTime (`.mov`, `.qt`) | XMP packet in an `XMP_` box in the movie header's user data (`moov/udta`); refused when the sound and pictures would have to move; the user data's text tags are read, never written |
| `heif.py` | HEIC, AVIF (`.heic`, `.heif`, `.avif`) | XMP packet as an item of the `meta` box (`iinf`, `iloc`, a `cdsc` reference to the picture), its bytes in an `mdat` box at the end; the picture's offsets are rewritten when `meta` grows, and the user is told |
| `tiff.py` | TIFF | XMP packet in tag 700 of the first image directory; packet and directory added at the end, nothing moved |
| `svg.py` | SVG | XMP packet in the `<metadata>` element of the outer `<svg>`, edited in the text |
| `pdf.py` | PDF | XMP metadata stream, appended as an incremental update in place of the earlier metadata-only ones |
| `ooxml.py` | Word, PowerPoint, Excel | `docProps/core.xml` and `docProps/custom.xml` |
| `oleoffice.py` | Word, Excel, PowerPoint, older formats (`.doc`, `.xls`, `.ppt`) | The `SummaryInformation` and `DocumentSummaryInformation` property streams (`oleprops.py`) of the compound file (`cfb.py`); a changed stream keeps its sectors and gets more at the end of the file |
| `odf.py` | OpenDocument text, spreadsheet, presentation, drawing | `meta.xml` |
| `epub.py` | EPUB books | The package file's `<metadata>`: Dublin Core elements, and `<meta>` elements for other keys; the identifier, title and language are not removed unless the write is forced |
| `ziparchive.py` | ZIP archives | The archive comment: the same block of lines as in a text file, after any comment already there |
| `tar.py` | tar archives (`.tar`) | A record `METACRUD.block` in a pax global header at the start of the archive, added to the one an archive already has; compressed archives are not handled |
| `netcdf.py` | NetCDF (`.nc`: the classic formats 1, 2 and 5; NetCDF-4 is passed to `hdf5.py`) | Global attributes, each named by its key in full (a column's key too), the prefixes in `metacrud:prefixes`; the CF and ACDD names for the title, publisher, source, description and creator are kept as copies of their keys. A variable's attributes are not written. The header is rebuilt and the data copied, its offsets rewritten |
| `parquet.py` | Parquet | The footer's key-value metadata: one pair for each key, named by the key in full, and the prefixes in `metacrud:prefixes`. Only the footer is written again, every other field of it passed through; an encrypted footer is refused |
| `hdf5.py` | HDF5 (`.h5`, `.hdf5`), and NetCDF-4 for `netcdf.py` | Attributes of the root group, each named by its key in full, the prefixes in `metacrud:prefixes`; the attributes of datasets are not written. The only handler that needs a package that does not come with Python: h5py, imported when such a file is met, with a refusal that says so where it is missing |
| `notebook.py` | Jupyter notebooks | The notebook's `metadata` object: its own `title` and `authors`, and one `metacrud` member in either form |
| `jsonfile.py` | JSON, JSON-LD | A `metacrud` member of the top-level object, added last and laid out as the file is; nothing else in the file is serialized again |
| `jsonmember.py` | (no format) | The two forms of that member: JSON-LD (the default) and plain |
| `text.py` | TXT, CSV, source code, Markdown, MDX, reStructuredText, AsciiDoc, Org, HTML, CSS | Comment block at the top of the file |
| `text.py` | XML, XHTML | The same block in a `<?metacrud ... ?>` processing instruction |
| `textfields.py` | (no format) | The fields a text format has of its own for some keys, used in place of the block: `<title>` and `<meta>` in the head of an HTML or XHTML page, the usual keys of a Markdown file's front matter, the keyword lines of an Org file, the header of an AsciiDoc document, the title and field list of a reStructuredText document |
| `encoding.py` | (no format) | How a text file is encoded: byte-order mark, XML declaration |

Two limits that come with the slots chosen. CSV has no comment syntax of
its own: the block is `#` lines above the header row, which a reader has to
be told to skip (`commentPrefix` in CSV on the Web, `comment="#"` in
pandas); Python's `csv` module returns them as rows. The picture handlers
read and write the XMP packet only: EXIF, IPTC and PNG text chunks are
copied byte for byte, neither read nor kept in step with it.

## The contract

A handler subclasses `registry.Handler` and provides:

- `name`, `description`, `extensions`, `storage`: shown by `metacrud formats`.
- `sniff(head)`: true if the first bytes identify the format. Set
  `binary = True` so a file with the right extension but the wrong content is
  refused.
- `read_bytes(data) -> Metadata`
- `write_bytes(data, metadata) -> bytes`: the complete new file content.
- Only where writes leave earlier metadata in the file (PDF):
  `write_compact(data, metadata) -> bytes`, the same without what earlier
  writes left behind, and `compact_bytes(data) -> bytes`, which removes that
  and leaves the metadata as it is. The base class gives `write_bytes` and
  the content unchanged.

- Only where a file of the format must have certain fields (an EPUB its
  title): `objections(data, metadata) -> list`, sentences saying what a write
  would take away. `registry.write` refuses such a write unless it is forced,
  and then returns the sentences as notes. The base class has none, except
  for a handler with `form_kind = "xmp"`: there it objects to a value the
  XMP specification does not allow for its property (`xmp.misfits`) and the
  file does not already hold. The text handler objects to removing a field
  its format requires (the title of an HTML page).

One handler object serves every file of its format, so a handler keeps
nothing about a file between calls.

Rules every handler follows:

1. Change only the metadata slot. Everything else is copied byte for byte.
2. Preserve metadata written by other software that the handler does not
   understand.
3. If the file is damaged, encrypted or uses a structure the handler does not
   fully understand, raise `MetacrudError` instead of guessing.
4. An empty `Metadata` removes the slot; where possible the result is identical
   to the file before it was ever tagged.

Handlers work on bytes in memory, so a file of several gigabytes (a long
video) needs that much memory. Reading the file, verifying the result and
replacing the original safely are done once, in `registry.write`.

## Adding a format

1. Add a module here (or, for a language with comments, a row in
   `LINE_FAMILIES`, `BLOCK_FAMILIES` or `CONTINUED_FAMILIES` in `text.py`).
2. Import it in `__init__.py`.
3. Add a sample file to `tests/fixtures/` and its name to `ALL` in
   `tests/test_metacrud.py`.

The CRUD, idempotence, transfer and command-line tests then cover the new
format. Add one test of its own showing the file's real content is untouched.

A handler module has this shape:

```python
from ..registry import Handler, register
from ..model import Metadata
from .. import xmp


@register
class ExampleHandler(Handler):
    name = "example"
    description = "Example image"
    extensions = (".exm",)
    storage = "XMP packet in the metadata block"
    binary = True                      # refuse files that fail sniff()

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[:4] == b"EXM1"

    def read_bytes(self, data: bytes) -> Metadata:
        return xmp.read_packet(find_packet(data))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        packet = xmp.update_packet(find_packet(data), md)   # None removes it
        return replace_packet(data, packet)
```

`find_packet` and `replace_packet` stand for the format-specific part: locating
the slot and rebuilding the file around it.

Most formats fit one of three cases:

- **The format has an XMP slot.** Find the packet, call `xmp.read_packet` and
  `xmp.update_packet`, and put the result back. `png.py` is the shortest
  example. Set `form_kind = "xmp"` on the handler. Scoped keys need nothing
  more from it: `xmp.py` stores them in the form `Metadata.form` names, as
  lines (`metacrud:scoped`, with `metacrud:prefixes`) or as nested structures
  (`csvw:tableSchema` for columns, `csvw:table` for sheets, `metacrud:part` for
  other parts), as
  `nested.py` lays down.
- **Text with comments.** Add the extension to a row of `LINE_FAMILIES`,
  `BLOCK_FAMILIES` or `CONTINUED_FAMILIES` (a marker and indented lines
  under it) in `text.py`, or add a row for a new comment syntax. If
  something must stay above the block (as `#!` lines and the property drawer
  of an Org file do), add a rule to
  `_preamble_lines`.
- **The format has its own name and value store.** Map it to and from
  `Metadata` directly, as `ooxml.py` and `odf.py` do, using the same prefix
  declarations and scoped-key names as the text form. What ZIP packages
  share is in `zippackage.py`. `sheets.py` reads the sheet names and
  header rows of a workbook (`.xlsx`, `.ods`) for `Handler.sheets`; it never
  writes.
