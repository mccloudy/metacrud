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

"""Templates: the fields a file is expected to have.

A template lists keys, each with an optional suggested value.  It never puts a
blank field into a file.  It is used to show which fields a file lacks, and to
write the suggested values when someone asks for that.

A template file uses the same text form as the metadata itself:

    # Fields every report should have
    @title Reports
    @prefix acme = http://acme.example/ns/
    dc:title
    dc:publisher = Acme Ltd
    acme:reviewed

Several templates can apply to one file together (combine_templates,
load_templates): the default ones first, then those asked for.  Each keeps
its own heading, the @title line or else the template's name.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .config import Config, load_config
from .vocabulary import local_prefixes
from .model import (MetacrudError, KNOWN_PREFIXES, Metadata, Scope, format_key, parse_key,
                    parse_line)

DEFAULT_TEMPLATE = "dublin-core"
# The line of a template that gives the heading its fields are shown under.
_TITLE = "@title"

# A template in a library folder is a file NAME.template, used as NAME.
TEMPLATE_EXTENSION = ".template"
BUILT_IN = "built-in"

# The 15 elements of the Dublin Core Metadata Element Set.  XMP and Office
# store these natively, so other software shows them too.
_BUILT_IN: Dict[str, Tuple[str, ...]] = {
    DEFAULT_TEMPLATE: (
        "dc:title", "dc:creator", "dc:subject", "dc:description", "dc:publisher",
        "dc:contributor", "dc:date", "dc:type", "dc:format", "dc:identifier",
        "dc:source", "dc:language", "dc:relation", "dc:coverage", "dc:rights",
    ),
}


@dataclass(frozen=True)
class TemplateField:
    """One field of a template: a key, and the value the template suggests ("" for none)."""

    scope: Scope
    key: str
    suggestion: str = ""

    def label(self) -> str:
        """The key as a user reads and types it, including any scope."""
        return format_key(self.scope, self.key)


class Template:
    """An ordered list of expected fields, with the prefixes they need declared.

    `title` is the heading its fields are shown under: what the template
    says, else its name.  `parts` are the templates it was combined from, in
    order; a template that was not combined is its own only part.
    """

    def __init__(self, name: str, fields: List[TemplateField], prefixes: Dict[str, str],
                 title: str = "", parts: Sequence["Template"] = ()) -> None:
        self.name = name
        self.fields = fields
        self.prefixes = prefixes
        self.title = title or _title_of(name)
        self.parts: Tuple["Template", ...] = tuple(parts) or (self,)

    @classmethod
    def from_lines(cls, name: str, lines: Iterable[str],
                   offered: Optional[Mapping[str, str]] = None) -> "Template":
        """Parse a template from its text form.  Raises MetacrudError naming the line.

        `offered` are prefixes the template may use without declaring them,
        each with its address, such as those of local vocabularies.
        """
        parser = _TemplateParser(name)
        for number, line in enumerate(lines, 1):
            parser.read_line(number, line.rstrip("\r\n"))
        parser.check_prefixes(offered or {})
        return cls(name, parser.fields, parser.declared.prefixes, parser.title)

    def sections(self) -> List[Tuple[str, List[TemplateField]]]:
        """The fields under the heading of the part that lists them first.

        One pair per part that brings a field of its own: its title, then
        those fields.
        """
        placed: List[Tuple[Scope, str]] = []
        found = []
        for part in self.parts:
            listed = [(field.scope, field.key) for field in part.fields]
            own = [field for field in self.fields
                   if (field.scope, field.key) in listed
                   and (field.scope, field.key) not in placed]
            placed.extend((field.scope, field.key) for field in own)
            if own:
                found.append((part.title, own))
        return found

    def missing(self, md: Metadata) -> List[TemplateField]:
        """The fields md holds no value for, in template order.

        A blank value that is stored in the file counts as present.
        """
        return [field for field in self.fields if not md.get(field.key, field.scope)]

    def fill(self, md: Metadata, field: TemplateField, value: str) -> None:
        """Set one template field in md, declaring the template's prefix if md lacks it."""
        prefix = field.key.split(":", 1)[0]
        wanted = self.prefixes.get(prefix)
        current = md.prefixes.get(prefix)
        if wanted and current and current != wanted:
            raise MetacrudError(
                "prefix %r means %s in this file but %s in template %s; "
                "rename one of them before using %s"
                % (prefix, current, wanted, self.name, field.label()))
        if wanted and not current:
            md.declare_prefix(prefix, wanted)
        md.set(field.key, [value], field.scope)

    def apply_suggestions(self, md: Metadata) -> List[TemplateField]:
        """Write the suggested value of every field md lacks.  Returns the fields written.

        Existing values are never replaced, and fields without a suggestion are
        left unset.
        """
        applied = [field for field in self.missing(md) if field.suggestion]
        for field in applied:
            self.fill(md, field, field.suggestion)
        return applied


