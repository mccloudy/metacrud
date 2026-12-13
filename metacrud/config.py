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

"""Configuration: the metacrud.conf files that say how the tool behaves.

This is configuration for the tool, not metadata about a file.  Up to three
files are read, as pip reads its own: the user's, one for the project (the
nearest metacrud.conf in the folder of the file being worked on or a folder
above it) and one for the whole system.  The user's file wins over the
project's and the project's over the system's; an option on the command line
wins over all of them.  The environment variable METACRUD_CONFIG names one
file to read in place of the three.

A file is in INI form:

    [templates]
    library =
        ~/templates
        //server/share/metacrud-templates
    default =
        dublin-core
        report

    [vocabularies]
    library =
        ~/vocabularies

    [window]
    short names = yes
    view = all entries
    sections = collapsed

    [values]
    split = ;

    [pdf]
    compact = yes

    [json]
    form = json-ld

    [column fields]
    source = dcterms:source
    type =

A folder named `templates` and one named `vocabularies` beside each of the
three files are searched as well, after the listed ones, without being
listed; they are not looked for when METACRUD_CONFIG is set.

Nothing here is ever written by the tool, and nothing is read from a network
address: a library is a folder.
"""
from __future__ import annotations

import configparser
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from .model import MetacrudError, STORED_FORMS, normalize_key

CONFIG_NAME = "metacrud.conf"
# Names one configuration file to read in place of the usual three.
CONFIG_VARIABLE = "METACRUD_CONFIG"
# Template library folders searched before the configured ones.
LIBRARY_VARIABLE = "METACRUD_TEMPLATES"
# Vocabulary folders searched before the configured ones.
VOCABULARY_VARIABLE = "METACRUD_VOCABULARIES"
# The folders beside a configuration file that are searched without being listed.
STANDARD_TEMPLATES = "templates"
STANDARD_VOCABULARIES = "vocabularies"

LEVEL_USER = "user"
LEVEL_PROJECT = "project"
LEVEL_SYSTEM = "system"
LEVEL_NAMED = CONFIG_VARIABLE

# Every setting there is, by section.  A name outside this table is a slip.
_SETTINGS: Dict[str, Tuple[str, ...]] = {
    "templates": ("library", "default"),
    "vocabularies": ("library",),
    "window": ("short names", "view", "sections"),
    "values": ("split",),
    "pdf": ("compact",),
    "json": ("form",),
    "xmp": ("form",),
}

# The forms a JSON file or notebook, and a file that keeps its metadata as
# XMP, can keep it in; the first is the one a file gets when nothing is said.
JSON_FORMS = STORED_FORMS["json"]
XMP_FORMS = STORED_FORMS["xmp"]

# The views the window can open with, as its buttons name them; the first
# is the one it opens with when nothing is said.
WINDOW_VIEWS = ("sectioned", "all entries", "column outline", "column form")

# How the sections of the sectioned view start; the first when nothing is said.
WINDOW_SECTIONS = ("expanded", "collapsed")

# The section whose names are the user's own: a short name for a column's
# field, then the key it is stored under.  A blank key takes the name away.
COLUMN_FIELDS_SECTION = "column fields"
# A short name is one plain word, so it cannot be taken for a full key.
_SHORT_NAME = re.compile(r"^[a-z_][a-z0-9_-]*$")


@dataclass(frozen=True)
class ConfigFile:
    """One place a configuration file is looked for.

    Attributes:
        level: Whose file it is: ``"user"``, ``"project"`` or ``"system"``,
            or ``"METACRUD_CONFIG"`` for the one that variable names.
        path: Where the file is, or would be.
        found: Whether a file is there.

    Example:
        >>> import os
        >>> config = metacrud.load_config(environ={"METACRUD_CONFIG": os.devnull})
        >>> [(file.level, file.found) for file in config.files]
        [('METACRUD_CONFIG', True)]
    """

    level: str
    path: str
    found: bool


