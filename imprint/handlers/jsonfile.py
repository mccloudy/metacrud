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

"""JSON files: the entries are in an 'imprint' member of the top-level object.

The member is in one of the two forms `jsonmember` describes, JSON-LD unless
the file already has the plain one or the plain one is asked for.  A JSON-LD
file with a context of its own takes the same member.

Only the text of that member changes.  It is added after the file's last
member, laid out as the file is (its indentation, line endings and spacing,
and plain ASCII when the file is), and exactly what was added is taken out
again when the metadata is cleared.  Everything else stays byte for byte:
the file is never serialized again.
"""
from __future__ import annotations

import codecs
import json
import re
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from ..model import Metadata, ImprintError
from ..registry import Handler, register
from .jsonmember import FORMS, JSON_LD, OURS, build_member, chosen_form, read_member

CONTEXT, VOCAB = "@context", "@vocab"
_SPACE = re.compile(r"[ \t\r\n]*")
NOT_JSON = "not valid JSON"
NOT_AN_OBJECT = "top level of the JSON is not an object"
TWICE = "JSON has more than one imprint member"
SEEN_AS_RDF = "the file's @vocab makes the imprint member part of its RDF"


class Member(NamedTuple):
    """Where one member of an object is in the text: its name, and the
    positions of its name, the end of its name, and its value."""

    name: str
    start: int
    name_end: int
    value_start: int
    value_end: int


def decoded(data: bytes, not_json: str = NOT_JSON) -> Tuple[bytes, str]:
    """A JSON file as (byte-order mark, text)."""
    bom = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    try:
        return bom, data[len(bom):].decode("utf-8")
    except UnicodeDecodeError:
        raise ImprintError(not_json)


def skip(text: str, pos: int) -> int:
    """The position of the next character that is not white space."""
    return _SPACE.match(text, pos).end()


def members(text: str, opening: int) -> List[Member]:
    """The members of the object whose opening brace is at a position of
    valid JSON text, in order."""
    decoder = json.JSONDecoder()
    found: List[Member] = []
    pos = skip(text, opening + 1)
    while text[pos] != "}":
        name, name_end = decoder.raw_decode(text, pos)
        value_start = skip(text, skip(text, name_end) + 1)
        _, value_end = decoder.raw_decode(text, value_start)
        found.append(Member(name, pos, name_end, value_start, value_end))
        pos = skip(text, value_end)
        if text[pos] == ",":
            pos = skip(text, pos + 1)
    return found


def _document(text: str) -> Dict[str, Any]:
    """The top-level object of a JSON file."""
    try:
        document = json.loads(text)
    except ValueError:
        raise ImprintError(NOT_JSON)
    if not isinstance(document, dict):
        raise ImprintError(NOT_AN_OBJECT)
    return document


class _Layout:
    """How a file writes its top-level object, taken from its first member:
    what is between the brace and the member, and between a name and its
    value."""

    def __init__(self, text: str, opening: int, found: List[Member]) -> None:
        self.gap = text[opening + 1:found[0].start] if found else ""
        self.colon = text[found[0].name_end:found[0].value_start] if found else ": "
        self.ascii = all(ord(char) < 128 for char in text)

    def value(self, member: Dict[str, Any]) -> str:
        """A member's value as the file would write it."""
        if "\n" not in self.gap:
            separators = (",", ":") if self.colon == ":" else (", ", ": ")
            return json.dumps(member, ensure_ascii=self.ascii, separators=separators)
        newline = "\r\n" if "\r\n" in self.gap else "\n"
        indent = self.gap.rsplit("\n", 1)[1]
        lines = json.dumps(member, ensure_ascii=self.ascii, indent=indent or 0)
        return lines.replace("\n", newline + indent)

    def named(self, member: Dict[str, Any]) -> str:
        """A member with its name."""
        return json.dumps(OURS) + self.colon + self.value(member)


def _with_member(text: str, member: Dict[str, Any]) -> str:
    """The text with the 'imprint' member holding this value."""
    opening = text.index("{")
    found = members(text, opening)
    layout = _Layout(text, opening, found)
    ours = [item for item in found if item.name == OURS]
    if ours:
        return text[:ours[0].value_start] + layout.value(member) + text[ours[0].value_end:]
    if not found:
        return text[:opening + 1] + layout.named(member) + text[opening + 1:]
    end = found[-1].value_end
    return text[:end] + "," + layout.gap + layout.named(member) + text[end:]


def _without_member(text: str) -> str:
    """The text without the 'imprint' member.  One that was added after the
    last member goes with the comma and space put before it."""
    found = members(text, text.index("{"))
    place = [index for index, item in enumerate(found) if item.name == OURS][0]
    ours = found[place]
    if place + 1 < len(found):
        return text[:ours.start] + text[found[place + 1].start:]
    if place:
        return text[:found[place - 1].value_end] + text[ours.value_end:]
    return text[:ours.start] + text[ours.value_end:]


def _only_one(text: str) -> None:
    """Raise for a file that has the 'imprint' member more than once."""
    names = [item.name for item in members(text, text.index("{"))]
    if names.count(OURS) > 1:
        raise ImprintError(TWICE)


def _sets_vocab(context: Any) -> bool:
    """Whether a JSON-LD context gives names without a prefix a meaning."""
    if isinstance(context, list):
        return any(_sets_vocab(item) for item in context)
    return isinstance(context, dict) and context.get(VOCAB) is not None


@register
class JsonHandler(Handler):
    name = "json"
    description = "JSON and JSON-LD"
    extensions = (".json", ".jsonld")
    storage = "an imprint member of the top-level object, as JSON-LD or plain"
    binary = False
    forms = FORMS

    def read_bytes(self, data: bytes) -> Metadata:
        text = decoded(data)[1]
        document = _document(text)
        _only_one(text)
        md = Metadata()
        if OURS in document:
            entries, prefixes = read_member(document[OURS])
            md.entries.extend(entries)
            md.prefixes.update(prefixes)
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        return self.write_formed(data, md, JSON_LD, True)

    def write_formed(self, data: bytes, md: Metadata, form: str, keep: bool) -> bytes:
        bom, text = decoded(data)
        document = _document(text)
        _only_one(text)
        existing: Optional[Any] = document.get(OURS)
        if existing is not None:
            read_member(existing)
        member = build_member(md.entries, md.used_prefixes(), chosen_form(existing, form, keep))
        if member == existing:
            return data
        if member is None:
            return bom + _without_member(text).encode("utf-8")
        return bom + _with_member(text, member).encode("utf-8")

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        document = _document(decoded(new)[1])
        if OURS in document and _sets_vocab(document.get(CONTEXT)):
            return [SEEN_AS_RDF]
        return []
