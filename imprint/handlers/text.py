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

    # ---imprint 1.0---
    # @prefix dc = http://purl.org/dc/elements/1.1/
    # dc:title = Station 12 weather observations
    # column[air_temp].qudt:hasUnit = unit:DEG_C
    # ---end---

Block-comment style (Markdown, HTML, CSS, OCaml):

    <!-- ---imprint 1.0---
    dc:title = Design notes
    ---end--- -->

Continued-comment style (reStructuredText), where a comment is a marker and
the indented lines under it:

    .. ---imprint 1.0---
       dc:title = Design notes
       ---end---

The block goes at the top of the file, below anything that must stay first
(a #! line, a Python coding line, <?php, <!DOCTYPE>, Markdown front matter...).
Everything else in the file is kept byte for byte.

Adding a language is one row in LINE_FAMILIES, BLOCK_FAMILIES or
CONTINUED_FAMILIES below.
"""
from __future__ import annotations

import codecs
import re
from typing import Dict, List, Optional, Tuple

from ..model import Metadata, ImprintError, LEGACY_NAME
from ..registry import Handler, register, register_handler

BLOCK_VERSION = "1.0"
_START_RE = re.compile(r"^---(?:imprint|%s) [0-9][0-9.]*---\s*$" % LEGACY_NAME)
_END = "---end---"
_CODING_RE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
_MAX_SCAN = 4000  # lines examined when looking for front matter or an existing block


def _detect(data: bytes) -> Tuple[bytes, str]:
    """Return (bom, encoding).  UTF-8 unless a UTF-16 byte-order mark is present."""
    if data.startswith(codecs.BOM_UTF8):
        return codecs.BOM_UTF8, "utf-8"
    if data.startswith(codecs.BOM_UTF16_LE):
        return codecs.BOM_UTF16_LE, "utf-16-le"
    if data.startswith(codecs.BOM_UTF16_BE):
        return codecs.BOM_UTF16_BE, "utf-16-be"
    return b"", "utf-8"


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
    preamble: Tuple[str, ...] = ()          # things that must stay above the block
    search_lines = 1                        # how far down an existing block may sit
    blank_after = False                     # keep one empty line under the block
    filenames: Tuple[str, ...] = ()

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
                    raise ImprintError(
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
    def _is_start(self, text: str) -> bool:
        if self.block:
            opener = self.block[0].strip()
            return text.startswith(opener) and bool(_START_RE.match(text[len(opener):].strip()))
        body = _strip_marker(text, self.comment)
        return body is not None and bool(_START_RE.match(body))

    def _inner_marker(self) -> str:
        """The marker of the block's lines after its first."""
        return self.comment if self.continuation is None else self.continuation

    def _terminator(self) -> str:
        """The characters that end a block comment."""
        return self.terminator or self.block[1].strip()

    def _protect(self, line: str) -> str:
        """Keep a value from closing the block comment early."""
        close = self._terminator()
        return line.replace(close, close[:-1] + "\\x%02x" % ord(close[-1]))

    def _unprotect(self, line: str) -> str:
        close = self._terminator()
        return line.replace(close[:-1] + "\\x%02x" % ord(close[-1]), close)

    # -- locate -------------------------------------------------------------
    def _locate(self, data: bytes) -> _Located:
        loc = _Located()
        loc.bom, loc.enc = _detect(data)
        loc.rest = data[len(loc.bom):]
        lines = _iter_lines(loc.rest, loc.enc, _MAX_SCAN)
        crlf = sum(1 for ln in lines[:200] if len(ln.eol) > len("\n".encode(loc.enc)))
        loc.newline = "\r\n" if lines and crlf * 2 > min(len(lines), 200) else "\n"
        first = self._preamble_lines(lines)
        loc.insert_at = lines[first - 1].end if first else 0

        last = min(len(lines), first + self.search_lines)
        for k in range(first, last):
            if not self._is_start(lines[k].text):
                continue
            body: List[str] = []
            end_k = None
            for m in range(k + 1, len(lines)):
                text = lines[m].text
                if self.block:
                    closer = self.block[1].strip()
                    if re.match(r"^%s\s*%s\s*$" % (re.escape(_END), re.escape(closer)), text):
                        end_k = m
                        break
                    body.append(self._unprotect(text))
                else:
                    inner = _strip_marker(text, self._inner_marker())
                    if inner is None:
                        break
                    if inner.strip() == _END:
                        end_k = m
                        break
                    body.append(inner)
            if end_k is None:
                raise ImprintError("the metadata block in this file has no '%s' line" % _END)
            stop = lines[end_k].end
            if self.blank_after and end_k + 1 < len(lines) and lines[end_k + 1].text == "":
                stop = lines[end_k + 1].end
            loc.block = (lines[k].start, stop)
            loc.lines = body
            break
        return loc

    # -- Handler API --------------------------------------------------------
    def read_bytes(self, data: bytes) -> Metadata:
        try:
            loc = self._locate(data)
        except ImprintError:
            if "php" in self.preamble:
                return Metadata()
            raise
        return Metadata.from_lines(loc.lines) if loc.lines is not None else Metadata()

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        loc = self._locate(data)
        if loc.block:
            head, tail = loc.rest[:loc.block[0]], loc.rest[loc.block[1]:]
        else:
            head, tail = loc.rest[:loc.insert_at], loc.rest[loc.insert_at:]
        if md.is_empty():
            return loc.bom + head + tail
        nl = loc.newline
        start = "---imprint %s---" % BLOCK_VERSION
        if self.block:
            opener, closer = self.block
            out = [opener + start] + [self._protect(line) for line in md.lines()]
            out.append(_END + closer)
        else:
            inner = self._inner_marker()
            out = [self.comment + start] + [inner + line for line in md.lines() + [_END]]
        text = nl.join(out) + nl
        if self.blank_after:
            text += nl
        if head and not head.endswith("\n".encode(loc.enc)):
            text = nl + text
        return loc.bom + head + text.encode(loc.enc) + tail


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
     ".html .htm .xhtml .vue .svelte", ("frontmatter", "xmldecl", "doctype")),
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


class CommentStyleHandler(CommentBlockHandler):
    """The handler of one comment style: a row of LINE_FAMILIES or BLOCK_FAMILIES."""

    search_lines = 200
    blank_after = True

    def __init__(self, name: str, description: str, extensions: str, preamble: Tuple[str, ...],
                 comment: str = "", block: Optional[Tuple[str, str]] = None,
                 filenames: str = "", continuation: Optional[str] = None,
                 terminator: Optional[str] = None) -> None:
        self.name = name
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
