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

"""Convert the key-value model to other representations (JSON, Turtle).

The key-value form is a restricted RDF graph: each entry is one triple whose
subject is the file (or one named part of it), whose predicate is the key and
whose object is the value.  Conversion is therefore mechanical.
"""
from __future__ import annotations

import json
import re
from typing import Dict, Iterable, List

from .model import Entry, Metadata, FM_NS, FM_PREFIX, KNOWN_PREFIXES

_CURIE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.\-]*):([A-Za-z0-9_][A-Za-z0-9_.\-]*)$")
_IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"{}|\\^`]+$")


def to_document(md: Metadata) -> dict:
    """The metadata as plain dictionaries and lists, ready to serialize as JSON."""
    return {
        "prefixes": md.used_prefixes(),
        "entries": [
            {
                "scope": None if e.scope is None else {"type": e.scope[0], "name": e.scope[1]},
                "key": e.key,
                "value": e.value,
            }
            for e in md.entries
        ],
    }


def dump_json(doc: dict) -> str:
    """Serialize a document from to_document in the layout the tool prints."""
    return json.dumps(doc, indent=2, ensure_ascii=False)


def to_json(md: Metadata) -> str:
    """The metadata as a JSON document."""
    return dump_json(to_document(md))


def _literal(value: str) -> str:
    esc = (value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
                .replace("\r", "\\r").replace("\t", "\\t"))
    return '"%s"' % esc


def _object(value: str, prefixes: Dict[str, str]) -> str:
    """A value is an IRI if it is an absolute IRI or a name using a declared prefix."""
    if _IRI.match(value):
        return "<%s>" % value
    m = _CURIE.match(value)
    if m and m.group(1) in prefixes:
        return value
    return _literal(value)


def _predicate_objects(entries: Iterable[Entry], prefixes: Dict[str, str]) -> List[str]:
    """One 'key value, value' statement for each key among the entries, in first-seen order."""
    grouped: Dict[str, List[str]] = {}
    for e in entries:
        grouped.setdefault(e.key, []).append(_object(e.value, prefixes))
    return ["%s %s" % (k, ", ".join(v)) for k, v in grouped.items()]


def to_turtle(md: Metadata) -> str:
    prefixes = dict(md.used_prefixes())
    scoped = [e for e in md.entries if e.scope is not None]
    has_columns = any(e.scope[0] == "column" for e in scoped)
    has_parts = any(e.scope[0] != "column" for e in scoped)
    if has_columns:
        prefixes.setdefault("csvw", KNOWN_PREFIXES["csvw"])
    if has_parts:
        prefixes.setdefault(FM_PREFIX, FM_NS)

    out: List[str] = ["@prefix %s: <%s> ." % (p, iri) for p, iri in prefixes.items()]
    out.append("")

    statements = _predicate_objects([e for e in md.entries if e.scope is None], prefixes)

    scopes: Dict[tuple, list] = {}
    for e in scoped:
        scopes.setdefault(e.scope, []).append(e)
    columns, parts = [], []
    for (stype, sname), entries in scopes.items():
        inner = _predicate_objects(entries, prefixes)
        if stype == "column":
            body = " ;\n        ".join(["csvw:name %s" % _literal(sname)] + inner)
            columns.append("[ %s ]" % body)
        else:
            body = " ;\n        ".join(
                ["%s:partType %s" % (FM_PREFIX, _literal(stype)),
                 "%s:partName %s" % (FM_PREFIX, _literal(sname))] + inner)
            parts.append("[ %s ]" % body)
    if columns:
        statements.append("csvw:tableSchema [ csvw:column (\n      %s\n    ) ]"
                          % "\n      ".join(columns))
    if parts:
        statements.append("%s:part %s" % (FM_PREFIX, " ,\n      ".join(parts)))

    if statements:
        out.append("<> " + " ;\n   ".join(statements) + " .")
    return "\n".join(out) + "\n"
