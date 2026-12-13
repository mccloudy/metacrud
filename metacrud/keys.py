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

"""Known keys: what can be offered, completed and suggested while a key is typed.

The window's Add dialog, the command line and shell completion all ask here,
so they offer the same keys and describe them in the same words.  A key that
is not known is never refused: these functions only help.
"""
from __future__ import annotations

import difflib
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .config import Config, load_config
from .model import ALIASES, MetacrudError, LOCAL_PREFIX, Metadata, SINGLE_VALUED, \
    format_key, parse_key, split_scope
from .template import Template
from .vocabulary import Term, Vocabulary, key_vocabularies, load_vocabulary, vocabulary_names

GROUP_SHORT_NAMES = "Short names"
GROUP_FILE = "In this file"
GROUP_OWN = "Your own keys"

# Keys in common use whose vocabulary is not bundled: key, label, the name of
# the vocabulary, and a description in this project's own words.
_OTHER_KEYS: Tuple[Tuple[str, str, str, str], ...] = (
    ("qudt:hasUnit", "unit", "QUDT",
     "The unit a value is measured in, as a QUDT unit such as unit:DEG_C "
     "(to find one: metacrud terms unit)."),
    ("qudt:hasQuantityKind", "quantity kind", "QUDT",
     "The kind of quantity measured, as a QUDT quantity kind such as "
     "quantitykind:Temperature (to find one: metacrud terms quantitykind)."),
    ("xmpRights:Owner", "Owner", "XMP Rights Management",
     "The owner of the rights in the file."),
)

# What a description says about the kind of value a vocabulary expects.
_EXPECTS: Dict[str, str] = {
    "text": "Expects text.",
    "date": "Expects a date.",
    "resource": "Expects a link to a resource.",
}

# How alike a typed name and a known one must be before the known one is suggested.
_CLOSE = 0.8


@dataclass(frozen=True)
class KeyChoice:
    """A key that can be offered, with the words that describe it."""

    key: str
    label: str = ""
    definition: str = ""
    group: str = ""
    single: bool = False
    # The kind of value the vocabulary expects: "text", "date", "resource", or "".
    value: str = ""

    def description(self) -> str:
        """Everything known about the key, as one line.

        The label, the definition, how many values the key takes and, where
        the vocabulary says, the kind of value it expects.
        """
        parts = [part for part in (self.label, self.definition) if part]
        parts.append("Holds one value." if self.single else "Can hold several values.")
        if self.value in _EXPECTS:
            parts.append(_EXPECTS[self.value])
        return "  ".join(parts)


@dataclass(frozen=True)
class Completion:
    """The result of completing a half-typed key: the new text and what matched."""

    text: str
    matches: Tuple[str, ...]


def known_keys(template: Optional[Template] = None, md: Optional[Metadata] = None,
               config: Optional[Config] = None) -> List[KeyChoice]:
    """The keys to offer, each once, in the order they are shown.

    The template's fields come first, then the short names, the keys of the
    local vocabularies and of the bundled ones, a few other well-known keys,
    and the keys the metadata already uses.  Every key is grouped by the
    vocabulary it comes from, never by the template that lists it: a
    template says which keys a file is expected to have, not where a key
    belongs.  `config` is the configuration to use; without it the current
    folder's is read.
    """
    vocabularies = _by_prefix(config)
    choices: List[KeyChoice] = []
    if template is not None:
        choices.extend(_described(field.label(), _group(field.label(), vocabularies),
                                  vocabularies)
                       for field in template.fields)
    choices.extend(_alias_choice(alias, key, vocabularies) for alias, key in ALIASES.items())
    for vocabulary in vocabularies.values():
        choices.extend(_term_choice(vocabulary, term) for term in vocabulary.keys())
    choices.extend(_other_choices())
    if md is not None:
        choices.extend(_described(format_key(entry.scope, entry.key), GROUP_FILE, vocabularies)
                       for entry in md.entries)
    return _first_of_each(choices)


def key_group(raw: str, config: Optional[Config] = None) -> str:
    """The name of the vocabulary a key as typed comes from, as a heading.

    'dc:title' gives the title of the Dublin Core vocabulary; a key from no
    vocabulary known here gives GROUP_OWN.
    """
    return _group(raw, _by_prefix(config))


