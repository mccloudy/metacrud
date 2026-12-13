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

"""Fields a text format has of its own for what metacrud calls keys.

An HTML page has a title element and 'meta' elements; other formats have
their own.  Where a format has such a field for a key, the key is kept
there and not in the comment block, so there is one copy and other
software sees it.  A Fields object knows one format:

    read(text)                the values its fields hold, by key
    apply(text, md, newline)  the text with the fields holding md's
                              values, and the keys now kept there
    required                  keys a file that has them must keep

A field is used only for values it holds exactly; a key whose values it
cannot hold stays in the block and the field goes.  A field in a shape
not understood is not shown, and stays unless its key is given a value.
The text is spliced, never serialized again.

HTML and XHTML (HtmlFields), inside the 'head' element the page has:

    dc:title        <title>
    dc:creator      <meta name="author">, one for each
    dc:description  <meta name="description">
    dc:subject      <meta name="keywords">, parted by commas

A page with no 'head' start tag has no fields: everything is in the block.

Markdown and MDX (FrontMatterFields), in the front matter a file begins
with, YAML between '---' lines or TOML between '+++' lines:

    dc:title        title
    dc:creator      author, else authors
    dc:description  description
    dc:subject      keywords, else tags
    dc:date         date

Front matter is never created, and only its simplest shapes are read: a
value on the key's own line (plain or quoted), a list in brackets on that
line, and in YAML a list of '- ' lines under the key.  A key whose value
is in any other shape is left alone and the entry stays in the block.

Org, AsciiDoc and reStructuredText keep a field on a line of its own
(LineFields).  Each holds one line of text; several subjects are parted
by commas, several creators as the format parts them.

    Org (before the first heading; a new line is added)
        dc:title  #+TITLE:    dc:creator  #+AUTHOR:    dc:date  #+DATE:
        dc:description  #+DESCRIPTION:    dc:subject  #+KEYWORDS:

    AsciiDoc (in the header a document title begins; the title is
    never created, the other lines are added to a header)
        dc:title  = Title     dc:creator  the author line under it
        dc:description  :description:    dc:subject  :keywords:
        dc:date  :revdate:

    reStructuredText (the document title, and the field list right
    under it; nothing is ever added but to a field list that is there)
        dc:title  the title and its underline
        dc:creator  :Author: or :Authors:    dc:date  :Date:
"""
from __future__ import annotations

import html
import json
import re
from typing import Dict, List, NamedTuple, Optional, Tuple, Union

from ..model import Entry, Metadata, SINGLE_VALUED
from .nativetags import Tags, clean

MUST_KEEP = "%s must keep %s"


class Element(NamedTuple):
    """A field's element in the text: where it is, and where its value is."""
    start: int
    end: int
    value_start: int
    value_end: int
    quoted: bool = True


class Fields:
    """The fields of one format.  A subclass names the keys' prefixes,
    what messages call a file of the format, and the keys such a file
    must keep, and reads and writes the fields."""

    prefixes: Tuple[str, ...] = ("dc",)
    what = ""
    required: Tuple[str, ...] = ()

    def read(self, text: str) -> Tags:
        """The values the text's own fields hold, by key."""
        raise NotImplementedError

    def apply(self, text: str, md: Metadata, newline: str) -> Tuple[str, List[str]]:
        """The text with its fields holding md's values, new lines ended
        as newline says, and the keys now kept there."""
        raise NotImplementedError


def merged(block: Metadata, tags: Tags) -> Metadata:
    """The entries of a file: those its own fields hold, then the block's.

    A key in both is one a version before the fields were used wrote in
    the block, beside a field it did not know.  What that version stored
    still reads as it did: for a key that holds one value the block's is
    the value, and a value both have is read once.
    """
    md = Metadata()
    md.prefixes = dict(block.prefixes)
    for key, values in tags.items():
        if not (key in SINGLE_VALUED and block.get(key)):
            md.entries.extend(Entry(None, key, value) for value in values)
    for entry in block.entries:
        if entry.scope is not None or entry.value not in tags.get(entry.key, []):
            md.entries.append(entry)
    return md


def _line_start(text: str, at: int) -> int:
    """Where the element at `at` begins if its line is to go with it: at
    the line break before it when only spaces lie between, else at `at`."""
    back = at
    while back > 0 and text[back - 1] in " \t":
        back -= 1
    if back > 0 and text[back - 1] == "\n":
        back -= 1
        return back - 1 if back > 0 and text[back - 1] == "\r" else back
    return at


