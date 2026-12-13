# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""PDF: the XMP packet lives in a metadata stream referenced from the catalog.

Writing uses an *incremental update*: new objects, a new cross-reference
section and a new trailer are appended to the end of the file.  Not one byte
of the original document is changed, which is how PDF is designed to be
edited (it is also how signatures and form filling work).

Each such update stays in the file, so a compacting write first leaves out
the updates at the end of the file that changed nothing but metadata, and
appends one in their place.  An update that changed anything else (a page, a
form field, a signature) is kept, with everything before it.

The four classic Info-dictionary fields (Title, Author, Subject, Keywords) are
kept in step with the XMP so every PDF viewer shows them.

Only the standard library is used, so this module contains a small PDF object
parser.  If it meets a structure it does not fully understand it refuses to
write rather than risk damaging the document.
"""
from __future__ import annotations

import re
import zlib
from typing import Dict, List, Optional, Tuple, Any

from ..model import Metadata, Entry, MetacrudError
from ..registry import Handler, register
from .. import xmp

WS = b"\x00\t\n\x0c\r "
DELIMS = b"()<>[]{}/%"


class Unsupported(MetacrudError):
    def __init__(self, why: str):
        super().__init__("this PDF cannot be edited safely (%s); file left unchanged" % why)


class Name(str):
    """A PDF name such as /Type (stored without the slash)."""


class Ref(tuple):
    """An indirect reference: (object number, generation)."""
    def __new__(cls, num: int, gen: int):
        return tuple.__new__(cls, (num, gen))


class PdfDict(dict):
    """A dictionary that also remembers the raw bytes of each value."""
    def __init__(self):
        super().__init__()
        self.raw: Dict[str, bytes] = {}
        self.raw_name: Dict[str, bytes] = {}


class PdfString(bytes):
    pass


class XrefSection:
    """One cross-reference section: where it is, what it lists and what its trailer says."""

    def __init__(self, offset: int, entries: Dict[int, Tuple], trailer: PdfDict,
                 is_stream: bool) -> None:
        self.offset = offset
        self.entries = entries
        self.is_stream = is_stream
        # As written: the document's trailer is later filled in from older sections.
        self.trailer_keys = frozenset(trailer)
        self.hybrid = "XRefStm" in trailer
        prev = trailer.get("Prev")
        self.prev: Optional[int] = prev if isinstance(prev, int) else None


_REF_RE = re.compile(rb"(\d+)[\x00\t\n\x0c\r ]+(\d+)[\x00\t\n\x0c\r ]+R(?![^\x00\t\n\x0c\r ()<>\[\]{}/%])")
_NUM_RE = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)")
_OBJ_RE = re.compile(rb"(\d+)[\x00\t\n\x0c\r ]+(\d+)[\x00\t\n\x0c\r ]+obj")


def skip_ws(data: bytes, pos: int) -> int:
    n = len(data)
    while pos < n:
        c = data[pos]
        if c in WS:
            pos += 1
        elif c == 0x25:  # % comment
            while pos < n and data[pos] not in b"\r\n":
                pos += 1
        else:
            break
    return pos


def _decode_name(raw: bytes) -> str:
    return re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw).decode("latin-1")


def parse_value(data: bytes, pos: int) -> Tuple[Any, int]:
    pos = skip_ws(data, pos)
    if pos >= len(data):
        raise Unsupported("unexpected end of data")
    c = data[pos:pos + 1]
    if data[pos:pos + 2] == b"<<":
        return parse_dict(data, pos)
    if c == b"/":
        end = pos + 1
        while end < len(data) and data[end] not in WS and data[end] not in DELIMS:
            end += 1
        return Name(_decode_name(data[pos + 1:end])), end
    if c == b"(":
        depth, i, out = 1, pos + 1, bytearray()
        while i < len(data):
            ch = data[i]
            if ch == 0x5C:  # backslash
                i += 1
                esc = data[i:i + 1]
                table = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
                         b"(": b"(", b")": b")", b"\\": b"\\"}
                if esc in table:
                    out += table[esc]
                    i += 1
                elif esc in (b"\r", b"\n"):
                    i += 2 if data[i:i + 2] == b"\r\n" else 1
                elif esc.isdigit():
                    m = re.match(rb"[0-7]{1,3}", data[i:i + 3])
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += len(m.group(0))
                else:
                    out += esc
                    i += 1
                continue
            if ch == 0x28:
                depth += 1
            elif ch == 0x29:
                depth -= 1
                if depth == 0:
                    return PdfString(bytes(out)), i + 1
            out.append(ch)
            i += 1
        raise Unsupported("unterminated string")
    if c == b"<":
        end = data.find(b">", pos)
        if end < 0:
            raise Unsupported("unterminated hex string")
        hexdigits = re.sub(rb"[^0-9A-Fa-f]", b"", data[pos + 1:end])
        if len(hexdigits) % 2:
            hexdigits += b"0"
        return PdfString(bytes.fromhex(hexdigits.decode("ascii"))), end + 1
    if c == b"[":
        items, pos = [], pos + 1
        while True:
            pos = skip_ws(data, pos)
            if data[pos:pos + 1] == b"]":
                return items, pos + 1
            item, pos = parse_value(data, pos)
            items.append(item)
    m = _REF_RE.match(data, pos)
    if m:
        return Ref(int(m.group(1)), int(m.group(2))), m.end()
    m = _NUM_RE.match(data, pos)
    if m:
        text = m.group(0)
        return (float(text) if b"." in text else int(text)), m.end()
    for word, value in ((b"true", True), (b"false", False), (b"null", None)):
        if data.startswith(word, pos):
            return value, pos + len(word)
    raise Unsupported("unrecognized syntax at byte %d" % pos)


def parse_dict(data: bytes, pos: int) -> Tuple[PdfDict, int]:
    d = PdfDict()
    pos += 2
    while True:
        pos = skip_ws(data, pos)
        if data[pos:pos + 2] == b">>":
            return d, pos + 2
        if data[pos:pos + 1] != b"/":
            raise Unsupported("malformed dictionary at byte %d" % pos)
        key_start = pos
        key, pos = parse_value(data, pos)
        raw_key = data[key_start + 1:pos]
        vstart = skip_ws(data, pos)
        value, pos = parse_value(data, vstart)
        d[str(key)] = value
        d.raw[str(key)] = data[vstart:pos]
        d.raw_name[str(key)] = raw_key


def _png_unpredict(data: bytes, columns: int, bpp: int) -> bytes:
    row_len = columns * bpp
    out = bytearray()
    prev = bytearray(row_len)
    for start in range(0, len(data), row_len + 1):
        ftype = data[start]
        row = bytearray(data[start + 1:start + 1 + row_len])
        if len(row) < row_len:
            row.extend(bytes(row_len - len(row)))
        if ftype == 1:
            for i in range(bpp, row_len):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(row_len):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(row_len):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pred) & 0xFF
        elif ftype != 0:
            raise Unsupported("unknown predictor in cross-reference stream")
        out += row
        prev = row
    return bytes(out)


class Document:
    """Just enough of a PDF reader to find the catalog, Info and metadata stream."""

    def __init__(self, data: bytes):
        self.data = data
        if not data.startswith(b"%PDF-"):
            raise MetacrudError("not a PDF file")
        idx = data.rfind(b"startxref")
        if idx < 0:
            raise Unsupported("no cross-reference pointer found")
        m = re.match(rb"startxref[\x00\t\n\x0c\r ]+(\d+)", data[idx:idx + 64])
        if not m:
            raise Unsupported("malformed cross-reference pointer")
        self.startxref = int(m.group(1))
        self.xref: Dict[int, Tuple] = {}
        self.newest: Optional[XrefSection] = None
        self.trailer: Optional[PdfDict] = None
        self.uses_xref_stream = False
        self._objstm_cache: Dict[int, Dict[int, bytes]] = {}
        self._load_xref_chain()
        if self.trailer is None or not isinstance(self.trailer.get("Root"), Ref):
            raise Unsupported("no document catalog found")
        if "Encrypt" in self.trailer:
            raise Unsupported("the document is encrypted")

    # -- cross-reference ----------------------------------------------------
    def _load_xref_chain(self) -> None:
        offset, seen, first = self.startxref, set(), True
        while offset is not None:
            if offset in seen or offset >= len(self.data):
                raise Unsupported("damaged cross-reference chain")
            seen.add(offset)
            pos = skip_ws(self.data, offset)
            is_stream = not self.data.startswith(b"xref", pos)
            trailer, entries = self._load_stream(pos) if is_stream else self._load_classic(pos)
            self._take_entries(entries)
            if first:
                self.newest = XrefSection(offset, entries, trailer, is_stream)
                self.trailer = trailer
                self.uses_xref_stream = is_stream
                first = False
            else:
                for k in ("Root", "Info", "ID", "Encrypt"):
                    if k not in self.trailer and k in trailer:
                        self.trailer[k] = trailer[k]
                        self.trailer.raw[k] = trailer.raw[k]
                        self.trailer.raw_name[k] = trailer.raw_name[k]
            if not is_stream and isinstance(trailer.get("XRefStm"), int):
                if trailer["XRefStm"] not in seen:
                    seen.add(trailer["XRefStm"])
                    self._take_entries(self._load_stream(skip_ws(self.data, trailer["XRefStm"]))[1])
            prev = trailer.get("Prev")
            offset = prev if isinstance(prev, int) else None

    def _take_entries(self, entries: Dict[int, Tuple]) -> None:
        """Add a section's entries; an object already listed by a newer section keeps that entry."""
        for num, entry in entries.items():
            self.xref.setdefault(num, entry)

    def _load_classic(self, pos: int) -> Tuple[PdfDict, Dict[int, Tuple]]:
        """Read the table at pos: its trailer and the entries it lists."""
        data = self.data
        entries: Dict[int, Tuple] = {}
        pos = skip_ws(data, pos + 4)
        while not data.startswith(b"trailer", pos):
            m = re.match(rb"(\d+)[\x00\t\n\x0c\r ]+(\d+)", data[pos:pos + 40])
            if not m:
                raise Unsupported("malformed cross-reference table")
            first, count = int(m.group(1)), int(m.group(2))
            pos = skip_ws(data, pos + m.end())
            for i in range(count):
                m = re.match(rb"(\d{10}) (\d{5}) ([nf])", data[pos:pos + 20])
                if not m:
                    raise Unsupported("malformed cross-reference entry")
                if m.group(3) == b"n":
                    entries.setdefault(first + i, ("n", int(m.group(1)), int(m.group(2))))
                else:
                    entries.setdefault(first + i, ("f",))
                pos = skip_ws(data, pos + m.end())
        pos = skip_ws(data, pos + len(b"trailer"))
        if data[pos:pos + 2] != b"<<":
            raise Unsupported("malformed trailer")
        trailer, _ = parse_dict(data, pos)
        return trailer, entries

    def _load_stream(self, pos: int) -> Tuple[PdfDict, Dict[int, Tuple]]:
        """Read the cross-reference stream at pos: its dictionary and the entries it lists."""
        d, stream, _, _ = self._object_at(pos)
        if not isinstance(d, PdfDict) or d.get("Type") != "XRef" or stream is None:
            raise Unsupported("cross-reference data not found where expected")
        body = self._decode_stream(d, stream)
        w = d.get("W")
        if not (isinstance(w, list) and len(w) == 3 and all(isinstance(x, int) for x in w)):
            raise Unsupported("malformed cross-reference stream")
        index = d.get("Index") or [0, d.get("Size", 0)]
        row = sum(w)
        if row == 0:
            raise Unsupported("malformed cross-reference stream")
        p = 0
        entries: Dict[int, Tuple] = {}
        for first, count in zip(index[0::2], index[1::2]):
            for i in range(count):
                if p + row > len(body):
                    raise Unsupported("truncated cross-reference stream")
                f = [int.from_bytes(body[p + sum(w[:k]):p + sum(w[:k + 1])], "big") for k in range(3)]
                p += row
                kind = f[0] if w[0] else 1
                if kind == 1:
                    entries.setdefault(first + i, ("n", f[1], f[2]))
                elif kind == 2:
                    entries.setdefault(first + i, ("c", f[1], f[2]))
                else:
                    entries.setdefault(first + i, ("f",))
        return d, entries

    # -- objects ------------------------------------------------------------
    def _object_at(self, pos: int):
        """Parse 'N G obj ...' at pos.  Returns (value, stream bytes or None, num, gen)."""
        data = self.data
        m = _OBJ_RE.match(data, skip_ws(data, pos))
        if not m:
            raise Unsupported("object not found at byte %d" % pos)
        num, gen = int(m.group(1)), int(m.group(2))
        value, end = parse_value(data, m.end())
        end = skip_ws(data, end)
        stream = None
        if isinstance(value, PdfDict) and data.startswith(b"stream", end):
            start = end + 6
            if data[start:start + 2] == b"\r\n":
                start += 2
            elif data[start:start + 1] in (b"\n", b"\r"):
                start += 1
            length = value.get("Length")
            if isinstance(length, Ref):
                length = self.resolve(length)
            if not isinstance(length, int) or not data[start + length:start + length + 32].lstrip(WS).startswith(b"endstream"):
                stop = data.find(b"endstream", start)
                if stop < 0:
                    raise Unsupported("unterminated stream")
                length = stop - start
                # Trim the end-of-line that precedes 'endstream'.
                if data[start + length - 2:start + length] == b"\r\n":
                    length -= 2
                elif data[start + length - 1:start + length] in (b"\n", b"\r"):
                    length -= 1
            stream = data[start:start + length]
        return value, stream, num, gen

    def get(self, num: int):
        """Return (value, stream bytes or None, generation) for object num."""
        entry = self.xref.get(num)
        if entry is None or entry[0] == "f":
            return None, None, 0
        if entry[0] == "n":
            value, stream, found, gen = self._object_at(entry[1])
            if found != num:
                raise Unsupported("cross-reference table does not match the objects")
            return value, stream, gen
        stm_num, _ = entry[1], entry[2]
        objs = self._objstm_cache.get(stm_num)
        if objs is None:
            d, stream, _ = self.get(stm_num)
            if not isinstance(d, PdfDict) or stream is None or d.get("Type") != "ObjStm":
                raise Unsupported("damaged object stream")
            body = self._decode_stream(d, stream)
            n, first = d.get("N"), d.get("First")
            if not isinstance(n, int) or not isinstance(first, int):
                raise Unsupported("damaged object stream")
            nums = [int(x) for x in body[:first].split()]
            if len(nums) < 2 * n:
                raise Unsupported("damaged object stream")
            objs = {}
            for i in range(n):
                start = first + nums[2 * i + 1]
                stop = first + nums[2 * i + 3] if i + 1 < n else len(body)
                objs[nums[2 * i]] = body[start:stop]
            self._objstm_cache[stm_num] = objs
        if num not in objs:
            raise Unsupported("object missing from object stream")
        value, _ = parse_value(objs[num], 0)
        return value, None, 0

    def resolve(self, value):
        seen = 0
        while isinstance(value, Ref):
            value = self.get(value[0])[0]
            seen += 1
            if seen > 20:
                raise Unsupported("circular reference")
        return value

    def _decode_stream(self, d: PdfDict, stream: bytes) -> bytes:
        filters = self.resolve(d.get("Filter"))
        parms = self.resolve(d.get("DecodeParms"))
        if filters is None:
            filters = []
        if not isinstance(filters, list):
            filters = [filters]
        if not isinstance(parms, list):
            parms = [parms]
        data = stream
        for i, f in enumerate(filters):
            if f != "FlateDecode":
                raise Unsupported("stream uses the %s filter" % f)
            try:
                data = zlib.decompress(data)
            except zlib.error:
                try:
                    data = zlib.decompressobj().decompress(data)
                except zlib.error:
                    raise Unsupported("a compressed stream is damaged")
            p = self.resolve(parms[i]) if i < len(parms) else None
            if isinstance(p, dict):
                predictor = self.resolve(p.get("Predictor", 1))
                if predictor >= 10:
                    columns = self.resolve(p.get("Columns", 1))
                    colors = self.resolve(p.get("Colors", 1))
                    bits = self.resolve(p.get("BitsPerComponent", 8))
                    data = _png_unpredict(data, columns * 1, max(1, colors * bits // 8))
                elif predictor != 1:
                    raise Unsupported("stream uses a TIFF predictor")
        return data

    # -- the parts we care about -------------------------------------------
    def catalog(self) -> Tuple[PdfDict, int, int]:
        ref = self.trailer["Root"]
        value, _, gen = self.get(ref[0])
        if not isinstance(value, PdfDict):
            raise Unsupported("document catalog is unreadable")
        return value, ref[0], gen

    def metadata_stream(self) -> Tuple[Optional[bytes], Optional[int], int]:
        """Return (XMP packet bytes or None, object number or None, generation)."""
        cat, _, _ = self.catalog()
        ref = cat.get("Metadata")
        if not isinstance(ref, Ref):
            return None, None, 0
        d, stream, gen = self.get(ref[0])
        if not isinstance(d, PdfDict) or stream is None:
            return None, None, 0
        return self._decode_stream(d, stream), ref[0], gen

    def info(self) -> Tuple[Optional[PdfDict], Optional[int], int]:
        ref = self.trailer.get("Info")
        if not isinstance(ref, Ref):
            return None, None, 0
        value, _, gen = self.get(ref[0])
        if not isinstance(value, PdfDict):
            return None, None, 0
        return value, ref[0], gen

    def info_text(self, d: Optional[PdfDict], key: str) -> Optional[str]:
        if d is None or key not in d:
            return None
        value = self.resolve(d[key])
        if not isinstance(value, bytes):
            return None
        return decode_text(value)


def decode_text(raw: bytes) -> str:
    if raw.startswith(b"\xfe\xff"):
        text = raw[2:].decode("utf-16-be", "replace")
    elif raw.startswith(b"\xff\xfe"):
        text = raw[2:].decode("utf-16-le", "replace")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8", "replace")
    else:
        text = raw.decode("latin-1")
    return text.rstrip("\x00")


def encode_text(text: str) -> bytes:
    if all(32 <= ord(c) < 127 for c in text):
        esc = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        return b"(" + esc.encode("ascii") + b")"
    return b"<FEFF" + text.encode("utf-16-be").hex().upper().encode("ascii") + b">"


# Info dictionary field <- model key
INFO_FIELDS = (
    ("Title", "dc:title"),
    ("Author", "dc:creator"),
    ("Subject", "dc:description"),
    ("Keywords", "pdf:Keywords"),
)


def _info_values(md: Metadata) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {}
    for field, key in INFO_FIELDS:
        values = md.get(key)
        out[field] = "; ".join(values) if values else None
    return out


class _ObjectNumbers:
    """Hands out object numbers for an update; `size` is the trailer's Size so far."""

    def __init__(self, size: int) -> None:
        self.size = size

    def take(self) -> int:
        """The next unused object number."""
        self.size += 1
        return self.size - 1


# What the trailer of an update may hold when the update changed nothing but
# metadata: the usual keys, and those of a cross-reference stream.
_UPDATE_TRAILER_KEYS = frozenset((
    "Size", "Root", "Info", "ID", "Prev",
    "Type", "W", "Index", "Length", "Filter", "DecodeParms",
))

# One object of an update: (number, generation, body).
_Object = Tuple[int, int, bytes]


@register
class PdfHandler(Handler):
    name = "pdf"
    description = "PDF document"
    extensions = (".pdf",)
    storage = "XMP metadata stream, added by incremental update"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"%PDF-")

    def read_bytes(self, data: bytes) -> Metadata:
        doc = Document(data)
        packet, _, _ = doc.metadata_stream()
        md = xmp.read_packet(packet)
        # Older PDFs carry these only in the Info dictionary.
        info, _, _ = doc.info()
        for field, key in INFO_FIELDS:
            if md.get(key):
                continue
            text = doc.info_text(info, field)
            if text:
                md.entries.append(Entry(None, key, text))
                md.prefixes.setdefault(key.split(":")[0],
                                       xmp.KNOWN_PREFIXES[key.split(":")[0]])
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        doc = Document(data)
        return _updated(doc, _wanted_packet(doc, md), _wanted_info(doc, md))

    def write_compact(self, data: bytes, md: Metadata) -> bytes:
        doc = Document(data)
        return _updated(_base_of(doc), _wanted_packet(doc, md), _wanted_info(doc, md))

    def compact_bytes(self, data: bytes) -> bytes:
        doc = Document(data)
        base = _base_of(doc)
        if base is doc:
            return data
        packet, _, _ = doc.metadata_stream()
        info, _, _ = doc.info()
        return _updated(base, packet, _info_body(info))


def _wanted_packet(doc: Document, md: Metadata) -> Optional[bytes]:
    """The XMP packet doc is to have for md, or None for no metadata stream at all."""
    existing, _, _ = doc.metadata_stream()
    return xmp.update_packet(existing, md)


def _wanted_info(doc: Document, md: Metadata) -> Optional[bytes]:
    """The Info dictionary doc is to have for md, or None for the one it has, if any."""
    info, _, _ = doc.info()
    wanted = _info_values(md)
    current = {f: doc.info_text(info, f) for f, _ in INFO_FIELDS}
    if all((wanted[f] or None) == (current[f] or None) for f, _ in INFO_FIELDS):
        return _info_body(info)
    changes = {f: (encode_text(v) if v else None) for f, v in wanted.items()}
    return _dict_with(info if info is not None else PdfDict(), changes)


def _info_body(info: Optional[PdfDict]) -> Optional[bytes]:
    """An Info dictionary as it is written in the file, or None when there is none."""
    return None if info is None else _dict_with(info, {})


def _base_of(doc: Document) -> Document:
    """doc without the updates at its end that changed nothing but metadata."""
    older = _before_newest_update(doc)
    while older is not None:
        doc = older
        older = _before_newest_update(doc)
    return doc


def _before_newest_update(doc: Document) -> Optional[Document]:
    """The document as it was before its newest update, if that update changed
    nothing but metadata; None if it changed more, or is not understood well
    enough to be sure."""
    section = doc.newest
    if section.prev is None or section.hybrid or not section.trailer_keys <= _UPDATE_TRAILER_KEYS:
        return None
    offsets = [entry[1] for entry in section.entries.values() if entry[0] == "n"]
    if not offsets or any(entry[0] == "c" for entry in section.entries.values()):
        return None
    start = min(offsets)
    head = doc.data[:start]
    if not head.rstrip(b"\r\n ").endswith(b"%%EOF"):
        return None
    try:
        older = Document(head)
    except Unsupported:
        return None
    if older.startxref != section.prev or not _only_metadata_differs(doc, older):
        return None
    return older


def _only_metadata_differs(newer: Document, older: Document) -> bool:
    """Whether newer's newest update left older as it was apart from the
    metadata stream, the Info dictionary and the catalog's pointer to the stream."""
    if newer.trailer["Root"] != older.trailer["Root"]:
        return False
    if newer.trailer.raw.get("ID") != older.trailer.raw.get("ID"):
        return False
    catalog, catalog_num, _ = newer.catalog()
    if catalog_num in newer.newest.entries and not _same_but_metadata(catalog, older.catalog()[0]):
        return False
    allowed = [catalog_num] + _metadata_numbers(newer, older)
    return all(num in allowed if entry[0] == "n" else _same_or_new(older, num, None)
               for num, entry in newer.newest.entries.items())


def _same_but_metadata(catalog: PdfDict, other: PdfDict) -> bool:
    """Whether two catalogs are written alike apart from their /Metadata entry."""
    return ({key: catalog.raw[key] for key in catalog if key != "Metadata"}
            == {key: other.raw[key] for key in other if key != "Metadata"})


def _metadata_numbers(newer: Document, older: Document) -> List[int]:
    """The objects newer's newest update may define besides the catalog: its
    metadata stream and its Info dictionary, each where older has the same
    thing under that number or nothing, and its own cross-reference stream."""
    numbers = []
    _, metadata, _ = newer.metadata_stream()
    if metadata is not None and _same_or_new(older, metadata, older.metadata_stream()[1]):
        numbers.append(metadata)
    _, info, _ = newer.info()
    if info is not None and _same_or_new(older, info, older.info()[1]):
        numbers.append(info)
    section = newer.newest
    if section.is_stream:
        numbers.extend(num for num, entry in section.entries.items()
                       if entry[1] == section.offset and _same_or_new(older, num, None))
    return numbers


def _same_or_new(older: Document, num: int, held: Optional[int]) -> bool:
    """Whether num is the object older holds for the same purpose, or one it lacks.
    With nothing held, whether older lacks the object."""
    return num == held or older.xref.get(num, ("f",))[0] == "f"


def _updated(base: Document, packet: Optional[bytes], info_body: Optional[bytes]) -> bytes:
    """base's content followed by one update giving it this XMP packet and this
    Info dictionary; base's content as it is when it holds both already."""
    size = base.trailer.get("Size")
    if not isinstance(size, int):
        raise Unsupported("trailer has no size")
    numbers = _ObjectNumbers(max(size, max(base.xref) + 1 if base.xref else 0))
    objects = _metadata_objects(base, packet, numbers)
    info, _, _ = base.info()
    info_ref = base.trailer.raw.get("Info") if info is not None else None
    info_object = _info_object(base, info_body, numbers)
    if info_object is not None:
        objects.append(info_object)
        info_ref = b"%d %d R" % info_object[:2]
    if not objects:
        return base.data
    return _append_update(base, objects, info_ref, numbers)


def _metadata_objects(base: Document, packet: Optional[bytes],
                      numbers: _ObjectNumbers) -> List[_Object]:
    """The metadata stream holding packet, and the catalog where its pointer
    to the stream has to change; nothing where base has the packet already."""
    existing, meta_num, meta_gen = base.metadata_stream()
    cat, cat_num, cat_gen = base.catalog()
    if packet is None:
        if "Metadata" not in cat:
            return []
        return [(cat_num, cat_gen, _dict_with(cat, {"Metadata": None}))]
    if packet == existing:
        return []
    objects = []
    rewrite_catalog = meta_num is None
    if meta_num is None:
        meta_num, meta_gen = numbers.take(), 0
    body = (b"<</Type/Metadata/Subtype/XML/Length %d>>\nstream\n" % len(packet)
            + packet + b"\nendstream")
    objects.append((meta_num, meta_gen, body))
    if rewrite_catalog:
        objects.append((cat_num, cat_gen, _dict_with(
            cat, {"Metadata": b"%d %d R" % (meta_num, meta_gen)})))
    return objects


def _info_object(base: Document, body: Optional[bytes],
                 numbers: _ObjectNumbers) -> Optional[_Object]:
    """The Info dictionary written as body, or None where base needs no new one."""
    info, info_num, info_gen = base.info()
    if body is None or body == _info_body(info):
        return None
    if info is None:
        if body == _dict_with(PdfDict(), {}):
            return None
        info_num, info_gen = numbers.take(), 0
    return info_num, info_gen, body


def _append_update(base: Document, objects: List[_Object], info_ref: Optional[bytes],
                   numbers: _ObjectNumbers) -> bytes:
    """base's content, then the objects, a cross-reference section of base's
    own kind listing them, and a trailer."""
    out = bytearray(base.data)
    if not out.endswith((b"\n", b"\r")):
        out += b"\n"
    offsets: Dict[int, Tuple[int, int]] = {}
    for num, gen, body in objects:
        offsets[num] = (len(out), gen)
        out += b"%d %d obj\n" % (num, gen) + body + b"\nendobj\n"

    trailer_items = [b"/Root " + base.trailer.raw["Root"]]
    if info_ref is not None:
        trailer_items.append(b"/Info " + info_ref)
    if "ID" in base.trailer.raw:
        trailer_items.append(b"/ID " + base.trailer.raw["ID"])
    trailer_items.append(b"/Prev %d" % base.startxref)

    xref_offset = len(out)
    if base.uses_xref_stream:
        out += _xref_stream(offsets, b"".join(trailer_items), xref_offset, numbers)
    else:
        out += _xref_table(offsets, b"".join(trailer_items), numbers)
    out += b"startxref\n%d\n%%%%EOF\n" % xref_offset
    return bytes(out)


def _xref_stream(offsets: Dict[int, Tuple[int, int]], trailer_items: bytes,
                 xref_offset: int, numbers: _ObjectNumbers) -> bytes:
    """A cross-reference stream at xref_offset listing the objects and itself."""
    offsets = dict(offsets)
    xref_num = numbers.take()
    offsets[xref_num] = (xref_offset, 0)
    width = 4 if xref_offset < 2 ** 32 else 8
    nums = sorted(offsets)
    rows = b"".join(b"\x01" + offsets[n][0].to_bytes(width, "big")
                    + offsets[n][1].to_bytes(2, "big") for n in nums)
    index = b" ".join(b"%d %d" % (first, count) for first, count in _runs(nums))
    return (b"%d 0 obj\n<</Type/XRef/Size %d/W[1 %d 2]/Index[%s]" % (xref_num, numbers.size, width, index)
            + trailer_items + b"/Length %d>>\nstream\n" % len(rows)
            + rows + b"\nendstream\nendobj\n")


def _xref_table(offsets: Dict[int, Tuple[int, int]], trailer_items: bytes,
                numbers: _ObjectNumbers) -> bytes:
    """A classic cross-reference table listing the objects, and its trailer."""
    out = bytearray(b"xref\n")
    for first, count in _runs(sorted(offsets)):
        out += b"%d %d\n" % (first, count)
        for n in range(first, first + count):
            out += b"%010d %05d n \n" % offsets[n]
    out += b"trailer\n<</Size %d" % numbers.size + trailer_items + b">>\n"
    return bytes(out)


def _dict_with(d: PdfDict, changes: Dict[str, Optional[bytes]]) -> bytes:
    """Serialize d from its original raw values, with some keys replaced or removed."""
    parts = [b"<<"]
    for key in d:
        if key in changes:
            continue
        parts.append(b"/" + d.raw_name[key] + b" " + d.raw[key])
    for key, raw in changes.items():
        if raw is not None:
            parts.append(b"/" + key.encode("ascii") + b" " + raw)
    parts.append(b">>")
    return b"".join(parts)


def _runs(nums: List[int]) -> List[Tuple[int, int]]:
    runs: List[Tuple[int, int]] = []
    for n in nums:
        if runs and runs[-1][0] + runs[-1][1] == n:
            runs[-1] = (runs[-1][0], runs[-1][1] + 1)
        else:
            runs.append((n, 1))
    return runs