@dataclass(frozen=True)
class Config:
    """The settings in force, after every configuration file has had its say.

    ``Config()`` is what applies when no file says anything.  A user's file
    wins over a project's, and a project's over the system's.

    Attributes:
        libraries: The template library folders, in the order they are
            searched.
        vocabulary_folders: The folders of local vocabularies.
        default_templates: The templates used on every file, in order;
            empty when no file names any.
        default_template_file: The file that names them, if one does.
        short_names: Whether the window's column views start with short
            names shown.
        view: The view the window opens with, by the words on its button.
        sections: How the sections of the sectioned view start:
            ``"expanded"`` or ``"collapsed"``.
        split: The text several values typed as one are split at; None
            when they are not split.
        compact: Whether a write to a PDF drops the metadata updates
            earlier writes left in it.
        json_form: The form a JSON file or notebook that has no metadata
            yet gets it in: ``"json-ld"`` or ``"plain"``.
        xmp_form: The same for a file that keeps its metadata as XMP:
            ``"plain"`` or ``"rdf"``.
        column_fields: What the files say about the usual fields of a
            column, as (short name, key) pairs, the winning file's first;
            a blank key takes the short name away.
        files: Where configuration was looked for (:class:`ConfigFile`),
            the place that wins first.

    Example:
        >>> config = metacrud.Config()
        >>> config.compact, config.split, config.json_form, config.xmp_form
        (True, None, 'json-ld', 'plain')
    """

    libraries: Tuple[str, ...] = ()
    vocabulary_folders: Tuple[str, ...] = ()
    default_templates: Tuple[str, ...] = ()
    default_template_file: Optional[str] = None
    short_names: bool = False
    view: str = WINDOW_VIEWS[0]
    sections: str = WINDOW_SECTIONS[0]
    split: Optional[str] = None
    compact: bool = True
    json_form: str = JSON_FORMS[0]
    xmp_form: str = XMP_FORMS[0]
    column_fields: Tuple[Tuple[str, str], ...] = ()
    files: Tuple[ConfigFile, ...] = ()


def load_config(path: Optional[str] = None,
                environ: Optional[Mapping[str, str]] = None) -> Config:
    r"""Read the configuration that applies to a file, or to the current folder.

    Three files are looked for: the user's, the project's (the nearest
    ``metacrud.conf`` at or above the folder of the file being worked on)
    and the system's.  ``METACRUD_CONFIG`` names one file to read in place of
    all three.

    Args:
        path: The file being worked on; without it, the current folder is
            where the project's file is looked for.
        environ: What to use in place of the environment variables.

    Returns:
        The settings in force.

    Raises:
        MetacrudError: A configuration file cannot be read or holds a
            setting the tool does not have, or ``METACRUD_CONFIG`` names a
            file that is not there.  The message names the file.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "metacrud.conf")
        >>> with open(path, "w") as settings:
        ...     _ = settings.write("[values]\nsplit = ;\n\n[pdf]\ncompact = no\n")
        >>> config = metacrud.load_config(environ={"METACRUD_CONFIG": path})
        >>> config.split, config.compact
        (';', False)
    """
    environ = os.environ if environ is None else environ
    files = config_files(path, environ)
    merged = _Merged(_folder_variable(environ, LIBRARY_VARIABLE),
                     _folder_variable(environ, VOCABULARY_VARIABLE))
    for file in files:
        if file.found:
            merged.take(file.path, _read(file.path))
    for file in files:
        merged.take_standard_folders(file)
    return merged.config(tuple(files))


def config_files(path: Optional[str] = None,
                 environ: Optional[Mapping[str, str]] = None) -> List[ConfigFile]:
    """Where configuration is looked for, the place that wins first.

    Raises MetacrudError when METACRUD_CONFIG names a file that does not exist.
    """
    environ = os.environ if environ is None else environ
    named = environ.get(CONFIG_VARIABLE)
    if named:
        if not os.path.exists(named):
            raise MetacrudError("%s names %s, which does not exist" % (CONFIG_VARIABLE, named))
        return [ConfigFile(LEVEL_NAMED, named, True)]
    user = _user_file(environ)
    system = _system_file(environ)
    project = _project_file(path, (user, system))
    return [_looked_for(LEVEL_USER, user), project, _looked_for(LEVEL_SYSTEM, system)]