def _indent(text: str, at: int) -> str:
    """The spaces the line holding `at` begins with."""
    start = text.rfind("\n", 0, at) + 1
    return re.match(r"[ \t]*", text[start:at]).group()


_TOKENS = (
    r"<!--.*?-->|<\?.*?\?>|<!\[CDATA\[.*?\]\]>"
    r"|<(script|style)\b[^>]*>.*?</\1\s*>"
    r"|<title\b[^>]*>(?P<title>.*?)</title\s*>"
    r"|<(?P<close>/?)(?P<name>[A-Za-z][\w:.-]*)(?P<attrs>(?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>")
_HTML_TOKEN = re.compile(_TOKENS, re.DOTALL | re.IGNORECASE)
_XML_TOKEN = re.compile(_TOKENS, re.DOTALL)
_ATTRIBUTE = re.compile(
    r"([^\s=/\"'>]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'>]+))", re.DOTALL)


class HtmlFields(Fields):
    """The title and 'meta' elements in the head of an HTML or XHTML page."""

    required = ("dc:title",)
    what = "an HTML page"
    META = {"author": "dc:creator", "description": "dc:description", "keywords": "dc:subject"}
    ORDER = ("dc:title", "dc:creator", "dc:description", "dc:subject")

    def __init__(self, xml: bool = False) -> None:
        self.xml = xml

    # -- finding ------------------------------------------------------------
    def _same(self, name: str, wanted: str) -> bool:
        """Whether a tag or attribute name is the one wanted: in any case
        in HTML, as written in XHTML."""
        return name == wanted if self.xml else name.lower() == wanted

    def _meta(self, token: "re.Match[str]") -> Optional[Tuple[str, Element]]:
        """The key a 'meta' start tag holds and where its value is, or None
        when it holds none of ours."""
        found: Dict[str, "re.Match[str]"] = {}
        for attribute in _ATTRIBUTE.finditer(token.group("attrs")):
            name = attribute.group(1) if self.xml else attribute.group(1).lower()
            found.setdefault(name, attribute)
        if "name" not in found or "content" not in found:
            return None
        named = found["name"]
        key = self.META.get(html.unescape(named.group(named.lastindex)).strip().lower())
        if key is None:
            return None
        content = found["content"]
        base = token.start("attrs")
        span = content.span(content.lastindex)
        return key, Element(token.start(), token.end(), base + span[0], base + span[1],
                            quoted=content.lastindex != 4)

    def _scan(self, text: str) -> Optional[Tuple[int, Dict[str, List[Element]]]]:
        """Where the head's content begins and the elements of each key in
        it; None for a page with no 'head' start tag of its own."""
        begins = None
        found: Dict[str, List[Element]] = {key: [] for key in self.ORDER}
        for token in (_XML_TOKEN if self.xml else _HTML_TOKEN).finditer(text):
            name = token.group("name") or ""
            if begins is None:
                if self._same(name, "head") and not token.group("close"):
                    begins = token.end()
                elif self.xml and name and not self._same(name, "html"):
                    return None
                continue
            if token.group("title") is not None:
                found["dc:title"].append(Element(token.start(), token.end(),
                                                 *token.span("title")))
            elif self._same(name, "meta") and not token.group("close"):
                meta = self._meta(token)
                if meta is not None:
                    found[meta[0]].append(meta[1])
            elif self._same(name, "head") or self._same(name, "body"):
                break
        return None if begins is None else (begins, found)

    # -- values -------------------------------------------------------------
    def _values(self, text: str, key: str, elements: List[Element]) -> Optional[List[str]]:
        """The values a key's elements hold, or None when they are not in
        a shape understood."""
        raw = [text[element.value_start:element.value_end] for element in elements]
        if key == "dc:title" and (len(raw) > 1 or "<" in "".join(raw)):
            return None
        values = [html.unescape(value) for value in raw]
        if key == "dc:title":
            values = [" ".join(value.split()) for value in values]
        if key == "dc:subject":
            if len(values) > 1:
                return None
            values = [part.strip() for part in values[0].split(",") if part.strip()] if values else []
        if key == "dc:description" and len(values) > 1:
            return None
        return values if clean(values) == values else None

    def _fits(self, key: str, values: List[str]) -> bool:
        """Whether the key's field holds exactly these values."""
        plain = all(value == " ".join(value.split()) and value for value in values)
        if key == "dc:subject":
            return plain and not any("," in value for value in values)
        return plain

    def read(self, text: str) -> Tags:
        """The values the page's own fields hold, by key."""
        scanned = self._scan(text)
        tags: Tags = {}
        for key, elements in (scanned[1] if scanned else {}).items():
            values = self._values(text, key, elements)
            if values:
                tags[key] = values
        return tags

    # -- writing ------------------------------------------------------------
    def _escaped(self, value: str, attribute: bool) -> str:
        value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return value.replace('"', "&quot;") if attribute else value

    def _element(self, key: str, value: str) -> str:
        """A new element of a key holding a value."""
        if key == "dc:title":
            return "<title>%s</title>" % self._escaped(value, False)
        name = [name for name, held in self.META.items() if held == key][0]
        return '<meta name="%s" content="%s"%s>' % (name, self._escaped(value, True),
                                                    " /" if self.xml else "")

    def _contents(self, key: str, values: List[str]) -> List[str]:
        """What each element of a key is to hold for these values."""
        return [", ".join(values)] if key == "dc:subject" and values else values

    def apply(self, text: str, md: Metadata, newline: str) -> Tuple[str, List[str]]:
        """The text with its fields holding md's values, and the keys now
        kept there."""
        kept = []
        for key in self.ORDER:
            scanned = self._scan(text)
            if scanned is None:
                return text, []
            wanted = md.get(key)
            fits = self._fits(key, wanted)
            if fits and wanted:
                kept.append(key)
            text = self._with_key(text, scanned, key, wanted if fits else [], newline)
        return text, kept

    def _with_key(self, text: str, scanned: Tuple[int, Dict[str, List[Element]]], key: str,
                  wanted: List[str], newline: str) -> str:
        """The text with a key's elements holding the values wanted."""
        begins, found = scanned
        elements = found[key]
        current = self._values(text, key, elements)
        if current == wanted or (current is None and not wanted):
            return text
        contents = self._contents(key, wanted)
        if len(contents) == len(elements):
            return self._spliced(text, elements, contents, key)
        for element in reversed(elements):
            text = text[:_line_start(text, element.start)] + text[element.end:]
        if not contents:
            return text
        at = self._place(text, key)
        lead = newline + _indent(text, at)
        new = "".join(lead + self._element(key, value) for value in contents)
        return text[:at] + new + text[at:]

    def _spliced(self, text: str, elements: List[Element], contents: List[str], key: str) -> str:
        """The text with each element's value replaced, the elements as they are."""
        for element, value in reversed(list(zip(elements, contents))):
            new = self._escaped(value, key != "dc:title")
            if not element.quoted:
                new = '"%s"' % new
            text = text[:element.value_start] + new + text[element.value_end:]
        return text

    def _place(self, text: str, key: str) -> int:
        """Where a key's new elements go: after the last element of a key
        that comes before it, else where the head's content begins."""
        begins, found = self._scan(text)
        earlier = [element.end for other in self.ORDER[:self.ORDER.index(key)]
                   for element in found[other]]
        return max(earlier) if earlier else begins


