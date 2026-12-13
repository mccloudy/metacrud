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

"""A reader for Turtle, the usual file format of RDF vocabularies.

It reads what vocabularies are written in: prefix and base lines, addresses
and prefixed names, `a`, `;` and `,`, text with a language or a type, numbers,
true and false, blank nodes and lists.  It does not read TriG graphs or
quoted statements.  What it does not understand is an error naming the file
and the line, never a guess.

    document = read_turtle(text, "weather.ttl")
    document.triples     (subject, predicate, object) statements
    document.prefixes    the prefixes the file declares
"""
from __future__ import annotations

import re
from typing import Dict, List, Match
from urllib.parse import urljoin

from .model import MetacrudError
from .rdfterms import TYPE, XSD, Document, Literal, Node, Triple, list_statements

_TOKEN = re.compile(r"""
    (?P<space>[ \t\r\n]+|\#[^\n]*)
  | (?P<iri><(?:[^\x00-\x20<>"{}|^`\\]|\\u[0-9A-Fa-f]{4}|\\U[0-9A-Fa-f]{8})*>)
  | (?P<long>\"\"\"(?:[^"\\]|\\.|"(?!""))*\"\"\"|'''(?:[^'\\]|\\.|'(?!''))*''')
  | (?P<string>"(?:[^"\\\n\r]|\\.)*"|'(?:[^'\\\n\r]|\\.)*')
  | (?P<at>@[A-Za-z]+(?:-[A-Za-z0-9]+)*)
  | (?P<typed>\^\^)
  | (?P<number>[+-]?(?:\d*\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?))
  | (?P<blank>_:\w(?:[\w\-.]*[\w\-])?)
  | (?P<name>(?:[A-Za-z](?:[\w\-.]*[\w\-])?)?:
        (?:(?:[\w:%\-]|\\.)(?:(?:[\w:%\-.]|\\.)*(?:[\w:%\-]|\\.))?)?)
  | (?P<word>[A-Za-z]+)
  | (?P<mark>[.;,\[\]()])
""", re.VERBOSE | re.DOTALL)

_END = "end"
_ESCAPE = re.compile(r"\\(u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)", re.DOTALL)
_BAD_ESCAPE = re.compile(r"""\\(?!u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|[tbnrf"'\\])""", re.DOTALL)
_ESCAPED: Dict[str, str] = {"t": "\t", "b": "\b", "n": "\n", "r": "\r", "f": "\f"}
_LOCAL_ESCAPE = re.compile(r"\\(.)")


def read_turtle(text: str, source: str) -> Document:
    """Read the text of a Turtle file.  `source` is its name, for error messages.

    Raises MetacrudError, naming the file and the line, for anything that is
    not Turtle or that this reader does not handle.
    """
    reader = _Reader(text, source)
    reader.read()
    return Document(tuple(reader.triples), tuple(reader.prefixes.items()))