class _Merged:
    """Gathers settings file by file, the winning file first."""

    def __init__(self, libraries: List[str], vocabulary_folders: List[str]) -> None:
        self.libraries = list(libraries)
        self.vocabulary_folders = list(vocabulary_folders)
        self.single: Dict[Tuple[str, str], str] = {}
        self.origin: Dict[Tuple[str, str], str] = {}
        self.column_fields: Dict[str, str] = {}

    def take(self, path: str, parser: configparser.ConfigParser) -> None:
        """Add one file's settings: its folders after those held, its values only where unset."""
        folder = os.path.dirname(os.path.abspath(path))
        for section in parser.sections():
            if section == COLUMN_FIELDS_SECTION:
                self._take_column_fields(_column_fields(path, parser.items(section)))
                continue
            for name, value in parser.items(section):
                _check_known(path, section, name)
                if (section, name) == ("templates", "library"):
                    self.libraries.extend(_folders(value, folder))
                elif (section, name) == ("vocabularies", "library"):
                    self.vocabulary_folders.extend(_folders(value, folder))
                elif (section, name) not in self.single:
                    self.single[(section, name)] = value.strip()
                    self.origin[(section, name)] = path

    def take_standard_folders(self, file: ConfigFile) -> None:
        """Add the folders beside one configuration file that need no listing.

        The user's and the system's are in a fixed place whether or not the
        file itself exists; a project has them only beside its file.
        """
        if file.level == LEVEL_NAMED or (file.level == LEVEL_PROJECT and not file.found):
            return
        folder = os.path.dirname(os.path.abspath(file.path))
        self.libraries.append(os.path.join(folder, STANDARD_TEMPLATES))
        self.vocabulary_folders.append(os.path.join(folder, STANDARD_VOCABULARIES))

    def _take_column_fields(self, fields: Dict[str, str]) -> None:
        """Add one file's column fields, each only where no earlier file has the name."""
        for name, key in fields.items():
            self.column_fields.setdefault(name, key)

    def config(self, files: Tuple[ConfigFile, ...]) -> Config:
        return Config(
            libraries=tuple(dict.fromkeys(self.libraries)),
            vocabulary_folders=tuple(dict.fromkeys(self.vocabulary_folders)),
            default_templates=tuple(setting_lines(self.single.get(("templates", "default"), ""))),
            default_template_file=self.origin.get(("templates", "default")),
            short_names=self._switch(("window", "short names")),
            view=self._named(("window", "view"), WINDOW_VIEWS),
            sections=self._named(("window", "sections"), WINDOW_SECTIONS),
            split=_unquoted(self.single.get(("values", "split"), "")) or None,
            compact=self._switch(("pdf", "compact"), True),
            json_form=self._form("json"),
            xmp_form=self._form("xmp"),
            column_fields=tuple(self.column_fields.items()),
            files=files,
        )

    def _form(self, kind: str) -> str:
        """The form named for a kind of format, "json" or "xmp"."""
        forms = STORED_FORMS[kind]
        text = self.single.get((kind, "form"), forms[0]).lower().strip()
        if text not in forms:
            raise MetacrudError("%s: form in [%s] is %r; write one of: %s"
                                % (self.origin[(kind, "form")], kind, text, ", ".join(forms)))
        return text

    def _named(self, setting: Tuple[str, str], choices: Tuple[str, ...]) -> str:
        """A setting that takes one of some words: the first where no file sets it."""
        text = " ".join(self.single.get(setting, choices[0]).lower().split())
        if text not in choices:
            raise MetacrudError("%s: %s in [%s] is %r; write one of: %s"
                                % (self.origin[setting], setting[1], setting[0], text,
                                   ", ".join(choices)))
        return text

    def _switch(self, setting: Tuple[str, str], default: bool = False) -> bool:
        """A yes-or-no setting, or default where no file sets it."""
        if setting not in self.single:
            return default
        text = self.single[setting].lower()
        if text not in configparser.ConfigParser.BOOLEAN_STATES:
            raise MetacrudError("%s: %s in [%s] is %r; write yes or no"
                                % (self.origin[setting], setting[1], setting[0], text))
        return configparser.ConfigParser.BOOLEAN_STATES[text]