class _Item(NamedTuple):
    """A key of the front matter: its name, where its lines are, its
    values (None when they are in a shape not understood), whether it is
    written as a list, what each line of a list under it begins with, and
    whether its one value is written without quotes."""
    name: str
    start: int
    end: int
    values: Optional[List[str]]
    listed: bool = False
    lead: str = ""
    bare: bool = False


_DOUBLE_QUOTED = r'"(?:[^"\\]|\\.)*"'
_SINGLE_QUOTED = r"'[^']*'"
_LIST_TOKEN = re.compile("%s|%s|[,\\[\\]{}\"']" % (_DOUBLE_QUOTED, _SINGLE_QUOTED))
_PLAIN = re.compile(r"[A-Za-z](?:[A-Za-z0-9 _.()/+-]*[A-Za-z0-9.)])?$")
_NOT_TEXT = ("true", "false", "yes", "no", "on", "off", "null")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?$")
_BARE = re.compile(r"[0-9A-Za-z:.+-]+$")
_LIST_LINE = re.compile(r"([ \t]*-[ \t]+)(.*)$")


def _double_quoted(raw: str) -> Optional[str]:
    """The text of a double-quoted value written as JSON writes one, or None."""
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def _single_quoted(raw: str, doubled: Optional[str]) -> Optional[str]:
    """The text of a single-quoted value, in which `doubled` (if the
    syntax has that) stands for one quote; None when it does not end where
    the line does."""
    inner = raw[1:-1]
    if len(raw) < 2 or not raw.endswith("'") or "'" in (
            inner.replace(doubled, "") if doubled else inner):
        return None
    return inner.replace(doubled, "'") if doubled else inner