class _Reader:
    """Reads one Turtle text, token by token, into triples."""

    def __init__(self, text: str, source: str) -> None:
        self.text = text
        self.source = source
        self.prefixes: Dict[str, str] = {}
        self.base = ""
        self.triples: List[Triple] = []
        self._blanks = 0
        self._next = 0
        self._start = 0
        self.kind = _END
        self.token = ""
        self._advance()

    def read(self) -> None:
        while self.kind != _END:
            self._statement()

    # -- tokens ---------------------------------------------------------------
    def _advance(self) -> None:
        """Move to the next token that is not space or a comment."""
        while True:
            self._start = self._next
            if self._next >= len(self.text):
                self.kind, self.token = _END, ""
                return
            match = _TOKEN.match(self.text, self._next)
            if match is None:
                raise self._error("unexpected %r" % self.text[self._next])
            self._next = match.end()
            if match.lastgroup != "space":
                self.kind, self.token = str(match.lastgroup), match.group()
                return

    def _at(self, kind: str, token: str) -> bool:
        return self.kind == kind and self.token == token

    def _expect(self, mark: str) -> None:
        if not self._at("mark", mark):
            raise self._unexpected("expected %r" % mark)
        self._advance()

    def _unexpected(self, wanted: str) -> MetacrudError:
        found = "end of file" if self.kind == _END else repr(self.token)
        return self._error("%s, found %s" % (wanted, found))

    def _error(self, message: str) -> MetacrudError:
        line = self.text.count("\n", 0, self._start) + 1
        return MetacrudError("%s:%d: %s" % (self.source, line, message))

    # -- statements -----------------------------------------------------------
    def _statement(self) -> None:
        if self.kind == "at" and self.token in ("@prefix", "@base"):
            self._directive(self.token[1:])
            self._expect(".")
        elif self.kind == "word" and self.token.upper() in ("PREFIX", "BASE"):
            self._directive(self.token.lower())
        else:
            self._triples()
            self._expect(".")

    def _directive(self, name: str) -> None:
        self._advance()
        if name == "base":
            self.base = self._address()
            return
        if self.kind != "name" or not self.token.endswith(":"):
            raise self._unexpected("expected a prefix such as 'ex:'")
        prefix = self.token[:-1]
        self._advance()
        self.prefixes[prefix] = self._address()

    def _address(self) -> str:
        if self.kind != "iri":
            raise self._unexpected("expected an address in <>")
        return self._iri()

    def _triples(self) -> None:
        if self._at("mark", "["):
            subject = self._blank_with_properties()
            if not self._at("mark", "."):
                self._predicates(subject)
            return
        self._predicates(self._subject())

    def _predicates(self, subject: str) -> None:
        self._predicate(subject)
        while self._at("mark", ";"):
            self._advance()
            if not (self.kind == "mark" and self.token in ".;]"):
                self._predicate(subject)

    def _predicate(self, subject: str) -> None:
        verb = self._verb()
        self.triples.append((subject, verb, self._object()))
        while self._at("mark", ","):
            self._advance()
            self.triples.append((subject, verb, self._object()))

    def _verb(self) -> str:
        if self._at("word", "a"):
            self._advance()
            return TYPE
        if self.kind not in ("iri", "name"):
            raise self._unexpected("expected a property")
        return self._iri()

    # -- terms ----------------------------------------------------------------
    def _subject(self) -> str:
        if self.kind in ("iri", "name"):
            return self._iri()
        if self.kind == "blank":
            return self._blank_label()
        if self._at("mark", "("):
            return self._collection()
        raise self._unexpected("expected a subject")

    def _object(self) -> Node:
        if self.kind in ("string", "long"):
            return self._text()
        if self.kind == "number":
            return self._number()
        if self.kind == "word" and self.token in ("true", "false"):
            return self._plain(XSD + "boolean")
        if self._at("mark", "["):
            return self._blank_with_properties()
        if self.kind in ("iri", "name", "blank") or self._at("mark", "("):
            return self._subject()
        raise self._unexpected("expected a value")

    def _iri(self) -> str:
        """The address the current token stands for; moves past it."""
        token = self.token
        if self.kind == "iri":
            self._check_escapes(token)
            address = urljoin(self.base, _ESCAPE.sub(_unescaped, token[1:-1]))
        else:
            prefix, _, local = token.partition(":")
            if prefix not in self.prefixes:
                raise self._error("prefix %r is not declared" % prefix)
            address = self.prefixes[prefix] + _LOCAL_ESCAPE.sub(r"\1", local)
        self._advance()
        return address

    def _blank_label(self) -> str:
        label = self.token
        self._advance()
        return label

    def _new_blank(self) -> str:
        self._blanks += 1
        return "_:metacrud%d" % self._blanks

    def _blank_with_properties(self) -> str:
        self._advance()
        node = self._new_blank()
        if not self._at("mark", "]"):
            self._predicates(node)
        self._expect("]")
        return node

    def _collection(self) -> str:
        """A list in round brackets, as the chain of first and rest statements it stands for."""
        self._advance()
        items: List[Node] = []
        while not self._at("mark", ")"):
            if self.kind == _END:
                raise self._unexpected("expected ')'")
            items.append(self._object())
        self._advance()
        head, statements = list_statements(items, [self._new_blank() for _ in items])
        self.triples.extend(statements)
        return head

    def _text(self) -> Literal:
        quotes = 3 if self.kind == "long" else 1
        self._check_escapes(self.token)
        text = _ESCAPE.sub(_unescaped, self.token[quotes:-quotes])
        self._advance()
        if self.kind == "at":
            language = self.token[1:]
            self._advance()
            return Literal(text, language=language)
        if self.kind == "typed":
            self._advance()
            if self.kind not in ("iri", "name"):
                raise self._unexpected("expected a type after ^^")
            return Literal(text, datatype=self._iri())
        return Literal(text)

    def _number(self) -> Literal:
        if "e" in self.token.lower():
            return self._plain(XSD + "double")
        return self._plain(XSD + ("decimal" if "." in self.token else "integer"))

    def _plain(self, datatype: str) -> Literal:
        literal = Literal(self.token, datatype=datatype)
        self._advance()
        return literal

    def _check_escapes(self, token: str) -> None:
        bad = _BAD_ESCAPE.search(token)
        if bad:
            raise self._error("bad escape %r" % token[bad.start():bad.start() + 2])


def _unescaped(match: Match[str]) -> str:
    """The character an escape in a string or an address stands for."""
    escape = match.group(1)
    if len(escape) > 1:
        return chr(int(escape[1:], 16))
    return _ESCAPED.get(escape, escape)
