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

"""Known values: what can be offered as the value of a key.

A few keys take their value from a fixed list:

    qudt:hasUnit            the QUDT units ("unit:DEG_C"); for a column that
                            has a quantity kind, the units of that kind first
    qudt:hasQuantityKind    the QUDT quantity kinds ("quantitykind:Temperature")
    csvw:datatype           the data types of CSV on the Web ("decimal"), which
                            are written without a prefix; each is described by
                            the type it stands for ("xsd:decimal")
    dc:type, dcterms:type   the DCMI document types ("dcmitype:Dataset")

and a local vocabulary can give any key a list of its own.  Which key takes
which terms is said by the vocabularies (vocabulary.py); this module turns
that into what is offered.  Shell
completion, `metacrud terms` and the window all ask here.  Nothing here
restricts what can be stored: a value that is not on a list is still accepted.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

from .config import Config, load_config
from .model import Metadata, Scope
from .vocabulary import Term, find_term, load_vocabulary, value_terms

UNIT_KEY = "qudt:hasUnit"
KIND_KEY = "qudt:hasQuantityKind"
DATATYPE_KEY = "csvw:datatype"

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
# What a data type's name stands for where it is not the XML Schema type of the
# same name (the same section of the recommendation).
_DATATYPE_MEANS: Dict[str, str] = {
    "any": "xsd:anyAtomicType",
    "binary": "xsd:base64Binary",
    "datetime": "xsd:dateTime",
    "number": "xsd:double",
    "html": "rdf:HTML",
    "json": "csvw:JSON",
    "xml": "rdf:XMLLiteral",
}

@dataclass(frozen=True)
class ValueChoice:
    """A value that can be offered for a key.

    Attributes:
        value: The text as it is stored, such as ``"unit:DEG_C"``.
        label: Its name in words.
        symbol: A unit's symbol.
        definition: What it means.
        codes: A unit's UCUM codes.
        suggested: Whether it suits what the file already says, such as a
            unit of the column's quantity kind; those are offered first.

    Example:
        >>> choice = metacrud.value_choices("qudt:hasUnit", config=metacrud.Config())[0]
        >>> choice.value, choice.label, choice.symbol, choice.codes
        ('unit:A', 'Ampere', 'A', ('A',))
    """
    value: str
    label: str = ""
    symbol: str = ""
    definition: str = ""
    codes: Tuple[str, ...] = ()
    suggested: bool = False

    def description(self) -> str:
        """What the value is, on one line.

        Returns:
            Its label, its symbol in brackets and its definition, as far as
            there is one of each.

        Example:
            >>> metacrud.ValueChoice("unit:A", "Ampere", "A").description()
            'Ampere  (A)'
        """
        label = self.label if self.label != self.name() else ""
        symbol = "(%s)" % self.symbol if self.symbol else ""
        return "  ".join(part for part in (label, symbol, self.definition) if part)

    def name(self) -> str:
        """The value without its prefix.

        Returns:
            The part after the colon, or the whole value when it has none.

        Example:
            >>> metacrud.ValueChoice("unit:DEG_C").name()
            'DEG_C'
            >>> metacrud.ValueChoice("integer").name()
            'integer'
        """
        return self.value.partition(":")[2] or self.value


def value_choices(key: str, scope: Scope = None, md: Optional[Metadata] = None,
                  config: Optional[Config] = None) -> List[ValueChoice]:
    """List the values to offer for a key.

    Units for ``qudt:hasUnit``, quantity kinds for
    ``qudt:hasQuantityKind``, data types for ``csvw:datatype``, document
    types for ``dc:type``, and whatever a local vocabulary names for a key.
    A value that is not listed is not refused anywhere.

    Args:
        key: The key in full.
        scope: The part of the file the key is about.
        md: The file's metadata.  Given it, the units of the quantity
            kind already stored for that part come first, marked
            ``suggested``.
        config: The configuration to use; without it, the one in force in
            the current folder is read (:func:`load_config`).

    Returns:
        The values; empty for a key that takes any text.

    Example:
        >>> metacrud.value_choices("dc:title", config=metacrud.Config())
        []
        >>> md = metacrud.Metadata()
        >>> column = ("column", "temp")
        >>> md.set("qudt:hasQuantityKind", ["quantitykind:Temperature"], column)
        >>> units = metacrud.value_choices("qudt:hasUnit", column, md, metacrud.Config())
        >>> units[0].value, units[0].suggested
        ('unit:DEG_C', True)
    """
    config = config or load_config()
    choices = [term_choice(term) for term in value_terms(key, config)]
    if key == UNIT_KEY and md is not None:
        return _of_kinds_first(choices, md.get(KIND_KEY, scope), config)
    if choices:
        return choices
    if key == DATATYPE_KEY:
        return [ValueChoice(name, _DATATYPE_MEANS.get(name, "xsd:" + name))
                for name in CSVW_DATATYPES]
    return []


def term_prefix(key: str, config: Optional[Config] = None) -> str:
    """The prefix of the terms a key takes as values: 'unit' for qudt:hasUnit.

    Empty for a key that takes any text, and for one whose values come from
    more than one vocabulary.
    """
    prefixes = {term.prefix for term in value_terms(key, config or load_config())}
    return prefixes.pop() if len(prefixes) == 1 else ""


def term_choice(term: Term) -> ValueChoice:
    """A vocabulary term as a value that can be offered."""
    return ValueChoice(term.key(), term.label, term.symbol, term.definition, term.ucum_codes)


def units_of_kind(kind: str, config: Optional[Config] = None) -> List[Term]:
    """The units that measure a quantity kind, given as 'Temperature' or with its prefix."""
    name = kind.partition(":")[2] or kind
    units = load_vocabulary("unit", config or load_config()).terms
    return [term for term in units if name in term.quantity_kinds]


def unit_fits_kind(unit: str, kind: str, config: Optional[Config] = None) -> Optional[bool]:
    """Say whether a unit measures a kind of quantity.

    A unit fits a kind it names, and one it shares a kind with some unit
    that names it: the vocabulary gives ``unit:KiloM-PER-HR`` Velocity but
    not Speed, and it is a unit of speed all the same.

    Args:
        unit: The unit, such as ``"unit:M"``.
        kind: The kind of quantity, such as ``"quantitykind:Length"`` or
            ``"Length"``.
        config: The configuration to use; without it, the one in force in
            the current folder is read (:func:`load_config`).

    Returns:
        True or False; None when it cannot be told, which is so for a unit
        or kind that is not a term and for a kind no unit names.

    Example:
        >>> metacrud.unit_fits_kind("unit:M", "quantitykind:Length")
        True
        >>> metacrud.unit_fits_kind("unit:M", "quantitykind:Temperature")
        False
        >>> metacrud.unit_fits_kind("unit:M", "quantitykind:Depth") is None
        True
    """
    config = config or load_config()
    term = find_term(unit, config)
    of_kind = units_of_kind(kind, config)
    if term is None or not term.quantity_kinds or not of_kind:
        return None
    measured = {name for other in of_kind for name in other.quantity_kinds}
    return not measured.isdisjoint(term.quantity_kinds)


def matching_values(text: str, choices: Sequence[ValueChoice]) -> List[ValueChoice]:
    """Find the values that some typed text points to, the closest first.

    The text is looked for, without regard to case, in each value's name,
    label, symbol and codes.  Suggested values come before the others.
    Within each, a name that starts with the text comes before a label or
    symbol that does, and those before a match elsewhere in the words; of
    equally close values the shorter name is first.

    Args:
        text: What has been typed.  Empty text finds everything, in the
            order given.
        choices: The values to look among, as :func:`value_choices` gives
            them.

    Returns:
        The values found.

    Example:
        >>> units = metacrud.value_choices("qudt:hasUnit", config=metacrud.Config())
        >>> [choice.value for choice in metacrud.matching_values("celsius", units)][:2]
        ['unit:DEG_C', 'unit:DEG_C2']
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


def _of_kinds_first(choices: List[ValueChoice], kinds: List[str],
                    config: Config) -> List[ValueChoice]:
    """The units of the given quantity kinds first, as suggested, then the rest."""
    wanted = {unit.key() for kind in kinds for unit in units_of_kind(kind, config)}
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