def _parts(inner: str) -> Optional[List[str]]:
    """The items of a bracketed list, parted at the commas outside quotes;
    None when the list holds another list or a quote that does not end."""
    parts, at = [], 0
    for found in _LIST_TOKEN.finditer(inner):
        if found.group() == ",":
            parts.append(inner[at:found.start()])
            at = found.end()
        elif len(found.group()) == 1:
            return None
    parts.append(inner[at:])
    return [part.strip() for part in parts if part.strip()] if inner.strip() else []


class _Yaml:
    """Front matter in YAML."""

    key = re.compile(r"([A-Za-z_][\w-]*)[ \t]*:(?:[ \t]+(.*))?$")
    lists_below = True

    def scalar(self, raw: str) -> Optional[str]:
        """The text of a value on one line, or None when it is not plain
        text or a quoted string."""
        raw = raw.strip()
        if raw.startswith('"'):
            return _double_quoted(raw)
        if raw.startswith("'"):
            return _single_quoted(raw, "''")
        if not raw or raw[0] in "[{&*!|>%@`#" or ": " in raw or " #" in raw or raw.endswith(":"):
            return None
        return raw

    def text(self, value: str, date: bool, was_bare: bool) -> str:
        """A value as it is written: plain when that reads back as the
        same text and the value before it was not quoted, else quoted."""
        plain = _DATE.match(value) if date else (
            _PLAIN.match(value) and value.lower() not in _NOT_TEXT)
        return value if plain and was_bare else json.dumps(value, ensure_ascii=False)

    def line(self, name: str, value: str) -> str:
        return "%s: %s" % (name, value)

    def table_starts(self, line: str) -> bool:
        return False


class _Toml:
    """Front matter in TOML."""

    key = re.compile(r"([A-Za-z_][\w-]*)[ \t]*=[ \t]*(.*)$")
    lists_below = False

    def scalar(self, raw: str) -> Optional[str]:
        """The text of a value on one line: a string, or a date, number or
        word written bare; None for anything else."""
        raw = raw.strip()
        if raw.startswith('"'):
            return _double_quoted(raw)
        if raw.startswith("'"):
            return _single_quoted(raw, None)
        return raw if _BARE.match(raw) else None

    def text(self, value: str, date: bool, was_bare: bool) -> str:
        """A value as it is written: a string, or a date left bare when
        the one before it was."""
        if date and was_bare and _DATE.match(value):
            return value
        return json.dumps(value, ensure_ascii=False)

    def line(self, name: str, value: str) -> str:
        return "%s = %s" % (name, value)

    def table_starts(self, line: str) -> bool:
        return line.startswith("[")


_Syntax = Union[_Yaml, _Toml]
_SYNTAXES: Dict[str, _Syntax] = {"---": _Yaml(), "+++": _Toml()}


