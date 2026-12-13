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

"""A reader for JSON-LD, the JSON form of RDF vocabularies.

It reads documents whose `@context` is written in the file: prefixes, terms
with an `@id`, `@type`, `@container` or `@language`, `@vocab` and `@base`,
and other names for the keywords (`"id": "@id"`).  A context given as an
address is refused, because nothing is ever fetched.  `@reverse` is not read.

    document = read_jsonld(text, "weather.jsonld")
    document.triples     (subject, predicate, object) statements
    document.prefixes    the prefixes the context declares
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .model import MetacrudError
from .rdfterms import TYPE, XSD, Document, Literal, Node, Triple, list_statements

_NAMESPACE_ENDS = ("/", "#", ":")


def read_jsonld(text: str, source: str) -> Document:
    """Read the text of a JSON-LD file.  `source` is its name, for error messages.

    Raises MetacrudError, naming the file, for text that is not JSON and for
    JSON-LD this reader does not handle.
    """
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise MetacrudError("%s: not JSON: %s" % (source, exc))
    reader = _Reader(source)
    for node in _listed(data):
        reader.node(node, _Context(source))
    return Document(tuple(reader.triples), tuple(reader.prefixes.items()))


class _Context:
    """What the names in a JSON-LD object stand for."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.definitions: Dict[str, object] = {}
        self.vocab = ""
        self.base = ""
        self.language = ""

    def extended(self, local: object) -> "_Context":
        """This context with a further `@context` value applied on top."""
        context = _Context(self.source)
        context.definitions = dict(self.definitions)
        context.vocab, context.base, context.language = self.vocab, self.base, self.language
        for part in _listed(local):
            context._apply(part)
        return context

    def _apply(self, part: object) -> None:
        if isinstance(part, str):
            raise MetacrudError("%s: context %s is an address, and nothing is fetched"
                                % (self.source, part))
        if not isinstance(part, dict):
            raise MetacrudError("%s: @context is not an object" % self.source)
        for name, value in part.items():
            self._define(name, value)

    def _define(self, name: str, value: object) -> None:
        if name == "@vocab":
            self.vocab = value if isinstance(value, str) else ""
        elif name == "@base":
            self.base = value if isinstance(value, str) else ""
        elif name == "@language":
            self.language = value if isinstance(value, str) else ""
        elif name.startswith("@"):
            return
        elif isinstance(value, dict) and "@reverse" in value:
            raise MetacrudError("%s: @reverse in the context is not read" % self.source)
        elif value is None:
            self.definitions.pop(name, None)
        else:
            self.definitions[name] = value

    def prefixes(self) -> Dict[str, str]:
        """The names that stand for the start of an address."""
        found = {name: self._term(name, ()) for name in self.definitions}
        return {name: address for name, address in found.items()
                if address.endswith(_NAMESPACE_ENDS)}

    def name(self, key: str) -> str:
        """The keyword or address a name of an object stands for; '' when it has none."""
        return key if key.startswith("@") else self.expand(key, True)

    def expand(self, value: str, as_term: bool) -> str:
        """The address a string stands for.

        `as_term` is for a property or a type, which may be a name of the
        context or belong to `@vocab`; otherwise the string is the address
        of a thing, relative to `@base`.  '' for a name that stands for nothing.
        """
        if value.startswith("@"):
            return value
        if as_term and value in self.definitions:
            return self._term(value, ())
        prefix, colon, rest = value.partition(":")
        if colon:
            return self._compact(value, prefix, rest, ())
        if as_term:
            return self.vocab + value if self.vocab else ""
        return urljoin(self.base, value) if self.base else value

    def _compact(self, value: str, prefix: str, rest: str, seen: Tuple[str, ...]) -> str:
        """A string with a colon: an address, or a prefix of the context and a name."""
        if prefix != "_" and prefix in self.definitions and prefix not in seen \
                and not rest.startswith("//"):
            return self._term(prefix, seen) + rest
        return value

    def _term(self, term: str, seen: Tuple[str, ...]) -> str:
        """The address a name of the context is defined as."""
        ident = self._setting(term, "@id") or term
        seen = seen + (term,)
        if ident.startswith("@"):
            return ident
        if ident in self.definitions and ident not in seen:
            return self._term(ident, seen)
        prefix, colon, rest = ident.partition(":")
        if colon:
            return self._compact(ident, prefix, rest, seen)
        return self.vocab + ident if self.vocab else ""

    def _setting(self, term: str, setting: str) -> str:
        """One setting of a name's definition, '' when it has none."""
        definition = self.definitions.get(term)
        if isinstance(definition, str):
            return definition if setting == "@id" else ""
        if isinstance(definition, dict) and isinstance(definition.get(setting), str):
            return definition[setting]
        return ""

    def kind(self, term: str) -> str:
        """What the values of a name are: '@id', '@vocab', the address of a type, or ''."""
        kind = self._setting(term, "@type")
        return kind if kind.startswith("@") else (self.expand(kind, True) if kind else "")

    def container(self, term: str) -> str:
        return self._setting(term, "@container")

    def language_of(self, term: str) -> str:
        """The language of a name's plain text values."""
        definition = self.definitions.get(term)
        if isinstance(definition, dict) and "@language" in definition:
            return definition["@language"] or ""
        return self.language

    def keywords(self, item: dict) -> Dict[str, object]:
        """The keywords an object uses, under their own names, with their values."""
        named = {self.name(key): value for key, value in item.items()}
        return {name: value for name, value in named.items() if name.startswith("@")}