def describe_key(raw: str, config: Optional[Config] = None) -> Optional[KeyChoice]:
    """What is known about a key as typed: 'author', 'dc:creator', 'column[a].dc:title'.

    Returns None for a key nothing is known about, or one that is not valid.
    """
    return _describe(raw, _by_prefix(config))


def _by_prefix(config: Optional[Config]) -> Dict[str, Vocabulary]:
    """The vocabularies that have keys, by prefix, in the order their keys are offered."""
    return {vocabulary.prefix: vocabulary
            for vocabulary in key_vocabularies(config or load_config())}


def _group(raw: str, vocabularies: Dict[str, Vocabulary]) -> str:
    known = _describe(raw, vocabularies)
    return known.group if known is not None else GROUP_OWN


def _describe(raw: str, vocabularies: Dict[str, Vocabulary]) -> Optional[KeyChoice]:
    word = split_scope(raw.strip())[1].lower()
    if word in ALIASES:
        return _alias_choice(word, ALIASES[word], vocabularies)
    try:
        _, key = parse_key(raw)
    except MetacrudError:
        return None
    return _lookup(key, vocabularies)


def complete_key(text: str, choices: List[KeyChoice]) -> Completion:
    """Extend a half-typed key as far as the known keys agree.

    'dc:cre' becomes 'dc:creator'; text that several keys start with grows to
    the part they share; text that matches nothing is returned unchanged.  The
    part after a scope such as 'column[air_temp].' is completed too.  Upper
    and lower case are not distinguished, and the result has the key's own case.
    """
    matches = matching_keys(text, choices)
    if not matches:
        return Completion(text, ())
    shared = os.path.commonprefix([match.lower() for match in matches])
    if len(shared) < len(text):
        return Completion(text, tuple(matches))
    return Completion(matches[0][:len(shared)], tuple(matches))


def matching_keys(text: str, choices: List[KeyChoice]) -> List[str]:
    """The known keys that start with the text, with the text's scope kept in front."""
    typed = text.lower()
    matches = [choice.key for choice in choices if choice.key.lower().startswith(typed)]
    head, rest = split_scope(text)
    if head:
        rest = rest.lower()
        matches.extend(head + choice.key for choice in choices
                       if not split_scope(choice.key)[0]
                       and choice.key.lower().startswith(rest))
    return _unique(matches)


def suggest_key(raw: str, config: Optional[Config] = None) -> Optional[str]:
    """The known key a typed key was probably meant to be, or None.

    'dc:creater' gives 'dc:creator', 'dc:license' gives 'dcterms:license', and
    the bare words 'contributer' and 'coverage' give 'contributor' and
    'dc:coverage'.  A key that is itself known gives None, and so does one
    from a vocabulary that is not known here.
    """
    return _suggest(raw, _by_prefix(config))


def _suggest(raw: str, vocabularies: Dict[str, Vocabulary]) -> Optional[str]:
    head, rest = split_scope(raw.strip())
    prefix, colon, name = rest.partition(":")
    if not colon:
        suggestion = _suggest_for_bare_word(rest, vocabularies)
    elif prefix in vocabularies:
        suggestion = _suggest_term(prefix, name, vocabularies)
    else:
        suggestion = _suggest_other(rest)
    return head + suggestion if suggestion else None


def near_miss_note(raw: str, config: Optional[Config] = None) -> Optional[str]:
    """A sentence for the user when a typed key looks like a slip, or None.

    The key is still usable as typed; the note only points at the likely
    intended one.
    """
    vocabularies = _by_prefix(config)
    head, rest = split_scope(raw.strip())
    prefix, colon, name = rest.partition(":")
    suggestion = _suggest(raw, vocabularies)
    if not colon:
        if suggestion is None:
            return None
        return ("%s is stored as %s; did you mean %s?"
                % (raw.strip(), head + LOCAL_PREFIX + ":" + rest, suggestion))
    if prefix in vocabularies and not vocabularies[prefix].is_key(name):
        return _not_a_term_note(raw.strip(), prefix, suggestion)
    if suggestion is None:
        return None
    return "%s: did you mean %s?" % (raw.strip(), suggestion)


def value_note(value: str, config: Optional[Config] = None) -> Optional[str]:
    """A sentence for the user when a value names a unit, kind or type that does not exist.

    'unit:DEGC' gives a note pointing at unit:DEG_C.  The value is still
    usable as typed.  Any other value, and a term that exists, gives None.
    """
    config = config or load_config()
    prefix, colon, name = value.partition(":")
    if not colon or prefix not in vocabulary_names(config):
        return None
    vocabulary = load_vocabulary(prefix, config)
    if not vocabulary.value_keys() or vocabulary.term(name) is not None:
        return None
    close = closest_name(name, [term.name for term in vocabulary.terms])
    return _not_a_term_note(value, prefix, "%s:%s" % (prefix, close) if close else None)


