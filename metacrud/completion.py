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

"""Shell completion: what the Tab key offers for a half-typed metacrud command.

The completion scripts for bash, zsh and PowerShell (in metacrud/shell/) are
thin: each hands the words typed so far to `metacrud complete`, which answers
with one candidate per line.  Everything that decides what to offer is here,
so the three shells offer the same things.

    first word              the commands
    a word starting "-"     the command's options
    set, add                known keys, each followed by "="; after the "=",
                            the values the key is known to take
    get, delete             the keys in the named file
    column                  the table's columns, then unit= kind= type= desc=,
                            and after unit=, kind= or type= their values
    terms, help, completion their vocabularies, topics and shells
    --template, --format    template names, the formats

Where nothing is offered the shell falls back to file names.
"""
from __future__ import annotations

import argparse
import pkgutil
import shlex
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .columns import (COLUMN_FIELDS, COLUMN_SCOPE, ColumnField, column_fields, column_names,
                      workbook_sheets)
from .config import load_config
from .guide import help_topics
from .keys import known_keys, matching_keys
from .model import MetacrudError, Metadata, format_key, parse_key, split_scope
from .registry import read
from .template import template_names
from .values import value_choices
from .vocabulary import vocabulary_names

# Shell name and the script's file name inside metacrud/shell/.
SHELLS: Tuple[Tuple[str, str], ...] = (
    ("bash", "metacrud.bash"),
    ("zsh", "_metacrud"),
    ("powershell", "metacrud.ps1"),
)


def shell_names() -> List[str]:
    """The shells a completion script exists for."""
    return [name for name, _ in SHELLS]


def completion_script(shell: str) -> str:
    """Get the Tab-completion script for a shell.

    The script holds no knowledge of its own: it asks ``metacrud complete``
    for what to offer.  It serves the command under both of its names,
    ``metacrud`` and ``mcrud``.

    Args:
        shell: ``"bash"``, ``"zsh"`` or ``"powershell"``.

    Returns:
        The script's text.

    Raises:
        MetacrudError: There is no script for that shell, or the script
            that comes with metacrud cannot be read.

    Example:
        >>> "complete -o default -F _metacrud_complete" in metacrud.completion_script("bash")
        True
        >>> metacrud.completion_script("fish")
        Traceback (most recent call last):
            ...
        metacrud.model.MetacrudError: no completion script for 'fish' (shells: ...
    """
    for name, filename in SHELLS:
        if name == shell:
            return _read(filename)
    raise MetacrudError("no completion script for %r (shells: %s)"
                        % (shell, ", ".join(shell_names())))


def _read(filename: str) -> str:
    try:
        data = pkgutil.get_data(__package__, "shell/" + filename)
    except OSError as exc:
        raise MetacrudError("the completion script %s cannot be read (%s); reinstall metacrud"
                            % (filename, exc))
    if data is None:
        raise MetacrudError("the completion script %s cannot be read; reinstall metacrud"
                            % filename)
    return data.decode("utf-8")


def complete_words(words: List[str], parser: argparse.ArgumentParser) -> List[str]:
    """The candidates for the last of the words typed after "metacrud".

    The last word is the one being completed and may be empty.  Each candidate
    is a whole word.  An empty list means there is nothing to offer.
    """
    if not words:
        return []
    current = words[-1]
    commands = _commands(parser)
    if len(words) == 1:
        if current.startswith("-"):
            return _starting(current, _options(parser))
        return _starting(current, sorted(commands))
    command = commands.get(words[0])
    if command is None:
        return []
    if current.startswith("-"):
        return _starting(current, _options(command))
    option = _option(command, words[-2])
    if option is not None and option.nargs != 0:
        return _starting(current, _option_values(option))
    complete = _POSITIONAL.get(command.prog.split()[-1])
    if complete is None:
        return []
    return complete(current, _positionals(command, words[1:-1]))


def complete_bash_line(line: str, word_breaks: str,
                       parser: argparse.ArgumentParser) -> List[str]:
    """The candidates for the end of a command line as bash holds it.

    bash splits words at the characters of COMP_WORDBREAKS, usually including
    ":" and "=", and replaces only the piece after the last of them.  So the
    candidates are returned without the part of the word before that point,
    unless the word is inside quotes, where bash does not split.
    """
    words, quoted = split_line(line)
    replies = complete_words(words[1:], parser)
    if quoted or not words:
        return replies
    start = _last_break(words[-1], word_breaks)
    return [reply[start:] for reply in replies]


def split_line(line: str) -> Tuple[List[str], bool]:
    """Split a partly typed command line into words, as a POSIX shell would.

    Returns the words and whether the last one is inside an unclosed quote.
    A line ending in a space ends with an empty word: the one about to be typed.
    """
    for closing in ("", '"', "'"):
        try:
            words = shlex.split(line + closing)
        except ValueError:
            continue
        if closing:
            return words, True
        if not line or line[-1].isspace():
            words.append("")
        return words, False
    return [], False


def _last_break(word: str, word_breaks: str) -> int:
    """The position just after the last word-break character in a word, or 0."""
    return max(word.rfind(char) for char in word_breaks or " ") + 1


def _starting(text: str, candidates: List[str]) -> List[str]:
    return [candidate for candidate in candidates if candidate.startswith(text)]


def _commands(parser: argparse.ArgumentParser) -> Dict[str, argparse.ArgumentParser]:
    """The subcommands of the parser, aliases included, each with its own parser."""
    # argparse has no public way to list subcommands; this is how completion
    # tools read them.
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _options(parser: argparse.ArgumentParser) -> List[str]:
    """The long options a parser accepts."""
    return sorted(name for action in parser._actions for name in action.option_strings
                  if name.startswith("--"))


