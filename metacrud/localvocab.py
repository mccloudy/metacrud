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

"""Local vocabularies: an organization's own terms, kept in folders on disk.

A vocabulary is a folder inside one of the configured vocabulary folders:

    vocabularies/
        weather/
            weather.ttl
            vocabulary.conf      optional

The folder holds one vocabulary file: Turtle (.ttl), JSON-LD (.jsonld), an
index in metacrud's own JSON form (.json) or a hand-written list
(.vocabulary).  The folder's name is the vocabulary's prefix unless
vocabulary.conf gives another.

Which terms are keys and which are values of which key:

    .vocabulary, .json    the file says so itself
    .ttl, .jsonld         without a vocabulary.conf it is worked out: a
                          property is a key, and the things whose type is a
                          property's rdfs:range are the values of that key.
                          A vocabulary.conf with a [keys] or [values of KEY]
                          section replaces that entirely: only what it names
                          is offered.

vocabulary.conf is in INI form:

    [vocabulary]
    file = weather.ttl
    prefix = wx
    title = Weather team
    namespace = http://example.org/weather/

    [keys]
    terms =
        station
        sensorType

    [values of wx:sensorType]
    type = wx:SensorType
    except = Prototype

    [values of dc:subject]
    under = wx:Phenomenon

In [keys] and [values of KEY], `terms` names terms one to a line, `type`
takes everything of a class, `under` everything below a term in the
hierarchy, and `except` takes names away again.

This module turns such a folder into a document in the form of the bundled
indexes; vocabulary.py makes the Vocabulary.  Nothing is fetched and nothing
is written.
"""
from __future__ import annotations

import configparser
import functools
import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from .config import Config, setting_lines
from .jsonld import read_jsonld
from .model import MetacrudError, KNOWN_PREFIXES, normalize_key
from .rdfterms import OWL, RANGE, STANDARD_PREFIXES, Document, Graph
from .turtle import read_turtle

VOCABULARY_CONF = "vocabulary.conf"
TEXT_EXTENSION = ".vocabulary"
JSON_EXTENSION = ".json"
# The RDF formats, each with the function that reads it.
_RDF_READERS: Dict[str, Callable[[str, str], Document]] = {
    ".ttl": read_turtle,
    ".jsonld": read_jsonld,
}
EXTENSIONS: Tuple[str, ...] = tuple(_RDF_READERS) + (JSON_EXTENSION, TEXT_EXTENSION)

_VOCABULARY_SECTION = "vocabulary"
_KEYS_SECTION = "keys"
_VALUES_SECTION = "values of "
_VOCABULARY_SETTINGS = ("file", "prefix", "title", "namespace")
_CHOICE_SETTINGS = ("terms", "type", "under", "except")

_PREFIX = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
# A line of a .vocabulary file: what it declares, the name, and the words about it.
_TEXT_TERM = re.compile(r"^(key|value)\s+(\S+)\s*(?:=\s*(.*))?$")
_TEXT_VALUES = re.compile(r"^values\s+of\s+(\S+)\s*=\s*(.*)$")


@dataclass(frozen=True)
class VocabularySource:
    """A local vocabulary and where it is.

    Attributes:
        prefix: The prefix its terms are written under.
        folder: The vocabulary's own folder.
        hidden_by: The folder of an earlier vocabulary with the same
            prefix, which is the one used; ``""`` when this one is used.

    Example:
        >>> metacrud.VocabularySource("weather", "/data/vocabularies/weather")
        VocabularySource(prefix='weather', folder='/data/vocabularies/weather', hidden_by='')
    """

    prefix: str
    folder: str
    hidden_by: str = ""


@dataclass(frozen=True)
class _Choice:
    """What one [keys] or [values of KEY] section picks, as written."""

    section: str
    terms: Tuple[str, ...] = ()
    types: Tuple[str, ...] = ()
    under: Tuple[str, ...] = ()
    excluded: Tuple[str, ...] = ()

    def picks(self) -> bool:
        """Whether the section names anything, and does not only take names away."""
        return bool(self.terms or self.types or self.under)


