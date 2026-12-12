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

"""SVG: the XMP packet lives in the <metadata> element of the outer <svg>.

The file is edited as text, never parsed and written out again, so the
drawing stays byte for byte: the packet is put in the <metadata> child of the
outer <svg> element, and a <metadata> element is added as its first child
when it has none.  Whatever else that element holds (the RDF that Inkscape
writes, for one) is left alone, and so are <title> and <desc>.

The encoding, byte-order mark and line endings of the file are kept.

Software that saves the file again may move the packet's namespace
declarations up to the elements around it, as Inkscape does.  The packet is
then read with the declarations of those elements, and written back whole.
"""
from __future__ import annotations

import codecs
import re
import xml.etree.ElementTree as ET
from typing import Match, Optional, Tuple

from ..model import Metadata, ImprintError
from ..registry import Handler, register
from .. import xmp

SVG_ROOT = "{http://www.w3.org/2000/svg}svg"
_BOMS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"),
         (codecs.BOM_UTF16_BE, "utf-16-be"))
_DECLARED = re.compile(br"^<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']")
# Everything in an XML document that starts with '<'.  A tag has a name; a
# comment, CDATA section, processing instruction or DOCTYPE has none.
_TOKEN = re.compile(
    r"<!--.*?-->"
    r"|<!\[CDATA\[.*?\]\]>"
    r"|<\?.*?\?>"
    r"|<!DOCTYPE[^\[>]*(?:\[.*?\]\s*)?>"
    r"|<(?P<close>/)?(?P<name>[^\s/>]+)(?:[^>\"']|\"[^\"]*\"|'[^']*')*?(?P<empty>/)?>",
    re.DOTALL)
_PACKET_BEGIN, _PACKET_END = "<?xpacket begin", "<?xpacket end"
_DECLARATION = re.compile(r"\sxmlns:([^\s=]+)\s*=\s*(?:\"[^\"]*\"|'[^']*')")
_PACKET_ROOT = re.compile(r"<(?:[^\s/>:]+:)?xmpmeta(?=[\s/>])")
_PREFIXED = re.compile(r"[<\s/]([A-Za-z_][\w.\-]*):")
UNREADABLE = "SVG holds XMP that cannot be read"

Span = Tuple[int, int]


def _split(name: str) -> Tuple[str, str]:
    """A tag name as (prefix with its colon, local name)."""
    prefix, colon, local = name.rpartition(":")
    return prefix + colon, local


class _Scan:
    """Where the outer element's <metadata> child and its XMP packet are in
    the text of an SVG file, found by going through its tags in order."""

    def __init__(self) -> None:
        self.depth = 0                           # elements open at this point
        self.prefix = ""                         # of the outer element, with its colon
        self.root_open: Span = (0, 0)            # the outer start tag
        self.metadata_open: Optional[Span] = None    # the start (or empty) tag
        self.metadata_close: Optional[Span] = None   # the end tag; None for an empty tag
        self.packet_start: Optional[int] = None
        self.packet_end: Optional[int] = None
        self.bare = False                        # a packet without its <?xpacket?> wrapper
        self.done = False

    @property
    def in_metadata(self) -> bool:
        return self.metadata_open is not None and self.metadata_close is None

    @property
    def packet(self) -> Optional[Span]:
        if self.packet_start is None:
            return None
        if self.packet_end is None:
            raise ImprintError(UNREADABLE)
        return self.packet_start, self.packet_end

    def feed(self, token: Match) -> None:
        """Take the next token of the document."""
        if token.group("name") is None:
            self._instruction(token)
        elif token.group("close"):
            self._closed(token)
        else:
            self._opened(token)

    def _instruction(self, token: Match) -> None:
        if not self.in_metadata or self.depth != 2 or self.bare:
            return
        if token.group().startswith(_PACKET_BEGIN) and self.packet_start is None:
            self.packet_start = token.start()
        elif token.group().startswith(_PACKET_END) and self.packet_end is None:
            self.packet_end = token.end()

    def _opened(self, token: Match) -> None:
        prefix, local = _split(token.group("name"))
        empty = bool(token.group("empty"))
        if self.depth == 0:
            self._root(token, prefix, empty)
        elif self.depth == 1 and local == "metadata" and prefix == self.prefix:
            self.metadata_open = token.span()
            self.done = empty
        elif (self.depth == 2 and self.in_metadata and local == "xmpmeta"
              and self.packet_start is None):
            self.packet_start, self.bare = token.start(), True
            self.packet_end = token.end() if empty else None
        if not empty:
            self.depth += 1

    def _root(self, token: Match, prefix: str, empty: bool) -> None:
        if empty:
            raise ImprintError("SVG is empty")
        self.prefix, self.root_open = prefix, token.span()

    @property
    def after_root(self) -> int:
        """Just after the outer start tag."""
        return self.root_open[1]

    def _closed(self, token: Match) -> None:
        self.depth -= 1
        if self.depth == 2 and self.bare and self.packet_end is None:
            self.packet_end = token.end()
        elif self.depth == 1 and self.in_metadata:
            self.metadata_close = token.span()
            self.done = True
        elif self.depth == 0:
            self.done = True