def _option(parser: argparse.ArgumentParser, word: str) -> Optional[argparse.Action]:
    """The option a word names, or None if it is not one of the parser's options."""
    for action in parser._actions:
        if word in action.option_strings:
            return action
    return None


def _option_values(option: argparse.Action) -> List[str]:
    """What can follow an option: its fixed choices, or the names of the templates."""
    if option.choices:
        return list(option.choices)
    if option.dest == "template":
        return _template_names()
    return []


def _template_names() -> List[str]:
    """The template names, or none when the configuration cannot be read."""
    try:
        return template_names()
    except MetacrudError:
        # Someone in the middle of typing is not shown an error; the command will show it.
        return []


def _positionals(parser: argparse.ArgumentParser, words: List[str]) -> List[str]:
    """The words that are arguments, not options or the values of options."""
    found = []
    previous: Optional[argparse.Action] = None
    for word in words:
        takes_this = previous is not None and previous.nargs not in (0, "?")
        previous = _option(parser, word)
        if previous is None and not takes_this and not word.startswith("-"):
            found.append(word)
    return found


def _stored(path: str) -> Optional[Metadata]:
    """The metadata of the file being typed about, or None if it cannot be read."""
    try:
        return read(path)
    except (MetacrudError, OSError):
        return None


def _keys_to_set(current: str, before: List[str]) -> List[str]:
    """After the file: the known keys and the file's own, each followed by "=".

    After the "=": the values the key is known to take.
    """
    if not before:
        return []
    scope_text, rest = split_scope(current)
    if "=" in rest:
        name, _, typed = rest.partition("=")
        key = scope_text + name
        return [key + "=" + value for value in _values_of_key(key, typed, before[0])]
    choices = known_keys(md=_stored(before[0]), config=load_config(before[0]))
    return [key + "=" for key in matching_keys(current, choices)]


def _values_of_key(raw_key: str, typed: str, path: str) -> List[str]:
    """The values a key is known to take that start as typed, each as it is stored."""
    try:
        scope, key = parse_key(raw_key)
    except MetacrudError:
        return []
    choices = value_choices(key, scope, _stored(path), load_config(path))
    return _starting(typed, [choice.value for choice in choices])


def _keys_in_file(current: str, before: List[str]) -> List[str]:
    """After the file: the keys it holds."""
    md = _stored(before[0]) if before else None
    if md is None:
        return []
    keys = [format_key(entry.scope, entry.key) for entry in md.entries]
    return _starting(current, list(dict.fromkeys(keys)))


def _one_key_in_file(current: str, before: List[str]) -> List[str]:
    return _keys_in_file(current, before) if len(before) == 1 else []


def _columns_of(path: str) -> List[str]:
    """The columns of the table being typed about: its header row's (those
    of every sheet of a workbook), then any described."""
    try:
        sheets = workbook_sheets(path)
        names = column_names(path) if sheets is None \
            else [name for _, header in sheets for name in header]
    except MetacrudError:
        return []
    md = _stored(path)
    described = [] if md is None else [entry.scope[1] for entry in md.entries
                                       if entry.scope and entry.scope[0] == COLUMN_SCOPE]
    return list(dict.fromkeys(names + described))


def _column_arguments(current: str, before: List[str]) -> List[str]:
    """After the file: a column; after the column: the fields not yet given, each with "="."""
    if not before:
        return []
    if len(before) == 1:
        # A name the shell would have to quote is left for the user to type.
        plain = [name for name in _columns_of(before[0]) if shlex.quote(name) == name]
        return _starting(current, plain)
    if "=" in current:
        return _column_values(current, before[0], before[1])
    given = [word.partition("=")[0] for word in before[2:]]
    return _starting(current, [field.name + "=" for field in _usual_fields(before[0])
                               if field.name not in given])


def _usual_fields(path: str) -> Sequence[ColumnField]:
    """The usual fields of a column for a file, or the built-in ones when the
    configuration cannot be read."""
    try:
        return column_fields(load_config(path))
    except MetacrudError:
        # Someone in the middle of typing is not shown an error; the command will show it.
        return COLUMN_FIELDS


def _column_values(current: str, path: str, column: str) -> List[str]:
    """FIELD=VALUE words for the values a column's field is known to take.

    After a short field name the values are in their short form: unit=DEG_C.
    After a full key they are as stored.
    """
    name, _, typed = current.partition("=")
    scope = (COLUMN_SCOPE, column)
    for field in _usual_fields(path):
        if field.name == name:
            choices = value_choices(field.key, scope, _stored(path), load_config(path))
            short = [field.shown(choice.value) for choice in choices]
            return [name + "=" + value for value in _starting(typed, short)]
    values = _values_of_key(format_key(scope, name), typed, path)
    return [name + "=" + value for value in values]


def _vocabularies(current: str, before: List[str]) -> List[str]:
    return [] if before else _starting(current, vocabulary_names(load_config()))


def _topics(current: str, before: List[str]) -> List[str]:
    return [] if before else _starting(current, [name for name, _ in help_topics()])


def _shells(current: str, before: List[str]) -> List[str]:
    return [] if before else _starting(current, shell_names())


# What to offer for a command's arguments: given the word being typed and the
# arguments before it, the candidates.
_POSITIONAL: Dict[str, Callable[[str, List[str]], List[str]]] = {
    "set": _keys_to_set,
    "add": _keys_to_set,
    "get": _one_key_in_file,
    "delete": _keys_in_file,
    "column": _column_arguments,
    "terms": _vocabularies,
    "help": _topics,
    "completion": _shells,
}
