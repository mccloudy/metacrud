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
from typing import Dict, Iterable, List, Optional

from .model import Entry, Metadata, FM_PREFIX, Scope, scope_within
from .nested import (CSVW_NS, CSVW_PREFIX, COLUMNS, PART_NS, PARTS, RDFS_NS, RDFS_PREFIX,
                     TABLE_SCHEMA, TABLES, Part, is_address, names_term, part_tree)


def to_document(md: Metadata) -> dict:
    """The metadata as plain dictionaries and lists, ready to serialize as JSON."""
    return {
        "prefixes": md.used_prefixes(),
        "entries": [
            {
                "scope": scope_document(e.scope),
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
    if is_address(value):
        return "<%s>" % value
    if names_term(value, prefixes):
        return value
    return _literal(value)


def _predicate_objects(entries: Iterable[Entry], prefixes: Dict[str, str]) -> List[str]:
    """One 'key value, value' statement for each key among the entries, in first-seen order."""
    grouped: Dict[str, List[str]] = {}
    for e in entries:
        grouped.setdefault(e.key, []).append(_object(e.value, prefixes))
    return ["%s %s" % (k, ", ".join(v)) for k, v in grouped.items()]


def _description(part: Part, prefixes: Dict[str, str], indent: str) -> str:
    """A part's description: what names it, then what is said about it and
    about the parts inside it."""
    labels = ["%s %s" % (key, _literal(value)) for key, value in part.labels()]
    statements = labels + _predicate_objects(part.entries(), prefixes) \
        + _part_statements(part.inner, prefixes, indent + "      ")
    return "[ %s ]" % (" ;\n  %s      " % indent).join(statements)


def _part_statements(parts: List[Part], prefixes: Dict[str, str], indent: str) -> List[str]:
    """The statements that lead to the descriptions of some parts: the
    columns as a table schema, sheets with columns as tables, the rest as parts."""
    statements = []
    for key, chosen, opening, between, closing in (
            (TABLE_SCHEMA, [part for part in parts if part.is_column],
             "[ %s (\n%s      " % (COLUMNS, indent), "\n%s      " % indent,
             "\n%s    ) ]" % indent),
            (TABLES, [part for part in parts if part.is_table], "", " ,\n%s      " % indent, ""),
            (PARTS, [part for part in parts if not (part.is_column or part.is_table)],
             "", " ,\n%s      " % indent, "")):
        if chosen:
            described = [_description(part, prefixes, indent) for part in chosen]
            statements.append("%s %s%s%s" % (key, opening, between.join(described), closing))
    return statements


def _nested_prefixes(parts: List[Part]) -> Dict[str, str]:
    """The prefixes the descriptions of some parts need for naming them."""
    needed: Dict[str, str] = {}
    for part in parts:
        if part.is_column or part.is_table:
            needed[CSVW_PREFIX] = CSVW_NS
        if part.is_table:
            needed[RDFS_PREFIX] = RDFS_NS
        if not (part.is_column or part.is_table):
            needed[FM_PREFIX] = PART_NS
        needed.update(_nested_prefixes(part.inner))
    return needed


def scope_document(scope: Scope) -> Optional[dict]:
    """A scope as dictionaries: its type and name, and the part it is in when it is in one."""
    if scope is None:
        return None
    document = {"type": scope[0], "name": scope[1]}
    if scope_within(scope) is not None:
        document["within"] = scope_document(scope_within(scope))
    return document


def to_turtle(md: Metadata) -> str:
    prefixes = dict(md.used_prefixes())
    parts = part_tree(md.entries)
    for prefix, namespace in _nested_prefixes(parts).items():
        prefixes.setdefault(prefix, namespace)

    out: List[str] = ["@prefix %s: <%s> ." % (p, iri) for p, iri in prefixes.items()]
    out.append("")

    statements = _predicate_objects([e for e in md.entries if e.scope is None], prefixes)
    statements.extend(_part_statements(parts, prefixes, ""))

    if statements:
        out.append("<> " + " ;\n   ".join(statements) + " .")
    return "\n".join(out) + "\n"
