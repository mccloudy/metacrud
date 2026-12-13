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

"""Text formats: plain text, CSV, source code, Markdown, HTML, CSS.

These formats have no hidden slot, so the metadata is a visible block written
in the format's own comment syntax.  Line-comment style:

    # ---metacrud 1.0---
    # @prefix dc = http://purl.org/dc/elements/1.1/
    # dc:title = Station 12 weather observations
    # column[air_temp].qudt:hasUnit = unit:DEG_C
    # ---end---

Block-comment style (Markdown, HTML, CSS, OCaml):

    <!-- ---metacrud 1.0---
    dc:title = Design notes
    ---end--- -->

XML and XHTML, where a comment may not hold the "--" of the marker lines,
so the block is a processing instruction:

    <?metacrud ---metacrud 1.0---
    dc:title = Design notes
    ---end--- ?>

Continued-comment style (reStructuredText), where a comment is a marker and
the indented lines under it:

    .. ---metacrud 1.0---
       dc:title = Design notes
       ---end---

The block goes at the top of the file, below anything that must stay first
(a #! line, a Python coding line, <?php, <!DOCTYPE>, Markdown front matter...).
Everything else in the file is kept byte for byte.

A format that has fields of its own for some keys (the title and 'meta'
elements of an HTML page, the front matter of a Markdown file, the keyword
lines of an Org file) keeps those keys there and not in the block; see
`textfields`.

Adding a language is one row in LINE_FAMILIES, BLOCK_FAMILIES or
CONTINUED_FAMILIES below.
"""
from __future__ import annotations

import codecs
import re
from typing import Dict, List, Match, Optional, Tuple
from xml.parsers import expat

from ..model import (
    BLOCK_START, BLOCK_START_PATTERN, FM_PREFIX, FORMER_NAME, Metadata, MetacrudError,
    prefixes_beside_native,
)
from ..registry import Handler, register, register_handler
from .encoding import bom_encoding, xml_encoding
from .textfields import (
    MUST_KEEP, AsciiDocFields, Fields, FrontMatterFields, HtmlFields, OrgFields, RstFields, merged,
)

_START_RE = re.compile(r"^%s\s*$" % BLOCK_START_PATTERN)
_END = "---end---"
_CODING_RE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
_MAX_SCAN = 4000  # lines examined when looking for front matter or an existing block


class _Line:
    __slots__ = ("text", "start", "end", "eol")

    def __init__(self, text: str, start: int, end: int, eol: bytes):
        self.text, self.start, self.end, self.eol = text, start, end, eol


def _iter_lines(rest: bytes, enc: str, limit: int) -> List[_Line]:
    """Split the first `limit` lines of rest, keeping byte offsets."""
    nl = "\n".encode(enc)
    cr = "\r".encode(enc)
    step = len(nl)
    out: List[_Line] = []
    pos = 0
    while pos < len(rest) and len(out) < limit:
        i = pos
        while True:
            j = rest.find(nl, i)
            if j < 0 or (j - pos) % step == 0:
                break
            i = j + 1
        if j < 0:
            raw, end, eol = rest[pos:], len(rest), b""
        else:
            raw, end, eol = rest[pos:j], j + step, nl
            if raw.endswith(cr) and (len(raw) - len(cr)) % step == 0:
                raw, eol = raw[:-len(cr)], cr + nl
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        out.append(_Line(text, pos, end, eol))
        pos = end
    return out


def _decode_start(raw: bytes, enc: str) -> str:
    """Decode the start of a file's text; a character cut off at the end is left out."""
    try:
        return codecs.getincrementaldecoder(enc)().decode(raw)
    except UnicodeDecodeError:
        return raw.decode("latin-1")


class _Located:
    """Where the block is (or would go) in a file."""
    def __init__(self):
        self.bom = b""
        self.enc = "utf-8"
        self.rest = b""
        self.newline = "\n"
        self.insert_at = 0                 # byte offset in rest for a new block
        self.block: Optional[Tuple[int, int]] = None   # byte span of an existing block
        self.lines: Optional[List[str]] = None         # its key = value lines


def _strip_marker(text: str, marker: str) -> Optional[str]:
    """A comment line without its marker, or None when it does not have it."""
    if text.startswith(marker):
        return text[len(marker):]
    if text == marker.rstrip():
        return ""
    return None


