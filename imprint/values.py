"""Known values: what can be offered as the value of a key.

A few keys take their value from a fixed list:

    qudt:hasUnit            the QUDT units ("unit:DEG_C"); for a column that
                            has a quantity kind, the units of that kind first
    qudt:hasQuantityKind    the QUDT quantity kinds ("quantitykind:Temperature")
    csvw:datatype           the data types of CSV on the Web ("decimal")
    dc:type, dcterms:type   the DCMI document types ("dcmitype:Dataset")
    dc:format,              the media type of the file itself ("text/csv"),
    dcterms:format          where its extension is a well-known one

This is the only place that says which key takes which values.  Shell
completion, `imprint terms` and the window all ask here.  Nothing here
restricts what can be stored: a value that is not on a list is still accepted.
"""
from __future__ import annotations

import mimetypes
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

from .model import Metadata, Scope
from .vocabulary import Term, load_vocabulary

UNIT_KEY = "qudt:hasUnit"
KIND_KEY = "qudt:hasQuantityKind"
DATATYPE_KEY = "csvw:datatype"

# Keys whose values are the terms of a bundled vocabulary: key, then prefix.
_TERM_VALUES: Dict[str, str] = {
    UNIT_KEY: "unit",
    KIND_KEY: "quantitykind",
    "dc:type": "dcmitype",
    "dcterms:type": "dcmitype",
}

_FORMAT_KEYS: Tuple[str, ...] = ("dc:format", "dcterms:format")

# The built-in data types of CSV on the Web (Metadata Vocabulary for Tables,
# section 5.11.1), the everyday ones first.
CSVW_DATATYPES: Tuple[str, ...] = (
    "string", "integer", "decimal", "number", "boolean", "date", "datetime", "time",
    "any", "anyAtomicType", "anyURI", "base64Binary", "binary", "byte", "dateTime",
    "dateTimeStamp", "dayTimeDuration", "double", "duration", "float", "gDay", "gMonth",
    "gMonthDay", "gYear", "gYearMonth", "hexBinary", "html", "int", "json", "language",
    "long", "Name", "negativeInteger", "NMTOKEN", "nonNegativeInteger",
    "nonPositiveInteger", "normalizedString", "positiveInteger", "QName", "short",
    "token", "unsignedByte", "unsignedInt", "unsignedLong", "unsignedShort", "xml",
    "yearMonthDuration",
)

# Python's own table of media types, without the machine's additions, so that
# a file gets the same answer on every system.
_MEDIA_TYPES = mimetypes.MimeTypes(filenames=())


@dataclass(frozen=True)
class ValueChoice:
    """A value that can be offered for a key.

    `value` is the text as it is stored.  The other fields describe it and
    are empty where there is nothing to say; `codes` are a unit's UCUM codes.
    `suggested` marks a value that suits what the file already says, such as
    a unit of the column's quantity kind; those are offered first.
    """
    value: str
    label: str = ""
    symbol: str = ""
    definition: str = ""
    codes: Tuple[str, ...] = ()
    suggested: bool = False

    def description(self) -> str:
        """What the value is, on one line: its label, symbol and definition."""
        label = self.label if self.label != self.name() else ""
        symbol = "(%s)" % self.symbol if self.symbol else ""
        return "  ".join(part for part in (label, symbol, self.definition) if part)

    def name(self) -> str:
        """The value without its prefix: 'DEG_C' for 'unit:DEG_C'."""
        return self.value.partition(":")[2] or self.value


def value_choices(key: str, scope: Scope = None, md: Optional[Metadata] = None,
                  path: Optional[str] = None) -> List[ValueChoice]:
    """The values to offer for a key, or an empty list when it takes any text.

    Given the file's metadata and the part the key is about, the units of the
    quantity kind already stored for that part come first.  Given the file's
    path, its own media type is offered as its format.
    """
    if key in _TERM_VALUES:
        choices = [term_choice(term) for term in load_vocabulary(_TERM_VALUES[key]).terms]
        if key == UNIT_KEY and md is not None:
            return _of_kinds_first(choices, md.get(KIND_KEY, scope))
        return choices
    if key == DATATYPE_KEY:
        return [ValueChoice(name) for name in CSVW_DATATYPES]
    if key in _FORMAT_KEYS and scope is None and path:
        found = media_type(path)
        return [ValueChoice(found)] if found else []
    return []


def term_choice(term: Term) -> ValueChoice:
    """A vocabulary term as a value that can be offered."""
    return ValueChoice(term.key(), term.label, term.symbol, term.definition, term.ucum_codes)


def units_of_kind(kind: str) -> List[Term]:
    """The units that measure a quantity kind, given as 'Temperature' or with its prefix."""
    name = kind.partition(":")[2] or kind
    return [term for term in load_vocabulary("unit").terms if name in term.quantity_kinds]


def matching_values(text: str, choices: Sequence[ValueChoice]) -> List[ValueChoice]:
    """The choices that some typed text finds, the closest first.

    The text is looked for, ignoring case, in each value's name, label, symbol
    and codes.  Suggested values come before the others.  Within each, a name
    that starts with the text comes before a label or symbol that does, and
    those before a match elsewhere in the words; of equally close values the
    shorter name is first.  Empty text finds everything, in the order given.
    """
    typed = text.strip().lower()
    typed = typed.partition(":")[2] or typed
    if not typed:
        return list(choices)
    ranked = [(_rank(typed, choice), choice) for choice in choices]
    found = [(rank, choice) for rank, choice in ranked if rank is not None]
    return [choice for _, choice in sorted(found, key=_closeness)]


def matching_terms(text: str, terms: Sequence[Term]) -> List[Term]:
    """The terms that some typed text finds, the closest first, as matching_values does."""
    by_value = {term.key(): term for term in terms}
    found = matching_values(text, [term_choice(term) for term in terms])
    return [by_value[choice.value] for choice in found]


def media_type(path: str) -> Optional[str]:
    """The media type a file's extension stands for, such as 'text/csv'; None if not known."""
    found, _ = _MEDIA_TYPES.guess_type(path)
    return found


def _of_kinds_first(choices: List[ValueChoice], kinds: List[str]) -> List[ValueChoice]:
    """The units of the given quantity kinds first, as suggested, then the rest."""
    wanted = {unit.key() for kind in kinds for unit in units_of_kind(kind)}
    first = [replace(choice, suggested=True) for choice in choices if choice.value in wanted]
    return first + [choice for choice in choices if choice.value not in wanted]


def _rank(typed: str, choice: ValueChoice) -> Optional[int]:
    """How closely lower-case text matches a choice: 0 is closest, None is no match."""
    name = choice.name().lower()
    exact = [choice.symbol.lower()] + [code.lower() for code in choice.codes]
    words = [choice.label.lower()] + exact
    if typed == name or typed in exact:
        return 0
    if name.startswith(typed):
        return 1
    if any(word.startswith(typed) for word in words):
        return 2
    if typed in name or any(typed in word for word in words):
        return 3
    return None


def _closeness(found: Tuple[int, ValueChoice]) -> Tuple[bool, int, int]:
    """The sort key of a found choice: suggested ones, then the closest, then the shortest."""
    rank, choice = found
    return (not choice.suggested, rank, len(choice.name()))
