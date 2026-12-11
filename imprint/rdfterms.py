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

"""What an RDF file says about its terms: which are properties, what each is
called, what it means, and how the terms are related.

The Turtle and JSON-LD readers both give a `Document`: the statements of the
file as triples and the prefixes it declares.  `Graph` answers the questions a
vocabulary needs answered from those triples.  Nothing here knows about keys
or values; that is decided in localvocab.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Set, Tuple, Union

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
XSD = "http://www.w3.org/2001/XMLSchema#"
DC = "http://purl.org/dc/elements/1.1/"
DCTERMS = "http://purl.org/dc/terms/"

# Prefixes usable in a settings file whether or not the vocabulary declares them.
STANDARD_PREFIXES: Dict[str, str] = {"rdf": RDF, "rdfs": RDFS, "owl": OWL, "skos": SKOS}

TYPE = RDF + "type"
RANGE = RDFS + "range"
_FIRST = RDF + "first"
_REST = RDF + "rest"
_NIL = RDF + "nil"

# The types that make a term a property, and so a key.
_PROPERTY_TYPES = frozenset((
    RDF + "Property",
    OWL + "ObjectProperty",
    OWL + "DatatypeProperty",
    OWL + "AnnotationProperty",
    OWL + "FunctionalProperty",
))
# A term given one of these is a property even where the file does not say so.
_PROPERTY_SIGNS = (RANGE, RDFS + "domain", RDFS + "subPropertyOf")

# Where a term's name and meaning are looked for, the preferred first.
_LABELS = (RDFS + "label", SKOS + "prefLabel", DCTERMS + "title", DC + "title")
_DEFINITIONS = (SKOS + "definition", RDFS + "comment", DCTERMS + "description",
                DC + "description")
# A term is under another when one of these points from it to the other...
_UP = (SKOS + "broader", SKOS + "broaderTransitive", RDFS + "subClassOf")
# ...or one of these points the other way.
_DOWN = (SKOS + "narrower", SKOS + "narrowerTransitive")


@dataclass(frozen=True)
class Literal:
    """A piece of text or a number in an RDF file, with its language or type."""

    text: str
    language: str = ""
    datatype: str = ""


# The object of a statement: an address (or a blank node's label), or a literal.
Node = Union[str, Literal]
Triple = Tuple[str, str, Node]


@dataclass(frozen=True)
class Document:
    """An RDF file as read: its statements, and the prefixes it declares."""

    triples: Tuple[Triple, ...]
    prefixes: Tuple[Tuple[str, str], ...] = ()

    def namespace(self, prefix: str) -> str:
        """The address the file gives a prefix, or '' when it declares none."""
        return dict(self.prefixes).get(prefix, "")


class Graph:
    """The statements of an RDF file, arranged so that they can be asked about."""

    def __init__(self, triples: Sequence[Triple]) -> None:
        self._about: Dict[str, Dict[str, List[Node]]] = {}
        self._children: Dict[str, List[str]] = {}
        self._instances: Dict[str, List[str]] = {}
        for subject, predicate, value in triples:
            self._about.setdefault(subject, {}).setdefault(predicate, []).append(value)
        for subject, predicate, value in triples:
            self._relate(subject, predicate, value)

    def _relate(self, subject: str, predicate: str, value: Node) -> None:
        if isinstance(value, Literal):
            return
        if predicate in _UP:
            self._children.setdefault(value, []).append(subject)
        elif predicate in _DOWN:
            self._children.setdefault(subject, []).append(value)
        elif predicate == TYPE:
            self._instances.setdefault(value, []).append(subject)

    def subjects(self) -> List[str]:
        """Everything the file says something about, in the order it first appears."""
        return list(self._about)

    def values(self, subject: str, predicate: str) -> List[Node]:
        """What the file gives a subject for one property."""
        return self._about.get(subject, {}).get(predicate, [])

    def addresses(self, subject: str, predicate: str) -> List[str]:
        """The values of a property that are addresses and not literals."""
        return [value for value in self.values(subject, predicate)
                if not isinstance(value, Literal)]

    def is_property(self, subject: str) -> bool:
        """Whether the file makes this a property: by its type, or by using it as one."""
        if _PROPERTY_TYPES.intersection(self.addresses(subject, TYPE)):
            return True
        said = self._about.get(subject, {})
        return any(sign in said for sign in _PROPERTY_SIGNS)

    def label(self, subject: str) -> str:
        """The term's name in words, in English where the file has it."""
        return _best_text(self._texts(subject, _LABELS))

    def definition(self, subject: str) -> str:
        """What the term means, in English where the file has it, on one line."""
        return " ".join(_best_text(self._texts(subject, _DEFINITIONS)).split())

    def _texts(self, subject: str, predicates: Iterable[str]) -> List[Literal]:
        for predicate in predicates:
            found = [value for value in self.values(subject, predicate)
                     if isinstance(value, Literal)]
            if found:
                return found
        return []

    def members(self, kind: str) -> List[str]:
        """Everything whose type is this class or a class under it."""
        found: List[str] = []
        for each in [kind] + self.under(kind):
            found.extend(self._instances.get(each, []))
        return list(dict.fromkeys(found))

    def under(self, subject: str) -> List[str]:
        """Everything below a term in the hierarchy, however far down, without the term."""
        found: List[str] = []
        seen: Set[str] = {subject}
        waiting = [subject]
        while waiting:
            for child in self._children.get(waiting.pop(0), []):
                if child not in seen:
                    seen.add(child)
                    found.append(child)
                    waiting.append(child)
        return found


def list_statements(items: Sequence[Node], nodes: Sequence[str]) -> Tuple[str, List[Triple]]:
    """An RDF list: the node it starts at, and the statements that chain it together.

    `nodes` are blank nodes to hang the items on, one for each item.
    """
    head = _NIL
    statements: List[Triple] = []
    for item, node in zip(reversed(items), reversed(nodes)):
        statements.append((node, _FIRST, item))
        statements.append((node, _REST, head))
        head = node
    return head, statements


def _best_text(texts: List[Literal]) -> str:
    """Of several texts, the English one, else the one in no language, else the first."""
    for wanted in (_is_english, _has_no_language):
        for text in texts:
            if wanted(text):
                return text.text
    return texts[0].text if texts else ""


def _is_english(text: Literal) -> bool:
    return text.language.lower().split("-")[0] == "en"


def _has_no_language(text: Literal) -> bool:
    return not text.language