@dataclass
class _Settings:
    """What a vocabulary.conf says; all blank for a folder without one."""

    path: str
    file: str = ""
    prefix: str = ""
    title: str = ""
    namespace: str = ""
    keys: Optional[_Choice] = None
    values: Dict[str, _Choice] = field(default_factory=dict)

    def chooses(self) -> bool:
        """Whether the file says which terms are offered, replacing the guess."""
        return self.keys is not None or bool(self.values)


def local_sources(config: Config) -> List[VocabularySource]:
    """Every local vocabulary, in the order the folders are searched.

    A folder that cannot be read holds nothing.  Raises MetacrudError for a
    vocabulary.conf that cannot be understood.
    """
    found: List[VocabularySource] = []
    used: Dict[str, str] = {}
    for library in config.vocabulary_folders:
        for folder in _vocabulary_folders(library):
            prefix = _prefix_of(folder)
            found.append(VocabularySource(prefix, folder, used.get(prefix, "")))
            used.setdefault(prefix, folder)
    return found


def local_document(source: VocabularySource) -> dict:
    """Read a local vocabulary into a document in the form of the bundled indexes.

    Besides the fields of an index it has `path`, the vocabulary's file, and
    where the vocabulary says so `keys` (the names of the terms that are
    keys) and `values` (for a key, the names of the terms it takes).
    Raises MetacrudError, naming the file at fault.
    """
    settings = _read_settings(source.folder)
    path = _vocabulary_file(source.folder, settings)
    extension = os.path.splitext(path)[1].lower()
    if extension in _RDF_READERS:
        stamps = (_stamp(path), _stamp(settings.path))
        document = dict(_rdf_index(source.folder, path, source.prefix, stamps))
    else:
        _refuse_choices(settings, path)
        document = _json_index(path) if extension == JSON_EXTENSION else _text_index(path)
    document["prefix"] = source.prefix
    document["path"] = path
    document["title"] = settings.title or document.get("title") or source.prefix
    document["namespace"] = settings.namespace or document.get("namespace", "")
    if not document["namespace"]:
        raise MetacrudError("%s: no address for prefix %r" % (path, source.prefix))
    return document


# -- folders ------------------------------------------------------------------
def _vocabulary_folders(library: str) -> List[str]:
    """The folders inside a vocabulary folder that hold a vocabulary, in name order."""
    try:
        names = sorted(os.listdir(library))
    except OSError:
        return []
    folders = [os.path.join(library, name) for name in names]
    return [folder for folder in folders if os.path.isdir(folder) and _holds_vocabulary(folder)]


def _holds_vocabulary(folder: str) -> bool:
    return os.path.isfile(os.path.join(folder, VOCABULARY_CONF)) or bool(_data_files(folder))


def _data_files(folder: str) -> List[str]:
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [name for name in names if os.path.splitext(name)[1].lower() in EXTENSIONS]


def _prefix_of(folder: str) -> str:
    prefix = _read_settings(folder).prefix or os.path.basename(folder)
    if not _PREFIX.match(prefix):
        raise MetacrudError("%s: %r cannot be a prefix" % (folder, prefix))
    return prefix


def _vocabulary_file(folder: str, settings: _Settings) -> str:
    """The vocabulary's file: the one vocabulary.conf names, else the only one there."""
    if settings.file:
        return os.path.join(folder, settings.file)
    files = _data_files(folder)
    if not files:
        raise MetacrudError("%s: no vocabulary file" % folder)
    if len(files) > 1:
        raise MetacrudError("%s: several vocabulary files (%s)" % (folder, ", ".join(files)))
    return os.path.join(folder, files[0])


def _text_of(path: str) -> str:
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return handle.read()
    except OSError as exc:
        raise MetacrudError("%s: %s" % (path, exc.strerror or exc))
    except UnicodeDecodeError:
        raise MetacrudError("%s: not UTF-8 text" % path)