class _BlockSyntax:
    """A block-comment form: how the comment opens and closes, and the
    characters that end it, which a value must not hold."""

    def __init__(self, pair: Tuple[str, str], terminator: Optional[str] = None) -> None:
        self.opener, self.closer = pair
        self.terminator = terminator or self.closer.strip()
        self._escaped = self.terminator[:-1] + "\\x%02x" % ord(self.terminator[-1])
        self._end = re.compile(r"^%s\s*%s\s*$" % (re.escape(_END), re.escape(self.closer.strip())))
        # A backslash in a value is written as two, which are stepped over
        # together: the second is never the start of an escaped terminator.
        self._written = re.compile(r"\\\\|" + re.escape(self._escaped))

    def starts(self, text: str) -> bool:
        """Whether a line is the first of a block in this form."""
        opener = self.opener.strip()
        return text.startswith(opener) and bool(_START_RE.match(text[len(opener):].strip()))

    def ends(self, text: str) -> bool:
        """Whether a line is the last of a block in this form."""
        return bool(self._end.match(text))

    def protect(self, line: str) -> str:
        """Keep a value from closing the comment early."""
        return line.replace(self.terminator, self._escaped)

    def unprotect(self, line: str) -> str:
        return self._written.sub(self._restored, line)

    def _restored(self, found: Match) -> str:
        return self.terminator if found.group() == self._escaped else found.group()


def _block_lines(lines: List[_Line], k: int,
                 syntax: _BlockSyntax) -> Tuple[Optional[int], List[str]]:
    """The block comment that starts at line k: its last line (None when it
    has no end) and its key = value lines."""
    body: List[str] = []
    for m in range(k + 1, len(lines)):
        if syntax.ends(lines[m].text):
            return m, body
        body.append(syntax.unprotect(lines[m].text))
    return None, body


def _comment_lines(lines: List[_Line], k: int, marker: str) -> Tuple[Optional[int], List[str]]:
    """The block of comment lines that starts at line k: its last line (None
    when it has no end) and its key = value lines."""
    body: List[str] = []
    for m in range(k + 1, len(lines)):
        inner = _strip_marker(lines[m].text, marker)
        if inner is None:
            break
        if inner.strip() == _END:
            return m, body
        body.append(inner)
    return None, body


def _drawer_lines(lines: List[_Line]) -> int:
    """How many lines the property drawer of a whole Org file takes, with
    the comment lines Org allows above it; 0 when the file has none.  Org
    takes the drawer for the file's own only when nothing but comments is
    above it, not even an empty line."""
    first = 0
    while _strip_marker(_line_text(lines, first), "# ") is not None:
        first += 1
    if _line_text(lines, first).strip().upper() != ":PROPERTIES:":
        return 0
    for k in range(first + 1, len(lines)):
        if lines[k].text.strip().upper() == ":END:":
            return k + 1
    return 0


def _line_text(lines: List[_Line], k: int) -> str:
    """The text of line k, or '' when the file has no such line."""
    return lines[k].text if k < len(lines) else ""