def _read(path: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(path, encoding="utf-8-sig") as handle:
            parser.read_file(handle, source=path)
    except (OSError, UnicodeDecodeError) as exc:
        raise MetacrudError("cannot read the configuration file %s: %s" % (path, exc))
    except configparser.Error as exc:
        raise MetacrudError("configuration file %s: %s" % (path, str(exc).replace("\n", " ")))
    for name in parser.defaults():
        raise MetacrudError("%s: %s is in [DEFAULT]; put it in one of the sections %s"
                            % (path, name, _section_list()))
    return parser


def _check_known(path: str, section: str, name: str) -> None:
    if section not in _SETTINGS:
        raise MetacrudError("%s: there is no section [%s]; the sections are %s"
                            % (path, section, _section_list()))
    if name not in _SETTINGS[section]:
        raise MetacrudError("%s: there is no setting %r in [%s]; it has: %s"
                            % (path, name, section, ", ".join(_SETTINGS[section])))


def _section_list() -> str:
    return ", ".join("[%s]" % section for section in list(_SETTINGS) + [COLUMN_FIELDS_SECTION])


def _column_fields(path: str, items: List[Tuple[str, str]]) -> Dict[str, str]:
    """The column fields one file gives: each short name with its key, blank to remove.

    Raises MetacrudError for a short name that is not a plain word, a key that
    is not a key, and two short names for the same key.
    """
    fields: Dict[str, str] = {}
    for name, value in items:
        key = _column_key(path, name, value.strip())
        same = [other for other, taken in fields.items() if key and taken == key]
        if same:
            raise MetacrudError("%s: %s and %s in [%s] are both names for %s; keep one"
                                % (path, same[0], name, COLUMN_FIELDS_SECTION, key))
        fields[name] = key
    return fields


def _column_key(path: str, name: str, text: str) -> str:
    """The key a short name is given, in its full form, or '' when it is given none."""
    if not _SHORT_NAME.match(name):
        raise MetacrudError("%s: %r in [%s] cannot be a short name; use one word of letters, "
                            "digits, '_' or '-', such as source"
                            % (path, name, COLUMN_FIELDS_SECTION))
    if not text:
        return ""
    try:
        return normalize_key(text)
    except MetacrudError as exc:
        raise MetacrudError("%s: %s in [%s]: %s" % (path, name, COLUMN_FIELDS_SECTION, exc))


def _folders(value: str, relative_to: str) -> List[str]:
    """The folders of a library setting, one to a line; a relative one is beside the file."""
    return [_folder(line, relative_to) for line in setting_lines(value)]


def setting_lines(value: str) -> List[str]:
    """The lines of a setting that takes one thing to a line, without the blank ones."""
    return [line.strip() for line in value.splitlines() if line.strip()]


def _folder(text: str, relative_to: str) -> str:
    expanded = os.path.expanduser(os.path.expandvars(text))
    return os.path.normpath(os.path.join(relative_to, expanded))


def _folder_variable(environ: Mapping[str, str], variable: str) -> List[str]:
    """The folders an environment variable lists, as the PATH variable lists its own."""
    folders = environ.get(variable, "").split(os.pathsep)
    return [_folder(folder, os.getcwd()) for folder in folders if folder.strip()]


def _unquoted(text: str) -> str:
    """A value without the double quotes that let it begin or end with a space."""
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return text


def _looked_for(level: str, path: str) -> ConfigFile:
    return ConfigFile(level, path, os.path.isfile(path))


def _user_file(environ: Mapping[str, str]) -> str:
    if os.name == "nt":
        base = environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData",
                                                      "Roaming")
    else:
        base = environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "metacrud", CONFIG_NAME)


def _system_file(environ: Mapping[str, str]) -> str:
    if os.name == "nt":
        return os.path.join(environ.get("PROGRAMDATA") or r"C:\ProgramData", "metacrud",
                            CONFIG_NAME)
    return os.path.join("/etc", "metacrud", CONFIG_NAME)


def _project_file(path: Optional[str], taken: Tuple[str, ...]) -> ConfigFile:
    """The nearest metacrud.conf at or above the file's folder that is not the
    user's or system's."""
    start = os.path.dirname(os.path.abspath(path)) if path else os.getcwd()
    folder = start
    while True:
        candidate = os.path.join(folder, CONFIG_NAME)
        if os.path.isfile(candidate) and candidate not in taken:
            return ConfigFile(LEVEL_PROJECT, candidate, True)
        parent = os.path.dirname(folder)
        if parent == folder:
            return ConfigFile(LEVEL_PROJECT, os.path.join(start, CONFIG_NAME), False)
        folder = parent