class _TemplateParser:
    """Collects the fields and prefix declarations of one template as its lines are read."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.title = ""
        self.fields: List[TemplateField] = []
        self.line_numbers: List[int] = []
        # A scratch Metadata, so prefix declarations get the usual validation.
        self.declared = Metadata()

    def read_line(self, number: int, line: str) -> None:
        text = line.strip()
        if not text or text.startswith("#"):
            return
        try:
            if text.startswith("@prefix"):
                self._read_prefix(text)
            elif text.startswith(_TITLE):
                self._read_title(text)
            else:
                self._read_field(number, text)
        except MetacrudError as exc:
            raise self._error(number, str(exc))

    def check_prefixes(self, offered: Mapping[str, str]) -> None:
        """Every prefix must be well known, offered, or declared somewhere in the template.

        An offered prefix that is used counts as declared with its address.
        """
        for number, field in zip(self.line_numbers, self.fields):
            prefix = field.key.split(":", 1)[0]
            if prefix in KNOWN_PREFIXES or prefix in self.declared.prefixes:
                continue
            if prefix in offered:
                self.declared.declare_prefix(prefix, offered[prefix])
                continue
            raise self._error(
                number, "unknown prefix %r: declare it in the template, e.g. "
                "@prefix %s = http://example.org/ns/" % (prefix, prefix))

    def _read_prefix(self, text: str) -> None:
        name, _, iri = text[len("@prefix"):].partition("=")
        self.declared.declare_prefix(name.strip().rstrip(":"), iri)

    def _read_title(self, text: str) -> None:
        title = text[len(_TITLE):].strip()
        if not title:
            raise MetacrudError("@title needs a heading after it")
        if self.title:
            raise MetacrudError("@title is given twice")
        self.title = title

    def _read_field(self, number: int, text: str) -> None:
        raw_key, value = _split_field(text)
        scope, key = parse_key(raw_key)
        if any(field.scope == scope and field.key == key for field in self.fields):
            raise MetacrudError("%s is listed twice" % format_key(scope, key))
        self.fields.append(TemplateField(scope, key, value if value.strip() else ""))
        self.line_numbers.append(number)

    def _error(self, number: int, message: str) -> MetacrudError:
        return MetacrudError("template %s, line %d: %s" % (self.name, number, message))


def _title_of(name: str) -> str:
    """The heading of a template that gives none: its name, without the file extension."""
    base = os.path.basename(name)
    return base[:-len(TEMPLATE_EXTENSION)] if base.endswith(TEMPLATE_EXTENSION) else base


def combine_templates(templates: Sequence[Template]) -> Template:
    """One template that stands for several used together, in the order given.

    A field listed by more than one is kept once, where it is first listed,
    with the value the last of them suggests.  Raises MetacrudError when two
    give one prefix different addresses, or when there are none to combine.
    """
    parts = [part for template in templates for part in template.parts]
    if not parts:
        raise MetacrudError("no template to use")
    if len(parts) == 1:
        return parts[0]
    suggestions: Dict[Tuple[Scope, str], str] = {}
    for part in parts:
        for field in part.fields:
            kept = suggestions.get((field.scope, field.key), "")
            suggestions[(field.scope, field.key)] = field.suggestion or kept
    fields = [TemplateField(scope, key, suggestion)
              for (scope, key), suggestion in suggestions.items()]
    return Template(", ".join(part.name for part in parts), fields, _joined_prefixes(parts),
                    ", ".join(part.title for part in parts), parts)


def _joined_prefixes(parts: Sequence[Template]) -> Dict[str, str]:
    """The prefixes of every part.  Raises MetacrudError when two parts disagree on one."""
    prefixes: Dict[str, str] = {}
    owner: Dict[str, str] = {}
    for part in parts:
        for prefix, iri in part.prefixes.items():
            if prefixes.setdefault(prefix, iri) != iri:
                raise MetacrudError("templates %s and %s: prefix %r differs"
                                    % (owner[prefix], part.name, prefix))
            owner.setdefault(prefix, part.name)
    return prefixes


def _split_field(text: str) -> Tuple[str, str]:
    """Split 'key = value' into its parts; a key on its own has no suggested value."""
    try:
        return parse_line(text)
    except MetacrudError:
        # parse_line refuses only a line with no '=' after the key: a bare key.
        return text, ""


@dataclass(frozen=True)
class TemplateSource:
    """A template that can be used by name, and where it comes from.

    `location` is its library folder, or "built-in".  `hidden_by` is the
    location of an earlier template of the same name, which is the one used.
    """

    name: str
    location: str
    hidden_by: str = ""


def available_templates(config: Optional[Config] = None) -> List[TemplateSource]:
    """Every template that has a name, in the order the names are looked up.

    Those of the configured library folders come first, folder by folder,
    then the built-in ones.  A folder that cannot be read holds nothing.
    """
    config = config or load_config()
    found: List[TemplateSource] = []
    used: Dict[str, str] = {}
    places = [(folder, _library_names(folder)) for folder in config.libraries]
    for location, names in places + [(BUILT_IN, sorted(_BUILT_IN))]:
        for name in names:
            found.append(TemplateSource(name, location, used.get(name, "")))
            used.setdefault(name, location)
    return found


def template_names(config: Optional[Config] = None) -> List[str]:
    """The names a template can be asked for by: the libraries' and the built-in ones."""
    return sorted({source.name for source in available_templates(config)})


