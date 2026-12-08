"""Bundled vocabularies: what the terms of Dublin Core, CSV on the Web and QUDT
are, available offline.

Each bundled vocabulary is a small JSON index inside the package, generated
from the vocabulary's published files by tools/build_vocabularies.py.  It
records where it came from, its version and its licence, then lists the terms:

    dc, dcterms           the properties, each with a label, a definition and the
                          kind of value it expects ("text", "date", "resource",
                          or "" where the vocabulary does not say)
    dcmitype              the DCMI document types ("Dataset", "Image"), each with
                          a label and a definition; they are values, not keys
    csvw                  the CSV on the Web properties, each with a label and a
                          definition
    unit, quantitykind    QUDT units and quantity kinds, each with a label, a
                          symbol where there is one, and for a unit the quantity
                          kinds it measures and its UCUM codes

The UCUM codes are under their own licence, not QUDT's.  The unit index names
it in `other_licences`, its notices are in the index's attribution, and its
full text is vocabularies/UCUM-LICENSE.md, which `ucum_licence_text` returns.

Nothing is fetched at run time.  The indexes change only with a release.
"""
from __future__ import annotations

import json
import pkgutil
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .model import ImprintError, KNOWN_PREFIXES

_BUNDLED = ("csvw", "dc", "dcmitype", "dcterms", "quantitykind", "unit")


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
    ucum_codes: Tuple[str, ...] = ()

    def key(self) -> str:
        """The term as it is written in a key or a value, such as "dc:title"."""
        return "%s:%s" % (self.prefix, self.name)


@dataclass(frozen=True)
class PartLicence:
    """The licence of one part of a vocabulary's index that is not under the vocabulary's own."""

    covers: str
    licence: str
    licence_url: str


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
        self.other_licences: List[PartLicence] = [
            PartLicence(part["covers"], part["licence"], part["licence_url"])
            for part in document.get("other_licences", ())]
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
        ucum_codes=tuple(entry.get("ucum_codes", ())),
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
    return Vocabulary(json.loads(_bundled_text("%s.json" % name, "vocabulary " + name)))


def ucum_licence_text() -> str:
    """The full UCUM licence, under which the UCUM codes of the units are distributed."""
    return _bundled_text("UCUM-LICENSE.md", "UCUM licence")


def _bundled_text(filename: str, what: str) -> str:
    try:
        data = pkgutil.get_data(__package__, "vocabularies/" + filename)
    except OSError as exc:
        raise ImprintError("the bundled %s cannot be read (%s); reinstall imprint" % (what, exc))
    if data is None:
        raise ImprintError("the bundled %s cannot be read; reinstall imprint" % what)
    return data.decode("utf-8")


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