def _scan(text: str) -> _Scan:
    """Find the <metadata> element and the packet in an SVG's text."""
    scan = _Scan()
    for token in _TOKEN.finditer(text):
        scan.feed(token)
        if scan.done:
            break
    return scan


def _check(data: bytes) -> None:
    """Raise unless data is well-formed XML whose outer element is SVG's <svg>."""
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as exc:
        # LookupError and ValueError: an encoding the parser does not know or take.
        raise ImprintError("SVG is not well-formed XML (%s)" % exc)
    if root.tag != SVG_ROOT:
        raise ImprintError("not an SVG file")


def _encoding(data: bytes) -> Tuple[bytes, str]:
    """The byte-order mark and encoding of an XML file: as its mark says,
    else as its XML declaration says, else UTF-8."""
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            return bom, encoding
    declared = _DECLARED.match(data)
    return b"", declared.group(1).decode("ascii") if declared else "utf-8"


def _text(data: bytes) -> Tuple[bytes, str, str]:
    """An SVG file as (byte-order mark, encoding, text)."""
    _check(data)
    bom, encoding = _encoding(data)
    try:
        return bom, encoding, data[len(bom):].decode(encoding)
    except (LookupError, UnicodeDecodeError):
        raise ImprintError("SVG is not in the encoding it declares")


def _with_outer_declarations(packet: str, tags: str) -> str:
    """The packet with the namespace declarations of the start tags around
    it that it relies on: of the prefixes it uses and does not declare."""
    root = _PACKET_ROOT.search(packet)
    if root is None:
        return packet
    declared = {found.group(1) for found in _DECLARATION.finditer(packet)}
    needed = set(_PREFIXED.findall(packet)) - declared
    # The nearer tag comes later in tags, and its declaration is the one in force.
    missing = {found.group(1): found.group() for found in _DECLARATION.finditer(tags)
               if found.group(1) in needed}
    return packet[:root.end()] + "".join(missing.values()) + packet[root.end():]


def _packet_bytes(text: str, scan: _Scan) -> Optional[bytes]:
    """The packet in the text, able to stand on its own, or None."""
    span = scan.packet
    if span is None:
        return None
    tags = text[slice(*scan.root_open)] + text[slice(*scan.metadata_open)]
    return _with_outer_declarations(text[span[0]:span[1]], tags).encode("utf-8")


def _new_element(prefix: str, packet: str, newline: str) -> str:
    """The <metadata> element given to a file that has none, with the line
    break that goes before it."""
    return "%s<%smetadata>%s%s%s</%smetadata>" % (newline, prefix, newline, packet,
                                                 newline, prefix)


def _with_packet(text: str, scan: _Scan, packet: str, newline: str) -> str:
    """The text with packet in the <metadata> element, in place of the one there."""
    span = scan.packet
    if span is not None:
        return text[:span[0]] + packet + text[span[1]:]
    if scan.metadata_open is None:
        at = scan.after_root
        return text[:at] + _new_element(scan.prefix, packet, newline) + text[at:]
    start, end = scan.metadata_open
    if scan.metadata_close is not None:
        return text[:end] + packet + text[end:]
    opened = text[start:end - 2].rstrip() + ">"
    return text[:start] + opened + packet + "</%smetadata>" % scan.prefix + text[end:]


def _without_packet(text: str, scan: _Scan, newline: str) -> str:
    """The text without its packet, and without the <metadata> element when
    that is as _new_element made it."""
    start, end = scan.packet
    opened, closed = scan.metadata_open, scan.metadata_close
    if closed is not None:
        element = newline + text[opened[0]:closed[1]]
        whole = opened[0] - len(newline)
        if (whole == scan.after_root and text[whole:closed[1]] == element
                and element == _new_element(scan.prefix, text[start:end], newline)):
            return text[:whole] + text[closed[1]:]
    return text[:start] + text[end:]


@register
class SvgHandler(Handler):
    name = "svg"
    description = "SVG image"
    extensions = (".svg",)
    storage = "XMP packet in the <metadata> element"
    binary = False

    def read_bytes(self, data: bytes) -> Metadata:
        _, _, text = _text(data)
        return xmp.read_packet(_packet_bytes(text, _scan(text)))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        bom, encoding, text = _text(data)
        scan = _scan(text)
        packet = xmp.update_packet(_packet_bytes(text, scan), md)
        if packet is None and scan.packet is None:
            return data
        newline = "\r\n" if "\r\n" in text else "\n"
        if packet is None:
            new = _without_packet(text, scan, newline)
        else:
            new = _with_packet(text, scan, packet.decode("utf-8").replace("\n", newline),
                               newline)
        try:
            return bom + new.encode(encoding)
        except UnicodeEncodeError:
            raise ImprintError("SVG's encoding (%s) cannot hold this metadata" % encoding)