def load_template(name_or_path: Optional[str] = None,
                  config: Optional[Config] = None) -> Template:
    """Return a template by name, or read one from a file.

    A name is looked for in the configured library folders, in order, then
    among the built-in templates; anything else is the path of a template
    file.  With no argument, returns the default: the templates the
    configuration names, combined, else the 15 Dublin Core elements.
    `config` is the configuration to use; without it the current folder's is
    read.  Raises MetacrudError if the file cannot be read or is not a valid
    template.
    """
    config = config or load_config()
    if not name_or_path:
        return load_templates((), config)
    return _named_template(name_or_path, config, None)


def load_templates(names: Sequence[str] = (), config: Optional[Config] = None,
                   include_default: bool = True) -> Template:
    """Return several templates combined: the default ones, then those named.

    The default ones are those the configuration names, else the built-in
    one; `include_default` False leaves them out.  A template named twice is
    used once.  Each name is looked up as load_template does.  Raises
    MetacrudError as load_template and combine_templates do.
    """
    config = config or load_config()
    defaults = list(config.default_templates or (DEFAULT_TEMPLATE,)) if include_default else []
    # A default that does not exist is the fault of the file that names it.
    named_in: Dict[str, Optional[str]] = {name: config.default_template_file
                                          for name in defaults}
    for name in names:
        named_in.setdefault(name, None)
    return combine_templates([_named_template(name, config, source)
                              for name, source in named_in.items()])


def _named_template(name: str, config: Config, named_in: Optional[str]) -> Template:
    """One template by name or path.  `named_in` is the configuration file the
    name comes from, when it was not asked for directly."""
    in_library = _library_file(name, config)
    offered = local_prefixes(config)
    if in_library:
        return Template.from_lines(name, _template_lines(in_library, name, config, named_in),
                                   offered)
    if name in _BUILT_IN:
        return Template.from_lines(name, _BUILT_IN[name])
    return Template.from_lines(os.path.basename(name),
                               _template_lines(name, name, config, named_in), offered)


def _template_lines(path: str, name: str, config: Config,
                    named_in: Optional[str]) -> List[str]:
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return handle.read().splitlines()
    except FileNotFoundError:
        raise MetacrudError(_no_template_message(name, config, named_in))
    except (OSError, UnicodeDecodeError) as exc:
        raise MetacrudError("cannot read template %s: %s" % (path, exc))


def _no_template_message(name: str, config: Config, named_in: Optional[str]) -> str:
    """What to tell someone whose template does not exist, and where the name came from."""
    if named_in is not None:
        return "%s: default template %r not found" % (named_in, name)
    return ("no template %r: give the path of a template file, or one of the names: %s"
            % (name, ", ".join(template_names(config))))


def _library_file(name: str, config: Config) -> Optional[str]:
    """The file of a template in the first library folder that has one of this name."""
    if os.path.basename(name) != name:
        return None
    for folder in config.libraries:
        path = os.path.join(folder, name + TEMPLATE_EXTENSION)
        if os.path.isfile(path):
            return path
    return None


def _library_names(folder: str) -> List[str]:
    try:
        files = os.listdir(folder)
    except OSError:
        return []
    return sorted(file[:-len(TEMPLATE_EXTENSION)] for file in files
                  if file.endswith(TEMPLATE_EXTENSION) and file != TEMPLATE_EXTENSION)