# -- vocabulary.conf ----------------------------------------------------------
def _read_settings(folder: str) -> _Settings:
    path = os.path.join(folder, VOCABULARY_CONF)
    settings = _Settings(path)
    if not os.path.isfile(path):
        return settings
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(_text_of(path), source=path)
    except configparser.Error as exc:
        raise MetacrudError("%s: %s" % (path, str(exc).replace("\n", " ")))
    for section in parser.sections():
        _take_section(settings, section, dict(parser.items(section)))
    return settings


def _take_section(settings: _Settings, section: str, items: Dict[str, str]) -> None:
    if section == _VOCABULARY_SECTION:
        _check_settings(settings.path, section, items, _VOCABULARY_SETTINGS)
        settings.file = items.get("file", "").strip()
        settings.prefix = items.get("prefix", "").strip().rstrip(":")
        settings.title = items.get("title", "").strip()
        settings.namespace = items.get("namespace", "").strip()
    elif section == _KEYS_SECTION:
        settings.keys = _choice(settings.path, section, items)
    elif section.startswith(_VALUES_SECTION):
        key = _section_key(settings.path, section)
        settings.values[key] = _choice(settings.path, section, items)
    else:
        raise MetacrudError("%s: unknown section [%s]" % (settings.path, section))


def _section_key(path: str, section: str) -> str:
    try:
        return normalize_key(section[len(_VALUES_SECTION):])
    except MetacrudError as exc:
        raise MetacrudError("%s: [%s]: %s" % (path, section, exc))


def _check_settings(path: str, section: str, items: Dict[str, str],
                    known: Tuple[str, ...]) -> None:
    for name in items:
        if name not in known:
            raise MetacrudError("%s: unknown setting %r in [%s]" % (path, name, section))


def _choice(path: str, section: str, items: Dict[str, str]) -> _Choice:
    _check_settings(path, section, items, _CHOICE_SETTINGS)
    return _Choice(
        section,
        terms=tuple(setting_lines(items.get("terms", ""))),
        types=tuple(setting_lines(items.get("type", ""))),
        under=tuple(setting_lines(items.get("under", ""))),
        excluded=tuple(setting_lines(items.get("except", ""))),
    )


def _refuse_choices(settings: _Settings, path: str) -> None:
    """A file that lists its own keys and values takes no choosing from outside."""
    if settings.chooses():
        sections = ([settings.keys] if settings.keys else []) + list(settings.values.values())
        section = sections[0].section
        raise MetacrudError("%s: [%s] is for Turtle and JSON-LD; %s says its own keys and values"
                            % (settings.path, section, os.path.basename(path)))