class CommentBlockHandler(Handler):
    """Shared implementation; subclasses choose the comment syntax and placement rules."""

    binary = False
    comment = "# "                          # line-comment marker (line style)
    continuation: Optional[str] = None      # marker of the lines after the first, if another
    block: Optional[Tuple[str, str]] = None  # (open, close) for block style
    terminator: Optional[str] = None        # what ends a block comment, if not all of close
    # ((open, close), terminator) of each form earlier versions wrote, still read
    former: Tuple[Tuple[Tuple[str, str], Optional[str]], ...] = ()
    preamble: Tuple[str, ...] = ()          # things that must stay above the block
    search_lines = 1                        # how far down an existing block may sit
    blank_after = False                     # keep one empty line under the block
    filenames: Tuple[str, ...] = ()
    fields: Optional[Fields] = None         # the format's own fields for some keys

    # -- placement ----------------------------------------------------------
    def _preamble_lines(self, lines: List[_Line]) -> int:
        """Number of leading lines that must stay above the block."""
        i = 0
        for rule in self.preamble:
            if rule == "shebang":
                if i == 0 and _line_text(lines, 0).startswith("#!") and not _line_text(lines, 0).startswith("#!["):
                    i = 1
            elif rule == "coding":
                if i < 2 and _CODING_RE.match(_line_text(lines, i)):
                    i += 1
            elif rule == "hashlang":
                if _line_text(lines, i).startswith("#lang"):
                    i += 1
            elif rule == "php":
                if _line_text(lines, i).strip() == "<?php":
                    i += 1
                else:
                    raise MetacrudError(
                        "this PHP file does not begin with a '<?php' line of its own, "
                        "so there is no safe place for a comment block")
            elif rule == "xmldecl":
                if _line_text(lines, i).startswith("<?xml") and "?>" in _line_text(lines, i):
                    i += 1
            elif rule == "doctype":
                if _line_text(lines, i).lstrip().lower().startswith("<!doctype") and ">" in _line_text(lines, i):
                    i += 1
            elif rule == "charset":
                if _line_text(lines, i).startswith("@charset"):
                    i += 1
            elif rule == "drawer":
                i = max(i, _drawer_lines(lines))
            elif rule == "frontmatter":
                fence = _line_text(lines, 0).rstrip()
                if i == 0 and fence in ("---", "+++"):
                    closers = (fence, "...") if fence == "---" else (fence,)
                    for k in range(1, len(lines)):
                        if lines[k].text.rstrip() in closers:
                            i = k + 1
                            break
        return i

    # -- block syntax -------------------------------------------------------
    def _inner_marker(self) -> str:
        """The marker of the block's lines after its first."""
        return self.comment if self.continuation is None else self.continuation

    def _syntax(self) -> "_BlockSyntax":
        """The block-comment form a block is written in."""
        return _BlockSyntax(self.block, self.terminator)

    def _syntaxes(self) -> List["_BlockSyntax"]:
        """The block-comment forms a block may be found in: the one written
        now, then those earlier versions wrote."""
        return [self._syntax()] + [_BlockSyntax(pair, end) for pair, end in self.former]

    def _encoding(self, data: bytes) -> Tuple[bytes, str]:
        """The byte-order mark and encoding of a file."""
        return bom_encoding(data)

    def _block_at(self, lines: List[_Line], k: int) -> Optional[Tuple[Optional[int], List[str]]]:
        """The block that starts at line k as (its last line or None when it
        has no end, its key = value lines); None when no block starts there."""
        if not self.block:
            start = _strip_marker(lines[k].text, self.comment)
            if start is None or not _START_RE.match(start):
                return None
            return _comment_lines(lines, k, self._inner_marker())
        for syntax in self._syntaxes():
            if syntax.starts(lines[k].text):
                return _block_lines(lines, k, syntax)
        return None

    # -- locate -------------------------------------------------------------
    def _locate(self, data: bytes) -> _Located:
        loc = _Located()
        loc.bom, loc.enc = self._encoding(data)
        loc.rest = data[len(loc.bom):]
        lines = _iter_lines(loc.rest, loc.enc, _MAX_SCAN)
        crlf = sum(1 for ln in lines[:200] if len(ln.eol) > len("\n".encode(loc.enc)))
        loc.newline = "\r\n" if lines and crlf * 2 > min(len(lines), 200) else "\n"
        first = self._preamble_lines(lines)
        loc.insert_at = lines[first - 1].end if first else 0

        last = min(len(lines), first + self.search_lines)
        for k in range(first, last):
            found = self._block_at(lines, k)
            if found is None:
                continue
            end_k, body = found
            if end_k is None:
                raise MetacrudError("the metadata block in this file has no '%s' line" % _END)
            stop = lines[end_k].end
            if self.blank_after and end_k + 1 < len(lines) and lines[end_k + 1].text == "":
                stop = lines[end_k + 1].end
            loc.block = (lines[k].start, stop)
            loc.lines = body
            break
        return loc

    # -- the format's own fields ---------------------------------------------
    def _field_text(self, data: bytes) -> Optional[Tuple[bytes, str, str]]:
        """The byte-order mark, encoding and text of a file whose format
        has fields of its own; None when it has none or the file cannot be
        read as text."""
        if self.fields is None:
            return None
        bom, enc = self._encoding(data)
        try:
            return bom, enc, data[len(bom):].decode(enc)
        except UnicodeDecodeError:
            return None

    def _with_fields(self, data: bytes, md: Metadata) -> Tuple[bytes, Metadata]:
        """The file with its own fields holding what of md they can, and
        what is left of md for the block."""
        found = self._field_text(data)
        if found is None:
            return data, md
        bom, enc, text = found
        newline = "\r\n" if "\r\n" in text else "\n"
        new, kept = self.fields.apply(text, md, newline)
        rest = md.copy()
        rest.entries = [entry for entry in md.entries
                        if entry.scope is not None or entry.key not in kept]
        rest.prefixes = prefixes_beside_native(md, rest.entries, self.fields.prefixes)
        if new == text:
            return data, rest
        try:
            return bom + new.encode(enc), rest
        except UnicodeEncodeError:
            raise MetacrudError("the file's encoding (%s) cannot hold this metadata" % enc)

    def objections(self, data: bytes, md: Metadata) -> List[str]:
        found = self._field_text(data)
        if found is None:
            return []
        held = self.fields.read(found[2])
        return [MUST_KEEP % (self.fields.what, key) for key in self.fields.required
                if key in held and not md.get(key)]

    # -- Handler API --------------------------------------------------------
    def read_bytes(self, data: bytes) -> Metadata:
        try:
            loc = self._locate(data)
        except MetacrudError:
            if "php" in self.preamble:
                return Metadata()
            raise
        block = Metadata.from_lines(loc.lines) if loc.lines is not None else Metadata()
        found = self._field_text(data)
        return block if found is None else merged(block, self.fields.read(found[2]))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        data, md = self._with_fields(data, md)
        loc = self._locate(data)
        if loc.block:
            head, tail = loc.rest[:loc.block[0]], loc.rest[loc.block[1]:]
        else:
            head, tail = loc.rest[:loc.insert_at], loc.rest[loc.insert_at:]
        if md.is_empty():
            return loc.bom + head + tail
        nl = loc.newline
        start = BLOCK_START
        if self.block:
            syntax = self._syntax()
            out = [syntax.opener + start] + [syntax.protect(line) for line in md.lines()]
            out.append(_END + syntax.closer)
        else:
            inner = self._inner_marker()
            out = [self.comment + start] + [inner + line for line in md.lines() + [_END]]
        text = nl.join(out) + nl
        if self.blank_after:
            text += nl
        if head and not head.endswith("\n".encode(loc.enc)):
            text = nl + text
        try:
            return loc.bom + head + text.encode(loc.enc) + tail
        except UnicodeEncodeError:
            raise MetacrudError("the file's encoding (%s) cannot hold this metadata" % loc.enc)