class FrontMatterFields(Fields):
    """The usual keys of the front matter a Markdown file begins with."""

    NAMES = {
        "dc:title": ("title",), "dc:creator": ("author", "authors"),
        "dc:description": ("description",), "dc:subject": ("keywords", "tags"),
        "dc:date": ("date",),
    }
    SEVERAL = ("dc:creator", "dc:subject")
    ALWAYS_LISTED = ("dc:subject",)

    # -- finding ------------------------------------------------------------
    def _matter(self, text: str) -> Optional[Tuple[str, int, int]]:
        """The fence of the front matter and where its lines begin and end,
        or None for a text that does not begin with any."""
        first = text.split("\n", 1)[0]
        fence = first.rstrip()
        if fence not in _SYNTAXES or "\n" not in text:
            return None
        closers = (fence, "...") if fence == "---" else (fence,)
        at = len(first) + 1
        for line in text[at:].splitlines(keepends=True):
            if line.rstrip() in closers:
                return fence, len(first) + 1, at
            at += len(line)
        return None

    def _items(self, text: str) -> Optional[Tuple[_Syntax, Dict[str, _Item], int, int]]:
        """The syntax of the front matter, its keys by name (the first of
        a name), where a new key goes and where the front matter ends."""
        matter = self._matter(text)
        if matter is None:
            return None
        syntax = _SYNTAXES[matter[0]]
        lines = text[matter[1]:matter[2]].splitlines(keepends=True)
        starts = [matter[1]]
        for line in lines:
            starts.append(starts[-1] + len(line))
        items: Dict[str, _Item] = {}
        index, place = 0, matter[2]
        while index < len(lines):
            if syntax.table_starts(lines[index]):
                while index and not lines[index - 1].strip():
                    index -= 1
                place = starts[index]
                break
            found = syntax.key.match(lines[index].rstrip("\r\n"))
            after = index + 1
            if found:
                item, after = self._item(syntax, found, lines, index)
                items.setdefault(found.group(1), item._replace(start=starts[index],
                                                               end=starts[after]))
            index = after
        return syntax, items, place, matter[2]

    def _item(self, syntax: _Syntax, found: "re.Match[str]", lines: List[str],
              index: int) -> Tuple[_Item, int]:
        """The key that begins on a line, and the line after its last."""
        name, raw = found.group(1), (found.group(2) or "").strip()
        after = index + 1
        if raw.startswith("["):
            parts = _parts(raw[1:-1]) if raw.endswith("]") else None
            values = None if parts is None else [syntax.scalar(part) for part in parts]
            return _Item(name, 0, 0, None if values is None or None in values else values,
                         listed=True), after
        if raw:
            value = syntax.scalar(raw)
            return _Item(name, 0, 0, None if value is None else [value],
                         bare=raw[0] not in "\"'"), after
        below = []
        while syntax.lists_below and after < len(lines) and _LIST_LINE.match(lines[after]):
            below.append(_LIST_LINE.match(lines[after].rstrip("\r\n")))
            after += 1
        if not below:
            nested = after < len(lines) and lines[after][:1] in (" ", "\t")
            return _Item(name, 0, 0, None if nested or not syntax.lists_below else []), after
        values = [syntax.scalar(line.group(2)) for line in below]
        return _Item(name, 0, 0, None if None in values else values, listed=True,
                     lead=below[0].group(1)), after

    def _held(self, items: Dict[str, _Item], key: str) -> Optional[_Item]:
        """The front matter's key that holds one of ours, if it has one."""
        for name in self.NAMES[key]:
            if name in items:
                return items[name]
        return None

    def _understood(self, key: str, item: _Item) -> bool:
        """Whether a key's value is in a shape that is ours to read and write."""
        return item.values is not None and (key in self.SEVERAL or len(item.values) <= 1)

    def read(self, text: str) -> Tags:
        """The values the front matter holds, by key."""
        found = self._items(text)
        tags: Tags = {}
        for key in self.NAMES if found else ():
            item = self._held(found[1], key)
            if item is not None and self._understood(key, item) and item.values \
                    and clean(item.values) == item.values:
                tags[key] = item.values
        return tags

    # -- writing ------------------------------------------------------------
    def _lines(self, syntax: _Syntax, key: str, values: List[str], item: Optional[_Item],
               newline: str) -> str:
        """The lines of a key holding these values, written as the key was."""
        name = item.name if item else self.NAMES[key][0]
        bare = item.bare if item and item.values and not item.listed else True
        texts = [syntax.text(value, key == "dc:date", bare) for value in values]
        listed = len(values) > 1 or (item.listed if item else key in self.ALWAYS_LISTED)
        if not listed:
            return syntax.line(name, texts[0]) + newline
        if item is not None and item.lead:
            return syntax.line(name, "").rstrip() + newline + "".join(
                item.lead + text + newline for text in texts)
        return syntax.line(name, "[%s]" % ", ".join(texts)) + newline

    def apply(self, text: str, md: Metadata, newline: str) -> Tuple[str, List[str]]:
        """The text with its front matter holding md's values, and the
        keys now kept there."""
        kept = []
        for key in self.NAMES:
            found = self._items(text)
            if found is None:
                return text, []
            syntax, items, place, _ = found
            item = self._held(items, key)
            if item is not None and not self._understood(key, item):
                continue
            wanted = md.get(key)
            if len(wanted) > 1 and key not in self.SEVERAL:
                wanted = []
            if wanted:
                kept.append(key)
            if wanted == (item.values if item else []):
                continue
            new = self._lines(syntax, key, wanted, item, newline) if wanted else ""
            start, end = (item.start, item.end) if item else (place, place)
            text = text[:start] + new + text[end:]
        return text, kept