# -- metacrud's JSON index -----------------------------------------------------
def _json_index(path: str) -> dict:
    try:
        document = json.loads(_text_of(path))
    except ValueError as exc:
        raise MetacrudError("%s: not JSON: %s" % (path, exc))
    if not isinstance(document, dict) or not isinstance(document.get("terms"), list):
        raise MetacrudError("%s: not a vocabulary index: no list of terms" % path)
    for entry in document["terms"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise MetacrudError("%s: a term without a name" % path)
        entry.setdefault("label", entry["name"])
    return document


# -- the hand-written list ----------------------------------------------------
class _TextVocabulary:
    """Reads a .vocabulary file line by line."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.title = ""
        self.namespace = ""
        self.terms: Dict[str, dict] = {}
        self.keys: List[str] = []
        self.values: Dict[str, List[str]] = {}
        self._links: List[Tuple[int, str, List[str]]] = []

    def read_line(self, number: int, line: str) -> None:
        text = line.strip()
        if not text or text.startswith("#"):
            return
        term = _TEXT_TERM.match(text)
        link = _TEXT_VALUES.match(text)
        if text.startswith("@namespace "):
            self.namespace = text.split(None, 1)[1].strip()
        elif text.startswith("@title "):
            self.title = text.split(None, 1)[1].strip()
        elif link:
            self._links.append((number, link.group(1), _names(link.group(2))))
        elif term:
            self._declare(number, term.group(1), term.group(2), term.group(3) or "")
        else:
            raise self._error(number, "expected @namespace, @title, key, value or values of")

    def _declare(self, number: int, kind: str, name: str, words: str) -> None:
        if name in self.terms:
            raise self._error(number, "%s is listed twice" % name)
        self.terms[name] = {"name": name, "label": name, "definition": words.strip()}
        if kind == "key":
            self.keys.append(name)

    def finish(self) -> dict:
        """Check the links against the values declared and give the index document."""
        for number, written, names in self._links:
            self.values.setdefault(self._key(number, written), []).extend(
                self._value(number, name) for name in names)
        return {"title": self.title, "namespace": self.namespace,
                "terms": [self.terms[name] for name in sorted(self.terms)],
                "keys": self.keys, "values": self.values}

    def _key(self, number: int, written: str) -> str:
        try:
            return normalize_key(written)
        except MetacrudError as exc:
            raise self._error(number, str(exc))

    def _value(self, number: int, name: str) -> str:
        if name not in self.terms or name in self.keys:
            raise self._error(number, "%s is not listed as a value" % name)
        return name

    def _error(self, number: int, message: str) -> MetacrudError:
        return MetacrudError("%s:%d: %s" % (self.path, number, message))


def _names(text: str) -> List[str]:
    """Names written with commas between them."""
    return [name.strip() for name in text.split(",") if name.strip()]


def _text_index(path: str) -> dict:
    reader = _TextVocabulary(path)
    for number, line in enumerate(_text_of(path).splitlines(), 1):
        reader.read_line(number, line)
    return reader.finish()


# -- Turtle and JSON-LD -------------------------------------------------------
def _stamp(path: str) -> Optional[Tuple[float, int]]:
    """When a file was last changed and how big it is; None when it is not there."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime, status.st_size


class _RdfVocabulary:
    """Picks the keys and values out of an RDF file for one prefix."""

    def __init__(self, path: str, prefix: str, settings: _Settings) -> None:
        self.path = path
        self.prefix = prefix
        self.settings = settings
        reader = _RDF_READERS[os.path.splitext(path)[1].lower()]
        self.document = reader(_text_of(path), path)
        self.graph = Graph(self.document.triples)
        self.namespace = settings.namespace or self.document.namespace(prefix)
        if not self.namespace:
            raise MetacrudError("%s: no address for prefix %r" % (path, prefix))
        self.subjects = [subject for subject in self.graph.subjects()
                         if self._name(subject)]
        self._known = set(self.graph.subjects())

    def index(self) -> dict:
        """The index document: what was chosen, or else what is worked out."""
        keys = self._keys()
        values = self._values(keys)
        if self.settings.chooses():
            listed = set(keys).union(*values.values()) if values else set(keys)
        else:
            listed = {self._name(subject) for subject in self.subjects}
        return {"title": self._title(), "namespace": self.namespace,
                "terms": [self._entry(name) for name in sorted(listed)],
                "keys": keys, "values": values}

    def _name(self, address: str) -> str:
        """The name of a term of this vocabulary; '' for anything else."""
        if address.startswith(self.namespace):
            return address[len(self.namespace):]
        return ""

    def _entry(self, name: str) -> dict:
        address = self.namespace + name
        return {"name": name, "label": self.graph.label(address) or name,
                "definition": self.graph.definition(address)}

    def _title(self) -> str:
        """The vocabulary's own name for itself, where the file gives one."""
        for subject in [self.namespace] + self.graph.members(OWL + "Ontology"):
            if self.graph.label(subject):
                return self.graph.label(subject)
        return ""

    def _properties(self) -> List[str]:
        return [self._name(subject) for subject in self.subjects
                if self.graph.is_property(subject) and _can_be_key(self.prefix,
                                                                   self._name(subject))]

    def _keys(self) -> List[str]:
        choice = self.settings.keys
        if not self.settings.chooses():
            return self._properties()
        if choice is None:
            return []
        return self._chosen(choice, self._properties())

    def _values(self, keys: List[str]) -> Dict[str, List[str]]:
        if not self.settings.chooses():
            return self._guessed_values(keys)
        return {key: self._chosen(choice, None)
                for key, choice in self.settings.values.items()}

    def _guessed_values(self, keys: List[str]) -> Dict[str, List[str]]:
        """For each key with an rdfs:range, the terms whose type is that class."""
        found: Dict[str, List[str]] = {}
        for key in keys:
            members = [name for kind in self.graph.addresses(self.namespace + key, RANGE)
                       for name in self._named(self.graph.members(kind))]
            if members:
                found["%s:%s" % (self.prefix, key)] = list(dict.fromkeys(members))
        return found

    def _named(self, addresses: List[str]) -> List[str]:
        """The names of those addresses that are terms of this vocabulary."""
        return [self._name(address) for address in addresses if self._name(address)]

    def _chosen(self, choice: _Choice, unsaid: Optional[List[str]]) -> List[str]:
        """The names a section picks.  `unsaid` is what it means when it only takes
        names away; None when it must name something."""
        if choice.picks():
            names = [self._term(choice, name) for name in choice.terms]
            for kind in choice.types:
                names.extend(self._named(self.graph.members(self._address(choice, kind))))
            for top in choice.under:
                names.extend(self._named(self._below(choice, top)))
        elif unsaid is None:
            raise MetacrudError("%s: [%s] needs terms, type or under"
                                % (self.settings.path, choice.section))
        else:
            names = list(unsaid)
        excluded = {self._term(choice, name) for name in choice.excluded}
        return [name for name in dict.fromkeys(names) if name not in excluded]

    def _below(self, choice: _Choice, written: str) -> List[str]:
        """Everything under a term, which may be one of another vocabulary."""
        top = self._address(choice, written)
        below = self.graph.under(top)
        if not below and top not in self._known:
            raise self._no_term(choice, written)
        return below

    def _term(self, choice: _Choice, written: str) -> str:
        """The name of a term of this vocabulary as a section writes it; it must exist."""
        name = self._name(self._address(choice, written))
        if not name or self.namespace + name not in self._known:
            raise self._no_term(choice, written)
        return name

    def _no_term(self, choice: _Choice, written: str) -> MetacrudError:
        return MetacrudError("%s: [%s]: no term %s in %s"
                             % (self.settings.path, choice.section, written,
                                os.path.basename(self.path)))

    def _address(self, choice: _Choice, written: str) -> str:
        """The address a name in a section stands for: bare names are this vocabulary's."""
        if written.startswith("<") and written.endswith(">"):
            return written[1:-1]
        prefix, colon, name = written.partition(":")
        if not colon:
            return self.namespace + written
        if prefix == self.prefix:
            return self.namespace + name
        for prefixes in (dict(self.document.prefixes), STANDARD_PREFIXES, KNOWN_PREFIXES):
            if prefix in prefixes:
                return prefixes[prefix] + name
        raise MetacrudError("%s: [%s]: unknown prefix %r"
                            % (self.settings.path, choice.section, prefix))


def _can_be_key(prefix: str, name: str) -> bool:
    try:
        normalize_key("%s:%s" % (prefix, name))
    except MetacrudError:
        return False
    return True


@functools.lru_cache(maxsize=16)
def _rdf_index(folder: str, path: str, prefix: str,
               stamps: Tuple[Optional[Tuple[float, int]], ...]) -> dict:
    """The index document of an RDF vocabulary.  It is not to be changed.

    `stamps` are the times and sizes of the vocabulary's file and of its
    vocabulary.conf, so that a vocabulary read before is read again only
    when one of them has changed.
    """
    return _RdfVocabulary(path, prefix, _read_settings(folder)).index()