@register
class TextHandler(CommentBlockHandler):
    name = "text"
    description = "Plain text"
    extensions = (".txt", ".text", ".log")
    storage = "comment block at the top of the file"


@register
class CsvHandler(CommentBlockHandler):
    name = "csv"
    description = "Delimited data (CSV, TSV)"
    extensions = (".csv", ".tsv", ".tab")
    storage = "comment block above the header row"

    def table_head(self, data: bytes, limit: int) -> str:
        """The start of the table itself: the text below the block, `limit` bytes at most."""
        loc = self._locate(data)
        start = loc.block[1] if loc.block else loc.insert_at
        return _decode_start(loc.rest[start:start + limit], loc.enc)


@register
class XmlHandler(CommentBlockHandler):
    """XML and XHTML.  A comment there may not hold "--", which the marker
    lines do, so the block is a processing instruction.  Every '>' in it is
    written escaped, so that software reading an XHTML file as HTML, where
    such an instruction ends at the first '>', sees it end where it does."""

    name = "xml"
    description = "XML and XHTML"
    extensions = (".xml", ".xhtml")
    storage = "<?metacrud ... ?> processing instruction at the top of the file"
    block = ("<?%s " % FM_PREFIX, " ?>")
    terminator = ">"
    former = (
        (("<?%s " % FORMER_NAME, " ?>"), ">"),  # under the tool's former name
        (("<!-- ", " -->"), None),              # as .xhtml files were written, with the HTML ones
    )
    preamble = ("xmldecl", "doctype")
    search_lines = 200
    blank_after = True
    fields = HtmlFields(xml=True)

    def _encoding(self, data: bytes) -> Tuple[bytes, str]:
        bom, encoding = xml_encoding(data)
        try:
            plain = "\n<?>".encode(encoding) == b"\n<?>"
        except LookupError:
            plain = False
        if not bom and not plain:
            raise MetacrudError("XML in the encoding %s is not supported" % encoding)
        return bom, encoding

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        new = super().write_bytes(data, md)
        if new != data:
            _require_well_formed(new)
        return new


def _require_well_formed(data: bytes) -> None:
    """Raise unless data is well-formed XML."""
    try:
        expat.ParserCreate().Parse(data, True)
    except expat.ExpatError as exc:
        raise MetacrudError("XML is not well-formed (%s)" % exc)