def _not_a_term_note(written: str, prefix: str, suggestion: Optional[str]) -> str:
    if suggestion is None:
        return ("%s is not a %s term (to list them: metacrud terms %s)"
                % (written, prefix, prefix))
    return "%s is not a %s term; did you mean %s?" % (written, prefix, suggestion)


def _lookup(key: str, vocabularies: Dict[str, Vocabulary]) -> Optional[KeyChoice]:
    """The description of a normalized key (no scope, no short name)."""
    prefix, _, name = key.partition(":")
    if prefix in vocabularies:
        vocabulary = vocabularies[prefix]
        term = vocabulary.term(name) if vocabulary.is_key(name) else None
        return _term_choice(vocabulary, term) if term else None
    for choice in _other_choices():
        if choice.key == key:
            return choice
    return None


def _term_choice(vocabulary: Vocabulary, term: Term) -> KeyChoice:
    key = term.key()
    return KeyChoice(key, term.label, term.definition, vocabulary.title,
                     key in SINGLE_VALUED, term.value)


def _other_choices() -> List[KeyChoice]:
    return [KeyChoice(key, label, definition, group, key in SINGLE_VALUED)
            for key, label, group, definition in _OTHER_KEYS]


def _alias_choice(alias: str, key: str, vocabularies: Dict[str, Vocabulary]) -> KeyChoice:
    """A short name, described by the key it stands for."""
    known = _lookup(key, vocabularies)
    definition = "Short for %s." % key
    if known is None:
        return KeyChoice(alias, "", definition, GROUP_SHORT_NAMES, key in SINGLE_VALUED)
    return KeyChoice(alias, known.label, "%s  %s" % (definition, known.definition),
                     GROUP_SHORT_NAMES, known.single, known.value)


def _described(label: str, group: str, vocabularies: Dict[str, Vocabulary]) -> KeyChoice:
    """A key as it is written, with whatever is known about it, placed in a group."""
    known = _describe(label, vocabularies)
    if known is None:
        return KeyChoice(label, group=group)
    return KeyChoice(label, known.label, known.definition, group, known.single, known.value)


def _first_of_each(choices: List[KeyChoice]) -> List[KeyChoice]:
    seen: Dict[str, KeyChoice] = {}
    for choice in choices:
        seen.setdefault(choice.key, choice)
    return list(seen.values())


def _unique(items: List[str]) -> List[str]:
    return list(dict.fromkeys(items))


def closest_name(name: str, candidates: List[str]) -> Optional[str]:
    """The candidate most like the name, ignoring case, if any is close enough."""
    by_lower = {candidate.lower(): candidate for candidate in candidates}
    close = difflib.get_close_matches(name.lower(), list(by_lower), n=1, cutoff=_CLOSE)
    return by_lower[close[0]] if close else None


def _suggest_term(prefix: str, name: str,
                  vocabularies: Dict[str, Vocabulary]) -> Optional[str]:
    """For a name its own vocabulary lacks: the same name elsewhere, or a close one."""
    if vocabularies[prefix].is_key(name):
        return None
    for other, vocabulary in vocabularies.items():
        if other != prefix and vocabulary.is_key(name):
            return "%s:%s" % (other, name)
    close = closest_name(name, [term.name for term in vocabularies[prefix].keys()])
    return "%s:%s" % (prefix, close) if close else None


def _suggest_for_bare_word(word: str, vocabularies: Dict[str, Vocabulary]) -> Optional[str]:
    """For a word with no prefix: a close short name, or the Dublin Core term so named."""
    if not word or word.lower() in ALIASES:
        return None
    close = closest_name(word, list(ALIASES))
    if close:
        return close
    for prefix in ("dc", "dcterms"):
        if prefix in vocabularies and vocabularies[prefix].is_key(word):
            return "%s:%s" % (prefix, word)
    return None


def _suggest_other(key: str) -> Optional[str]:
    """For a key outside the bundled vocabularies: a close well-known key."""
    known = [choice.key for choice in _other_choices()]
    if key in known:
        return None
    return closest_name(key, known)
