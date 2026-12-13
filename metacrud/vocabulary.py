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

"""Vocabularies: what the terms of Dublin Core, CSV on the Web and QUDT are,
available offline, and the terms of the local vocabularies an organization
keeps in its own folders.

Each bundled vocabulary is a small JSON index inside the package, generated
from the vocabulary's published files by tools/build_vocabularies.py.  It
records where it came from, its version and its license, then lists the terms:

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

The UCUM codes are under their own license, not QUDT's.  The unit index names
it in `other_licenses`, its notices are in the index's attribution, and its
full text is vocabularies/UCUM-LICENSE.md, which `ucum_license_text` returns.

A local vocabulary is a folder in one of the configured vocabulary folders
(see localvocab.py).  One with the prefix of a bundled vocabulary is used in
its place.

A vocabulary also says which of its terms are keys, and which are the values
of which key.  This module is the only place that knows; everything that
offers keys or values asks here.

Nothing is fetched at run time.  The bundled indexes change only with a release.
"""
from __future__ import annotations

import json
import pkgutil
from collections.abc import Mapping as MappingBase
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

from .config import Config, load_config
from .localvocab import VocabularySource, local_document, local_sources
from .model import MetacrudError, KNOWN_PREFIXES

# The bundled vocabularies whose terms are keys, in the order they are offered.
_BUNDLED_KEYS: Tuple[str, ...] = ("dc", "dcterms", "csvw")
# The bundled vocabularies whose terms are values, each with the keys that take them.
_BUNDLED_VALUES: Dict[str, Tuple[str, ...]] = {
    "unit": ("qudt:hasUnit",),
    "quantitykind": ("qudt:hasQuantityKind",),
    "dcmitype": ("dc:type", "dcterms:type"),
}
_BUNDLED = tuple(sorted(_BUNDLED_KEYS + tuple(_BUNDLED_VALUES)))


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


def _either(document: dict, name: str, older: str, default: Any = "") -> Any:
    """What an index gives under `name`, or under the spelling older indexes used."""
    if name in document:
        return document[name]
    return document.get(older, default)


@dataclass(frozen=True)
class PartLicense:
    """The license of one part of a vocabulary's index that is not under the vocabulary's own."""

    covers: str
    license: str
    license_url: str


class Vocabulary:
    """A vocabulary: its source, version and license, and its terms in name order.

    `path` is the file of a local vocabulary, None for a bundled one.  What
    a local vocabulary does not say about its source or license is ''.
    """

    def __init__(self, document: dict) -> None:
        self.prefix: str = document["prefix"]
        self.namespace: str = document["namespace"]
        self.title: str = document["title"]
        self.path: Optional[str] = document.get("path")
        self.version: str = document.get("version", "")
        self.source: str = document.get("source", "")
        self.license: str = _either(document, "license", "licence")
        self.license_url: str = _either(document, "license_url", "licence_url")
        self.other_licenses: List[PartLicense] = [
            PartLicense(part["covers"], _either(part, "license", "licence"),
                        _either(part, "license_url", "licence_url"))
            for part in _either(document, "other_licenses", "other_licences", ())]
        self.attribution: str = document.get("attribution", "")
        self.terms: List[Term] = [_term(self.prefix, entry) for entry in document["terms"]]
        self._by_name: Dict[str, Term] = {term.name: term for term in self.terms}
        self._keys: Tuple[str, ...] = tuple(document.get("keys", ()))
        self._values: Dict[str, Tuple[str, ...]] = {
            key: tuple(names) for key, names in document.get("values", {}).items()}

    def term(self, name: str) -> Optional[Term]:
        """The term with this name (the part after the prefix), or None."""
        return self._by_name.get(name)

    def keys(self) -> List[Term]:
        """The terms that are keys, in name order."""
        wanted = set(self._keys)
        return [term for term in self.terms if term.name in wanted]

    def is_key(self, name: str) -> bool:
        """Whether the term with this name is one of the vocabulary's keys."""
        return name in self._keys and name in self._by_name

    def value_keys(self) -> List[str]:
        """The keys, of this vocabulary or another, that take terms of this one as values."""
        return list(self._values)

    def values_of(self, key: str) -> List[Term]:
        """The terms offered as values of a key such as "qudt:hasUnit", in name order."""
        wanted = set(self._values.get(key, ()))
        return [term for term in self.terms if term.name in wanted]


def _term(prefix: str, entry: dict) -> Term:
    return Term(
        prefix=prefix,
        name=entry["name"],
        label=entry.get("label", entry["name"]),
        definition=entry.get("definition", ""),
        value=entry.get("value", ""),
        symbol=entry.get("symbol", ""),
        quantity_kinds=tuple(entry.get("quantity_kinds", ())),
        ucum_codes=tuple(entry.get("ucum_codes", ())),
    )


class _LocalPrefixes(MappingBase):
    """The prefixes of the local vocabularies with their addresses.

    A vocabulary's file is read only when its address is asked for.
    """

    def __init__(self, config: Config) -> None:
        self._sources = _local_in_use(config)

    def __getitem__(self, prefix: str) -> str:
        return local_document(self._sources[prefix])["namespace"]

    def __iter__(self) -> Iterator[str]:
        return iter(self._sources)

    def __len__(self) -> int:
        return len(self._sources)