# name, description, comment marker, extensions, file names, preamble rules
LINE_FAMILIES = [
    ("code-hash", "Source and config files with # comments", "# ",
     ".py .pyw .pyi .pyx .pxd .sh .bash .zsh .ksh .fish .rb .rake .gemspec .pl .pm .r .jl "
     ".yaml .yml .toml .ps1 .psm1 .psd1 .tcl .mk .cmake .nim .ex .exs .awk .conf .cfg "
     ".properties .tf .tfvars .nix .gd .cr .dockerfile",
     "Makefile makefile GNUmakefile Dockerfile Containerfile Rakefile Gemfile Vagrantfile "
     "Snakefile CMakeLists.txt .gitignore .gitattributes .dockerignore .editorconfig",
     ("shebang", "coding")),
    ("code-slash", "Source files with // comments", "// ",
     ".c .h .cc .cpp .cxx .hpp .hh .hxx .cs .java .js .mjs .cjs .jsx .ts .tsx .go .rs .swift "
     ".kt .kts .scala .sc .dart .groovy .gradle .v .sv .svh .zig .proto .glsl .vert .frag "
     ".hlsl .cu .cuh .mm .fs .fsx .fsi .pas .d .scss .less .sass .jsonc .json5 .qml .sol "
     ".vala .hx",
     "", ("shebang",)),
    ("code-php", "PHP", "// ", ".php", "", ("shebang", "php")),
    ("code-dash", "Source files with -- comments", "-- ",
     ".sql .lua .hs .adb .ads .vhd .vhdl .elm .applescript", "", ("shebang",)),
    ("code-semi", "Lisp-family source", ";; ",
     ".lisp .lsp .cl .el .scm .ss .rkt .clj .cljs .cljc .edn", "", ("shebang", "hashlang")),
    ("code-ini", "INI files", "; ", ".ini", "", ()),
    ("code-percent", "TeX and Erlang", "% ", ".tex .sty .erl .hrl", "", ("shebang",)),
    ("code-quote", "Visual Basic", "' ", ".vb .vbs .bas", "", ()),
    ("code-rem", "Windows batch files", "@REM ", ".bat .cmd", "", ()),
    ("code-bang", "Fortran (free form)", "! ", ".f90 .f95 .f03 .f08", "", ()),
    ("asciidoc", "AsciiDoc", "// ", ".adoc .asciidoc", "", ()),
    ("org", "Org", "# ", ".org", "", ("drawer",)),
]

# name, description, (open, close), what ends the comment when that is not
# all of close, extensions, preamble rules
BLOCK_FAMILIES = [
    ("markdown", "Markdown", ("<!-- ", " -->"), None, ".md .markdown", ("frontmatter",)),
    ("html", "HTML and HTML-based components", ("<!-- ", " -->"), None,
     ".html .htm .vue .svelte", ("frontmatter", "xmldecl", "doctype")),
    ("css", "CSS", ("/* ", " */"), None, ".css", ("charset",)),
    ("code-ml", "OCaml and Standard ML", ("(* ", " *)"), None, ".ml .mli .sml", ()),
    # A comment in MDX is a JavaScript comment in braces.
    ("mdx", "MDX", ("{/* ", " */}"), "*/", ".mdx", ("frontmatter",)),
]

# name, description, marker of the first line, marker of the lines under
# it, extensions, preamble rules
CONTINUED_FAMILIES = [
    ("rst", "reStructuredText", ".. ", "   ", ".rst .rest", ()),
]


# The fields a family's format has of its own, by the family's name.
FAMILY_FIELDS: Dict[str, Fields] = {
    "html": HtmlFields(), "markdown": FrontMatterFields(), "mdx": FrontMatterFields(),
    "org": OrgFields(), "asciidoc": AsciiDocFields(), "rst": RstFields(),
}


class CommentStyleHandler(CommentBlockHandler):
    """The handler of one comment style: a row of LINE_FAMILIES or BLOCK_FAMILIES."""

    search_lines = 200
    blank_after = True

    def __init__(self, name: str, description: str, extensions: str, preamble: Tuple[str, ...],
                 comment: str = "", block: Optional[Tuple[str, str]] = None,
                 filenames: str = "", continuation: Optional[str] = None,
                 terminator: Optional[str] = None) -> None:
        self.name = name
        self.fields = FAMILY_FIELDS.get(name)
        self.description = description
        self.extensions = tuple(extensions.split())
        self.filenames = tuple(filenames.split())
        self.preamble = preamble
        if block:
            self.block = block
            self.terminator = terminator
            self.storage = ("%s ... %s comment block at the top of the file"
                            % (block[0].strip(), block[1].strip()))
        else:
            self.comment = comment
            self.continuation = continuation
            self.storage = "'%s' comment block at the top of the file" % comment.strip()


def _register_families() -> None:
    """Register a handler for each comment style in the two tables."""
    for name, description, marker, extensions, filenames, preamble in LINE_FAMILIES:
        register_handler(CommentStyleHandler(name, description, extensions, preamble,
                                             comment=marker, filenames=filenames))
    for name, description, pair, terminator, extensions, preamble in BLOCK_FAMILIES:
        register_handler(CommentStyleHandler(name, description, extensions, preamble,
                                             block=pair, terminator=terminator))
    for name, description, marker, under, extensions, preamble in CONTINUED_FAMILIES:
        register_handler(CommentStyleHandler(name, description, extensions, preamble,
                                             comment=marker, continuation=under))


_register_families()