class _Line(NamedTuple):
    """A field on lines of its own: where the lines are, the text it
    holds (None when it is in a shape not understood), and the lines as
    they are written."""
    start: int
    end: int
    value: Optional[str]
    raw: str = ""


def _lines_of(text: str) -> List[Tuple[int, int, str]]:
    """Each line of a text as (where it starts, where the next starts,
    the line without its ending)."""
    out, at = [], 0
    for line in text.splitlines(keepends=True):
        out.append((at, at + len(line), line.rstrip("\r\n")))
        at += len(line)
    return out


def _one_line(value: str) -> bool:
    """Whether a value is text a single line holds exactly."""
    return bool(value) and " ".join(value.split()) == value


class LineFields(Fields):
    """Fields that are each a line, or a few lines, of the text.

    A subclass finds them (`_scan`), says where a new one goes
    (`_place`, None when the format gives it no place) and how one is
    written (`_render`), and may part several values (`_joined`,
    `_parted`).
    """

    ORDER: Tuple[str, ...] = ()
    LISTS: Dict[str, str] = {}    # the keys that hold several values, and what parts them

    def _scan(self, text: str) -> Optional[Dict[str, _Line]]:
        raise NotImplementedError

    def _place(self, text: str, key: str) -> Optional[int]:
        raise NotImplementedError

    def _render(self, key: str, value: str, line: Optional[_Line]) -> str:
        raise NotImplementedError

    def _joined(self, key: str, values: List[str]) -> Optional[str]:
        """The one line of text a key's values make, or None when there
        are none or the field cannot hold them exactly."""
        parter = self.LISTS.get(key)
        if not values or not all(_one_line(value) for value in values):
            return None
        if parter is None:
            return values[0] if len(values) == 1 else None
        if any(parter.strip() in value for value in values):
            return None
        return parter.join(values)

    def _parted(self, key: str, value: str) -> List[str]:
        """The values in a field's line of text."""
        parter = self.LISTS.get(key)
        if parter is None:
            return [value]
        return [part.strip() for part in value.split(parter.strip()) if part.strip()]

    def read(self, text: str) -> Tags:
        """The values the text's own lines hold, by key."""
        tags: Tags = {}
        for key, line in (self._scan(text) or {}).items():
            values = self._parted(key, line.value) if line.value else []
            if values and clean(values) == values:
                tags[key] = values
        return tags

    def apply(self, text: str, md: Metadata, newline: str) -> Tuple[str, List[str]]:
        """The text with its lines holding md's values, and the keys now
        kept there."""
        kept = []
        for key in self.ORDER:
            found = self._scan(text)
            if found is None:
                return text, []
            line = found.get(key)
            if line is not None and line.value is None:
                continue
            wanted = self._joined(key, md.get(key))
            place = self._place(text, key) if line is None else line.start
            if wanted is not None and place is not None:
                kept.append(key)
            elif wanted is not None:
                continue
            if (line.value if line else None) == wanted or (line and not line.value and not wanted):
                continue
            new = self._render(key, wanted, line).replace("\n", newline) + newline if wanted else ""
            text = text[:place] + new + text[line.end if line else place:]
        return text, kept


_ORG_KEYWORD = re.compile(r"#\+(\w+):[ \t]*(.*)$")
_ORG_ABOVE = re.compile(r"#(?: |$)|:[^ :]+:(?: |$)|\s*$")


