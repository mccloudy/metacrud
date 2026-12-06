"""Bundled vocabularies: what the terms of Dublin Core, CSV on the Web and QUDT
are, available offline.

Each bundled vocabulary is a small JSON index inside the package, generated
from the vocabulary's published files by tools/build_vocabularies.py.  It
records where it came from, its version and its licence, then lists the terms:

    dc, dcterms           the properties, each with a label, a definition and the
                          kind of value it expects ("text", "date", "resource",
                          or "" where the vocabulary does not say)
    csvw                  the CSV on the Web properties, each with a label and a
                          definition
    unit, quantitykind    QUDT units and quantity kinds, each with a label, a
                          symbol where there is one, and for a unit the quantity
                          kinds it measures

Nothing is fetched at run time.  The indexes change only with a release.
"""
from __future__ import annotations

import json
import pkgutil
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .model import ImprintError, KNOWN_PREFIXES

_BUNDLED = ("csvw", "dc", "dcterms", "quantitykind", "unit")


@dataclass(frozen=True)
class Term:
    """One term of a vocabulary.  Fields the vocabulary does not supply are empty."""

    prefix: str
    name: str
    label: str
    definition: str = ""
    value: str = ""
    symbol: str = ""
    quantity_kinds: Tuple[str, ...] = ()

    def key(self) -> str:
        """The term as it is written in a key or a value, such as "dc:title"."""
        return "%s:%s" % (self.prefix, self.name)


class Vocabulary:
    """A bundled vocabulary: its source, version and licence, and its terms in name order."""

    def __init__(self, document: dict) -> None:
        self.prefix: str = document["prefix"]
        self.namespace: str = document["namespace"]
        self.title: str = document["title"]
        self.version: str = document["version"]
        self.source: str = document["source"]
        self.licence: str = document["licence"]
        self.licence_url: str = document["licence_url"]
        self.attribution: str = document["attribution"]
        self.terms: List[Term] = [_term(self.prefix, entry) for entry in document["terms"]]
        self._by_name: Dict[str, Term] = {term.name: term for term in self.terms}

    def term(self, name: str) -> Optional[Term]:
        """The term with this name (the part after the prefix), or None."""
        return self._by_name.get(name)


def _term(prefix: str, entry: dict) -> Term:
    return Term(
        prefix=prefix,
        name=entry["name"],
        label=entry["label"],
        definition=entry.get("definition", ""),
        value=entry.get("value", ""),
        symbol=entry.get("symbol", ""),
        quantity_kinds=tuple(entry.get("quantity_kinds", ())),
    )


def vocabulary_names() -> List[str]:
    """The prefixes of the bundled vocabularies."""
    return list(_BUNDLED)


def load_vocabulary(prefix: str) -> Vocabulary:
    """Return the bundled vocabulary for a prefix such as "dc" or "unit".

    Raises ImprintError if no vocabulary is bundled under that prefix.
    """
    name = prefix.rstrip(":")
    if name not in _BUNDLED:
        raise ImprintError(_not_bundled(name))
    try:
        data = pkgutil.get_data(__package__, "vocabularies/%s.json" % name)
    except OSError as exc:
        raise ImprintError("the bundled vocabulary %s cannot be read (%s); "
                           "reinstall imprint" % (name, exc))
    if data is None:
        raise ImprintError("the bundled vocabulary %s cannot be read; reinstall imprint" % name)
    return Vocabulary(json.loads(data.decode("utf-8")))


def _not_bundled(name: str) -> str:
    bundled = ", ".join(_BUNDLED)
    if name in KNOWN_PREFIXES:
        return ("the terms of %s are not bundled; they are defined at %s (bundled: %s)"
                % (name, KNOWN_PREFIXES[name], bundled))
    return "no vocabulary %r is bundled (bundled: %s)" % (name, bundled)


def find_term(key: str) -> Optional[Term]:
    """Look up a prefixed name such as "dc:title" or "unit:DEG_C".

    Returns None when the prefix has no bundled vocabulary or the vocabulary
    has no such term.
    """
    prefix, colon, name = key.partition(":")
    if not colon or prefix not in _BUNDLED:
        return None
    return load_vocabulary(prefix).term(name)
