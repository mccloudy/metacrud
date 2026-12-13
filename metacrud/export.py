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
from xml.sax.saxutils import escape, quoteattr

from .model import Entry, MetacrudError, Metadata, FM_PREFIX, Scope, scope_within
from .nested import (CSVW_NS, CSVW_PREFIX, COLUMNS, PART_NS, PARTS, RDFS_NS, RDFS_PREFIX,
                     TABLE_SCHEMA, TABLES, Part, address_of, is_address, names_term, part_tree)
from .xmp import INVALID_XML, RDF_NS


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
    """Write metadata as a JSON document.

    This is the layout ``metacrud list --json`` and ``metacrud export
    --format json`` print: the prefixes, then each entry with its scope,
    key and value.  It is a plain listing, not JSON-LD.

    Args:
        md: The metadata.

    Returns:
        The document as text, indented by two spaces.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("dc:title", ["Harbor survey"])
        >>> print(metacrud.to_json(md))
        {
          "prefixes": {
            "dc": "http://purl.org/dc/elements/1.1/"
          },
          "entries": [
            {
              "scope": null,
              "key": "dc:title",
              "value": "Harbor survey"
            }
          ]
        }
    """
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


def _prefixes(md: Metadata, parts: List[Part]) -> Dict[str, str]:
    """The prefixes an export declares: those in use, and those that name the parts."""
    prefixes = dict(md.used_prefixes())
    for prefix, namespace in _nested_prefixes(parts).items():
        prefixes.setdefault(prefix, namespace)
    return prefixes


def to_turtle(md: Metadata) -> str:
    """Write metadata as RDF in Turtle.

    The file itself is the subject (``<>``).  A value that names a term,
    such as ``unit:M``, is written as that term and any other as text.  The
    columns of a table are described with CSV on the Web terms, in the
    order they are first met; a sheet of a workbook is a table of a group
    of tables; any other part is described with the tool's own terms.

    Args:
        md: The metadata.

    Returns:
        The Turtle document as text.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("dc:title", ["Harbor survey"])
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> print(metacrud.to_turtle(md), end="")
        @prefix dc: <http://purl.org/dc/elements/1.1/> .
        @prefix qudt: <http://qudt.org/schema/qudt/> .
        @prefix unit: <http://qudt.org/vocab/unit/> .
        @prefix csvw: <http://www.w3.org/ns/csvw#> .
        <BLANKLINE>
        <> dc:title "Harbor survey" ;
           csvw:tableSchema [ csvw:column (
              [ csvw:name "depth" ;
                qudt:hasUnit unit:M ]
            ) ] .
    """
    parts = part_tree(md.entries)
    prefixes = _prefixes(md, parts)

    out: List[str] = ["@prefix %s: <%s> ." % (p, iri) for p, iri in prefixes.items()]
    out.append("")

    statements = _predicate_objects([e for e in md.entries if e.scope is None], prefixes)
    statements.extend(_part_statements(parts, prefixes, ""))

    if statements:
        out.append("<> " + " ;\n   ".join(statements) + " .")
    return "\n".join(out) + "\n"


UNWRITABLE = "%s: value has a character XML cannot hold"
_STEP = "  "


class _RdfXml:
    """Writes metadata as an RDF/XML document, statement for statement what
    the Turtle export says."""

    def __init__(self, prefixes: Dict[str, str]) -> None:
        self.prefixes = prefixes

    def document(self, entries: List[Entry], parts: List[Part]) -> str:
        """The whole document: the statements about the file itself, which
        is the empty address, as in the Turtle export."""
        declared = {"rdf": RDF_NS}
        declared.update(self.prefixes)
        spaces = ["xmlns:%s=%s" % (prefix, quoteattr(namespace))
                  for prefix, namespace in declared.items()]
        root = "<rdf:RDF "
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               root + ("\n" + " " * len(root)).join(spaces) + ">"]
        statements = self._properties(entries, _STEP * 2) + self._part_properties(parts, _STEP * 2)
        if statements:
            out.append('%s<rdf:Description rdf:about="">' % _STEP)
            out.extend(statements)
            out.append("%s</rdf:Description>" % _STEP)
        out.append("</rdf:RDF>")
        return "\n".join(out) + "\n"

    def _properties(self, entries: Iterable[Entry], indent: str) -> List[str]:
        """One element for each value: a link for one that names a term or
        is an address, text for any other."""
        return [self._property(entry.key, entry.value, indent) for entry in entries]

    def _property(self, key: str, value: str, indent: str) -> str:
        address = address_of(value, self.prefixes)
        if address is not None:
            return "%s<%s rdf:resource=%s/>" % (indent, key, quoteattr(address))
        return self._text(key, value, indent)

    def _text(self, key: str, value: str, indent: str) -> str:
        """A property whose value is text, kept character for character."""
        if INVALID_XML.search(value):
            raise MetacrudError(UNWRITABLE % key)
        return "%s<%s>%s</%s>" % (indent, key, escape(value, {"\r": "&#13;"}), key)

    def _part_properties(self, parts: List[Part], indent: str) -> List[str]:
        """The properties that lead to the descriptions of some parts: the
        columns as a table schema, sheets as tables, the rest as parts."""
        out: List[str] = []
        columns = [part for part in parts if part.is_column]
        if columns:
            out.extend(self._schema(columns, indent))
        for part in parts:
            if not part.is_column:
                out.extend(self._described(TABLES if part.is_table else PARTS, part, indent))
        return out

    def _schema(self, columns: List[Part], indent: str) -> List[str]:
        """A table schema whose columns are an RDF list, in their order."""
        inner, item = indent + _STEP, indent + _STEP * 2
        out = ['%s<%s rdf:parseType="Resource">' % (indent, TABLE_SCHEMA),
               '%s<%s rdf:parseType="Collection">' % (inner, COLUMNS)]
        for column in columns:
            out.extend(self._described("rdf:Description", column, item, ""))
        out.extend(["%s</%s>" % (inner, COLUMNS), "%s</%s>" % (indent, TABLE_SCHEMA)])
        return out

    def _described(self, element: str, part: Part, indent: str,
                   attribute: str = ' rdf:parseType="Resource"') -> List[str]:
        """An element holding a part's description: what names it, what is
        said about it, and the parts inside it."""
        inner = indent + _STEP
        out = ["%s<%s%s>" % (indent, element, attribute)]
        out.extend(self._text(key, value, inner) for key, value in part.labels())
        out.extend(self._properties(part.entries(), inner))
        out.extend(self._part_properties(part.inner, inner))
        out.append("%s</%s>" % (indent, element))
        return out


def to_rdfxml(md: Metadata) -> str:
    """Write metadata as RDF/XML.

    The statements are those of :func:`to_turtle`.

    Args:
        md: The metadata.

    Returns:
        The RDF/XML document as text.

    Raises:
        MetacrudError: A value has a character XML cannot hold.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("dc:title", ["Harbor survey"])
        >>> print(metacrud.to_rdfxml(md), end="")
        <?xml version="1.0" encoding="UTF-8"?>
        <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                 xmlns:dc="http://purl.org/dc/elements/1.1/">
          <rdf:Description rdf:about="">
            <dc:title>Harbor survey</dc:title>
          </rdf:Description>
        </rdf:RDF>
    """
    parts = part_tree(md.entries)
    writer = _RdfXml(_prefixes(md, parts))
    return writer.document([e for e in md.entries if e.scope is None], parts)