class OrgFields(LineFields):
    """The keywords an Org file has before its first heading."""

    NAMES = {"TITLE": "dc:title", "AUTHOR": "dc:creator", "DESCRIPTION": "dc:description",
             "KEYWORDS": "dc:subject", "DATE": "dc:date"}
    ORDER = tuple(NAMES.values())
    LISTS = {"dc:subject": ", "}

    def _keywords(self, text: str) -> List[Tuple[int, int, "re.Match[str]"]]:
        """The keyword lines before the first heading."""
        found = []
        for start, end, line in _lines_of(text):
            if line.startswith("* "):
                break
            keyword = _ORG_KEYWORD.match(line)
            if keyword:
                found.append((start, end, keyword))
        return found

    def _scan(self, text: str) -> Optional[Dict[str, _Line]]:
        lines: Dict[str, _Line] = {}
        for start, end, keyword in self._keywords(text):
            key = self.NAMES.get(keyword.group(1).upper())
            if key is None:
                continue
            value = keyword.group(2).strip()
            # A keyword given twice is one Org joins: not ours to write.
            lines[key] = lines[key]._replace(value=None) if key in lines else _Line(
                start, end, value, keyword.group(1))
        return lines

    def _place(self, text: str, key: str) -> Optional[int]:
        keywords = self._keywords(text)
        if keywords:
            return keywords[-1][1]
        for start, _, line in _lines_of(text):
            if not _ORG_ABOVE.match(line):
                return start
        return len(text)

    def _render(self, key: str, value: str, line: Optional[_Line]) -> str:
        name = line.raw if line else [name for name, held in self.NAMES.items() if held == key][0]
        return "#+%s: %s" % (name, value)


_ADOC_TITLE = re.compile(r"= +(\S.*)$")
_ADOC_ATTRIBUTE = re.compile(r":(!?[\w-]+!?):(?:[ \t]+(.*))?$")
_ADOC_NAME = re.compile(r"[\w'.-]+(?: [\w'.-]+){0,2}$")
_ADOC_AUTHOR = re.compile(r"([^<>]*?)\s*(?:<[^<>]*>)?$")


class AsciiDocFields(LineFields):
    """The header of an AsciiDoc document: its title, the author line and
    the attributes under them, up to the first empty line."""

    required = ("dc:title",)
    what = "an AsciiDoc document"
    ATTRIBUTES = {"description": "dc:description", "keywords": "dc:subject",
                  "revdate": "dc:date"}
    ORDER = ("dc:title", "dc:creator", "dc:description", "dc:subject", "dc:date")
    LISTS = {"dc:creator": "; ", "dc:subject": ", "}

    def _header(self, text: str) -> List[Tuple[int, int, str]]:
        """The lines of the header, the title's first; none for a
        document that does not begin with a title."""
        lines = _lines_of(text)
        index = 0
        while index < len(lines) and (not lines[index][2].strip()
                                      or lines[index][2].startswith("//")):
            index += 1
        if index == len(lines) or not _ADOC_TITLE.match(lines[index][2]):
            return []
        end = index + 1
        while end < len(lines) and lines[end][2].strip():
            end += 1
        return lines[index:end]

    def _names(self, raw: str) -> Optional[str]:
        """The names in an author line, parted as our values are; None
        when it is not a line of names."""
        names = [_ADOC_AUTHOR.match(part.strip()) for part in raw.split(";")]
        if not all(name and _ADOC_NAME.match(name.group(1)) for name in names):
            return None
        return "; ".join(name.group(1) for name in names)

    def _scan(self, text: str) -> Optional[Dict[str, _Line]]:
        header = self._header(text)
        if not header:
            return None
        start, end, line = header[0]
        lines = {"dc:title": _Line(start, end, _ADOC_TITLE.match(line).group(1).strip())}
        for index, (start, end, line) in enumerate(header[1:], 1):
            attribute = _ADOC_ATTRIBUTE.match(line)
            if attribute is None:
                if index == 1 and not line.startswith("//"):
                    lines["dc:creator"] = _Line(start, end, self._names(line), line)
                continue
            key = self.ATTRIBUTES.get(attribute.group(1))
            value = (attribute.group(2) or "").strip()
            if key is not None and key not in lines:
                continued = value.endswith((" \\", " +"))
                lines[key] = _Line(start, end, None if continued else value)
        return lines

    def _place(self, text: str, key: str) -> Optional[int]:
        header = self._header(text)
        if key == "dc:title":
            return None
        return header[0][1] if key == "dc:creator" else header[-1][1]

    def _render(self, key: str, value: str, line: Optional[_Line]) -> str:
        if key == "dc:title":
            return "= " + value
        if key != "dc:creator":
            name = [name for name, held in self.ATTRIBUTES.items() if held == key][0]
            return ":%s: %s" % (name, value)
        written = {}
        for part in (line.raw.split(";") if line else []):
            written[_ADOC_AUTHOR.match(part.strip()).group(1)] = part.strip()
        return "; ".join(written.get(name, name) for name in value.split("; "))

    def _joined(self, key: str, values: List[str]) -> Optional[str]:
        if key == "dc:creator" and not all(_ADOC_NAME.match(value) for value in values):
            return None
        return super()._joined(key, values)