def local_prefixes(config: Optional[Config] = None) -> Mapping[str, str]:
    """The prefixes the local vocabularies make known, each with its address."""
    return _LocalPrefixes(config or load_config())


def local_vocabularies(config: Optional[Config] = None) -> List[VocabularySource]:
    """Every local vocabulary and its folder, in the order the folders are searched."""
    return local_sources(config or load_config())


def vocabulary_names(config: Optional[Config] = None) -> List[str]:
    """The prefixes of the vocabularies there are: the local ones, then the bundled."""
    local = list(_local_in_use(config or load_config()))
    return local + [name for name in _BUNDLED if name not in local]


def load_vocabulary(prefix: str, config: Optional[Config] = None) -> Vocabulary:
    """Return the vocabulary for a prefix such as "dc" or "unit".

    A local vocabulary is used before a bundled one of the same prefix.
    `config` is the configuration to use; without it the current folder's is
    read.  Raises MetacrudError if there is no vocabulary under that prefix,
    or a local one cannot be read.
    """
    name = prefix.rstrip(":")
    local = _local_in_use(config or load_config())
    if name in local:
        return Vocabulary(_with_roles(local_document(local[name])))
    if name not in _BUNDLED:
        raise MetacrudError(_no_vocabulary(name, list(local)))
    return _bundled(name)


def bundled_vocabularies() -> List[Vocabulary]:
    """The vocabularies that come with metacrud, in name order, whatever is configured."""
    return [_bundled(name) for name in _BUNDLED]


def _bundled(name: str) -> Vocabulary:
    document = json.loads(_bundled_text("%s.json" % name, "vocabulary " + name))
    return Vocabulary(_with_roles(document))


def key_vocabularies(config: Optional[Config] = None) -> List[Vocabulary]:
    """The vocabularies that have keys, in the order their keys are offered:
    the local ones, then Dublin Core and CSV on the Web."""
    config = config or load_config()
    local = [load_vocabulary(prefix, config) for prefix in _local_in_use(config)]
    bundled = [load_vocabulary(prefix, config) for prefix in _BUNDLED_KEYS
               if prefix not in _local_in_use(config)]
    return [vocabulary for vocabulary in local + bundled if vocabulary.keys()]


def value_terms(key: str, config: Optional[Config] = None) -> List[Term]:
    """The terms offered as values of a key, from every vocabulary that has some."""
    config = config or load_config()
    local = _local_in_use(config)
    bundled = [name for name, keys in _BUNDLED_VALUES.items()
               if key in keys and name not in local]
    return [term for prefix in list(local) + bundled
            for term in load_vocabulary(prefix, config).values_of(key)]


def value_keys(config: Optional[Config] = None) -> List[str]:
    """The keys some vocabulary offers values for."""
    config = config or load_config()
    local = _local_in_use(config)
    keys = [key for prefix in local for key in load_vocabulary(prefix, config).value_keys()]
    keys.extend(key for name, taken_by in _BUNDLED_VALUES.items() if name not in local
                for key in taken_by)
    return list(dict.fromkeys(keys))


def _local_in_use(config: Config) -> Dict[str, VocabularySource]:
    """The local vocabularies by prefix, without those an earlier one hides."""
    return {source.prefix: source for source in local_sources(config) if not source.hidden_by}


def _with_roles(document: dict) -> dict:
    """An index document that says which terms are keys and which are values.

    One that does not say is taken as the bundled vocabulary of its prefix
    is; failing that, every term is a key.
    """
    if "keys" in document or "values" in document:
        return document
    names = [entry["name"] for entry in document["terms"]]
    takers = _BUNDLED_VALUES.get(document["prefix"])
    if takers is None:
        return dict(document, keys=names)
    return dict(document, values={key: names for key in takers})


def ucum_license_text() -> str:
    """The full UCUM license, under which the UCUM codes of the units are distributed."""
    return _bundled_text("UCUM-LICENSE.md", "UCUM license")


def _bundled_text(filename: str, what: str) -> str:
    try:
        data = pkgutil.get_data(__package__, "vocabularies/" + filename)
    except OSError as exc:
        raise MetacrudError("the bundled %s cannot be read (%s); reinstall metacrud" % (what, exc))
    if data is None:
        raise MetacrudError("the bundled %s cannot be read; reinstall metacrud" % what)
    return data.decode("utf-8")


def _no_vocabulary(name: str, local: List[str]) -> str:
    there = ", ".join(local + [each for each in _BUNDLED if each not in local])
    if name in KNOWN_PREFIXES:
        return ("the terms of %s are not bundled; they are defined at %s (vocabularies: %s)"
                % (name, KNOWN_PREFIXES[name], there))
    return "no vocabulary %r (vocabularies: %s)" % (name, there)


def find_term(key: str, config: Optional[Config] = None) -> Optional[Term]:
    """Look up a prefixed name such as "dc:title" or "unit:DEG_C".

    Returns None when the prefix has no vocabulary or the vocabulary has no
    such term.
    """
    config = config or load_config()
    prefix, colon, name = key.partition(":")
    if not colon or prefix not in vocabulary_names(config):
        return None
    return load_vocabulary(prefix, config).term(name)
