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

"""Jupyter notebooks: the notebook's own 'metadata' object holds the entries.

A notebook is a JSON document with a top-level 'metadata' object.  The
notebook format gives it a 'title' and a list of 'authors', so dc:title and
dc:creator are stored there, where other software looks for them.  Every
other entry, with the prefix declarations, is in one 'imprint' member, in
either of the forms `jsonmember` describes: JSON-LD unless the notebook
already has the plain one or the plain one is asked for.

Only the text of the 'metadata' object is replaced, written in the file's
own indentation; the cells and everything else stay byte for byte.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from ..model import Entry, Metadata, ImprintError, prefixes_beside_native
from ..registry import Handler, register
from .jsonfile import decoded, members
from .jsonmember import FORMS, JSON_LD, OURS, build_member, chosen_form, read_member

TITLE, AUTHORS, NAME = "title", "authors", "name"
TITLE_KEY, CREATOR_KEY = "dc:title", "dc:creator"
_NATIVE_PREFIX = "dc"
_OLDEST_FORMAT = 4
# A notebook as Jupyter writes it: a line break after the opening brace,
# then the first member, indented.
_LAYOUT = re.compile(r"\s*\{(\r?\n)([ \t]+)\"")
NOT_JSON = "notebook is not valid JSON"
UNREADABLE = "notebook's imprint metadata cannot be read"

Span = Tuple[int, int]


def _metadata_of(text: str) -> Dict[str, Any]:
    """The 'metadata' object of a notebook.  Raises for anything but a
    notebook of format 4 or later."""
    try:
        notebook = json.loads(text)
    except ValueError:
        raise ImprintError(NOT_JSON)
    if not isinstance(notebook, dict) or not isinstance(notebook.get("metadata"), dict):
        raise ImprintError("notebook has no metadata object")
    version = notebook.get("nbformat")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ImprintError("not a Jupyter notebook")
    if version < _OLDEST_FORMAT:
        raise ImprintError("notebooks before format 4 are not supported")
    return notebook["metadata"]


def metadata_span(text: str) -> Span:
    """Where the value of the top-level 'metadata' member is in a notebook's text."""
    spans = [(member.value_start, member.value_end)
             for member in members(text, text.index("{")) if member.name == "metadata"]
    if len(spans) != 1:
        raise ImprintError("notebook has more than one metadata object")
    return spans[0]


def _author_names(metadata: Dict[str, Any]) -> List[str]:
    """The names in the notebook's 'authors'.  Raises when that is not a
    list of objects that each have a name."""
    authors = metadata.get(AUTHORS, [])
    if not isinstance(authors, list):
        raise ImprintError("notebook's authors are not understood")
    for author in authors:
        if not isinstance(author, dict) or not isinstance(author.get(NAME), str):
            raise ImprintError("notebook's authors are not understood")
    return [author[NAME] for author in authors]


def _title(metadata: Dict[str, Any]) -> List[str]:
    """The notebook's 'title' as a list of none or one."""
    if TITLE not in metadata:
        return []
    if not isinstance(metadata[TITLE], str):
        raise ImprintError("notebook's title is not understood")
    return [metadata[TITLE]]


def _our_entries(metadata: Dict[str, Any]) -> Tuple[List[Entry], Dict[str, str]]:
    """The entries and prefixes in the 'imprint' member, in either form."""
    if OURS not in metadata:
        return [], {}
    try:
        return read_member(metadata[OURS])
    except ImprintError:
        raise ImprintError(UNREADABLE)


def _is_native(entry: Entry) -> bool:
    """Whether an entry is the notebook's own title or one of its authors."""
    return entry.scope is None and entry.key in (TITLE_KEY, CREATOR_KEY)


def _authors(existing: List[Dict[str, Any]], names: List[str]) -> List[Dict[str, Any]]:
    """An author object for each name: the one the notebook has for that
    name, with whatever else it holds, or a new one."""
    left = list(existing)
    authors = []
    for name in names:
        found = [author for author in left if author[NAME] == name]
        if found:
            left.remove(found[0])
        authors.append(found[0] if found else {NAME: name})
    return authors


def _our_member(md: Metadata, form: str) -> Optional[Dict[str, Any]]:
    """The 'imprint' member for md, or None when there is nothing to put in it."""
    others = [entry for entry in md.entries if not _is_native(entry)]
    return build_member(others, prefixes_beside_native(md, others, _NATIVE_PREFIX), form)


def _updated(metadata: Dict[str, Any], md: Metadata, form: str) -> Dict[str, Any]:
    """The 'metadata' object holding md, its other members as they are."""
    existing = metadata.get(AUTHORS, [])
    _author_names(metadata)
    new = {key: value for key, value in metadata.items() if key not in (TITLE, AUTHORS, OURS)}
    if md.get(TITLE_KEY):
        new[TITLE] = md.get(TITLE_KEY)[0]
    if md.get(CREATOR_KEY):
        new[AUTHORS] = _authors(existing, md.get(CREATOR_KEY))
    ours = _our_member(md, form)
    if ours is not None:
        new[OURS] = ours
    return new


def _serialized(metadata: Dict[str, Any], text: str, sort: bool) -> str:
    """The 'metadata' object as JSON text, laid out as the notebook is."""
    layout = _LAYOUT.match(text)
    if layout is None:
        return json.dumps(metadata, ensure_ascii=False, sort_keys=sort)
    newline, indent = layout.groups()
    lines = json.dumps(metadata, ensure_ascii=False, sort_keys=sort, indent=indent)
    return lines.replace("\n", newline + indent)


@register
class NotebookHandler(Handler):
    name = "notebook"
    description = "Jupyter notebook"
    extensions = (".ipynb",)
    storage = "the notebook's metadata object"
    binary = False
    forms = FORMS

    def read_bytes(self, data: bytes) -> Metadata:
        metadata = _metadata_of(decoded(data, NOT_JSON)[1])
        md = Metadata()
        md.entries.extend(Entry(None, TITLE_KEY, title) for title in _title(metadata))
        md.entries.extend(Entry(None, CREATOR_KEY, name) for name in _author_names(metadata))
        entries, prefixes = _our_entries(metadata)
        md.entries.extend(entries)
        md.prefixes.update(prefixes)
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        return self.write_formed(data, md, JSON_LD, True)

    def write_formed(self, data: bytes, md: Metadata, form: str, keep: bool) -> bytes:
        bom, text = decoded(data, NOT_JSON)
        metadata = _metadata_of(text)
        _our_entries(metadata)
        new = _updated(metadata, md, chosen_form(metadata.get(OURS), form, keep))
        if new == metadata:
            return data
        start, end = metadata_span(text)
        # Jupyter writes the members of every object in the order of their names.
        sort = list(metadata) == sorted(metadata)
        try:
            return bom + (text[:start] + _serialized(new, text, sort) + text[end:]).encode("utf-8")
        except UnicodeEncodeError:
            raise ImprintError("notebook metadata cannot be written as UTF-8")