_RST_RULE = re.compile(r"([!-/:-@\[-`{-~])\1{2,}\s*$")
_RST_FIELD = re.compile(r":([^:\s][^:]*):(?:[ \t]+(.*))?$")
_RST_COMMENT = re.compile(r"\.\.(?: (?!_|\[|\|)(?![\w.-]+::)|$)")


class RstFields(LineFields):
    """The title of a reStructuredText document and the field list right
    under it."""

    required = ("dc:title",)
    what = "a reStructuredText document"
    FIELDS = {"author": "dc:creator", "authors": "dc:creator", "date": "dc:date"}
    ORDER = ("dc:title", "dc:creator", "dc:date")
    LISTS = {"dc:creator": "; "}

    def _top(self, lines: List[Tuple[int, int, str]]) -> int:
        """The first line that is neither empty nor in a comment."""
        index, inside = 0, False
        while index < len(lines):
            line = lines[index][2]
            comment = bool(_RST_COMMENT.match(line))
            if line.strip() and not comment and not (inside and line[:1] in " \t"):
                break
            inside = comment or (inside and bool(line.strip()))
            index += 1
        return index

    def _title(self, lines: List[Tuple[int, int, str]]) -> Optional[Tuple[int, int]]:
        """The first and last line of the title the document begins
        with, rules included; None when it begins with something else."""
        first = self._top(lines)
        over = first < len(lines) and bool(_RST_RULE.match(lines[first][2]))
        last = first + 2 if over else first + 1
        if last >= len(lines) or not _RST_RULE.match(lines[last][2]):
            return None
        title = lines[last - 1][2]
        if not title.strip() or len(lines[last][2].rstrip()) < len(title.rstrip()):
            return None
        return (first, last) if not over or lines[first][2] == lines[last][2] else None

    def _fields(self, lines: List[Tuple[int, int, str]], after: int) -> List[int]:
        """The lines of the field list that follows the title."""
        index = after + 1
        while index < len(lines) and not lines[index][2].strip():
            index += 1
        found = []
        while index < len(lines) and (_RST_FIELD.match(lines[index][2])
                                      or (found and lines[index][2][:1] in (" ", "\t"))):
            found.append(index)
            index += 1
        return found

    def _scan(self, text: str) -> Optional[Dict[str, _Line]]:
        lines = _lines_of(text)
        title = self._title(lines)
        if title is None:
            return None
        first, last = title
        raw = text[lines[first][0]:lines[last][1]]
        found = {"dc:title": _Line(lines[first][0], lines[last][1],
                                   lines[last - 1][2].strip(), raw)}
        listed = self._fields(lines, last)
        for place, index in enumerate(listed):
            field = _RST_FIELD.match(lines[index][2])
            key = self.FIELDS.get(field.group(1).strip().lower()) if field else None
            if key is None or key in found:
                continue
            continued = place + 1 < len(listed) and not _RST_FIELD.match(lines[listed[place + 1]][2])
            value = (field.group(2) or "").strip()
            if field.group(1).strip().lower() == "authors" and ";" not in value:
                value = "; ".join(part.strip() for part in value.split(","))
            found[key] = _Line(lines[index][0], lines[index][1], None if continued else value)
        return found

    def _place(self, text: str, key: str) -> Optional[int]:
        lines = _lines_of(text)
        title = self._title(lines)
        listed = self._fields(lines, title[1]) if title and key != "dc:title" else []
        return lines[listed[-1]][1] if listed else None

    def _render(self, key: str, value: str, line: Optional[_Line]) -> str:
        if key == "dc:date":
            return ":Date: " + value
        if key == "dc:creator":
            return (":Authors: " if "; " in value else ":Author: ") + value
        parts = line.raw.splitlines()
        rule = parts[-1].strip()[0] * max(len(value), 3)
        indent = parts[-2][:len(parts[-2]) - len(parts[-2].lstrip())]
        return "\n".join(([rule] if len(parts) == 3 else []) + [indent + value, rule])

    def _joined(self, key: str, values: List[str]) -> Optional[str]:
        if key == "dc:creator" and any("," in value for value in values):
            return None
        return super()._joined(key, values)