class _Reader:
    """Turns the objects of a JSON-LD document into triples."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.triples: List[Triple] = []
        self.prefixes: Dict[str, str] = {}
        self._blanks = 0

    def node(self, item: object, context: _Context) -> str:
        """Read an object that describes a thing; returns the thing's address."""
        if not isinstance(item, dict):
            raise MetacrudError("%s: expected an object, found %s"
                                % (self.source, json.dumps(item)[:40]))
        if "@context" in item:
            context = context.extended(item["@context"])
            self.prefixes.update(context.prefixes())
        ident = context.keywords(item).get("@id")
        subject = context.expand(ident, False) if isinstance(ident, str) else self._new_blank()
        for key, value in item.items():
            self._member(subject, key, value, context)
        return subject

    def _member(self, subject: str, key: str, value: object, context: _Context) -> None:
        name = context.name(key)
        if name == "@type":
            for each in _listed(value):
                self._type(subject, each, context)
        elif name == "@graph":
            for each in _listed(value):
                self.node(each, context)
        elif name == "@reverse":
            raise MetacrudError("%s: @reverse is not read" % self.source)
        elif name and not name.startswith("@"):
            self._property(subject, name, key, value, context)

    def _type(self, subject: str, value: object, context: _Context) -> None:
        kind = context.expand(value, True) if isinstance(value, str) else ""
        if kind:
            self.triples.append((subject, TYPE, kind))

    def _property(self, subject: str, predicate: str, key: str, value: object,
                  context: _Context) -> None:
        if context.container(key) == "@language" and isinstance(value, dict):
            for language, texts in value.items():
                tag = "" if language.startswith("@") else language
                for text in _listed(texts):
                    self.triples.append((subject, predicate, Literal(str(text), language=tag)))
            return
        if context.container(key) == "@list":
            value = {"@list": value}
        for each in _flattened(value, context):
            found = self._value(each, key, context)
            if found is not None:
                self.triples.append((subject, predicate, found))

    def _value(self, item: object, key: str, context: _Context) -> Optional[Node]:
        """One value of a property as the object of a statement; None for no value."""
        if item is None:
            return None
        if isinstance(item, bool):
            return Literal("true" if item else "false", datatype=XSD + "boolean")
        if isinstance(item, int):
            return Literal(str(item), datatype=XSD + "integer")
        if isinstance(item, float):
            return Literal(repr(item), datatype=XSD + "double")
        if isinstance(item, str):
            return self._string(item, key, context)
        if isinstance(item, dict):
            return self._object(item, key, context)
        raise MetacrudError("%s: a list inside a list is not read" % self.source)

    def _string(self, text: str, key: str, context: _Context) -> Node:
        kind = context.kind(key)
        if kind == "@id":
            return context.expand(text, False)
        if kind == "@vocab":
            return context.expand(text, True) or context.expand(text, False)
        if kind:
            return Literal(text, datatype=kind)
        return Literal(text, language=context.language_of(key))

    def _object(self, item: dict, key: str, context: _Context) -> Optional[Node]:
        keywords = context.keywords(item)
        if "@value" in keywords:
            return self._literal(keywords, context)
        if "@list" in keywords:
            return self._list(_listed(keywords["@list"]), key, context)
        return self.node(item, context)

    def _literal(self, keywords: Dict[str, object], context: _Context) -> Optional[Node]:
        value = keywords["@value"]
        language = keywords.get("@language")
        kind = keywords.get("@type")
        if isinstance(kind, str):
            return Literal(str(value), datatype=context.expand(kind, True))
        if isinstance(value, str):
            return Literal(value, language=language if isinstance(language, str) else "")
        return self._value(value, "", context)

    def _list(self, items: List[object], key: str, context: _Context) -> str:
        values = [self._value(item, key, context) for item in items]
        present = [value for value in values if value is not None]
        head, statements = list_statements(present, [self._new_blank() for _ in present])
        self.triples.extend(statements)
        return head

    def _new_blank(self) -> str:
        self._blanks += 1
        return "_:metacrud%d" % self._blanks


def _listed(value: object) -> List[object]:
    """A value that may be one thing or a list of things, as a list."""
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def _flattened(value: object, context: _Context) -> List[object]:
    """The values of a property, with any `@set` wrapper taken off."""
    found: List[object] = []
    for item in _listed(value):
        inner = context.keywords(item).get("@set") if isinstance(item, dict) else None
        found.extend(_listed(inner) if inner is not None else [item])
    return found
