"""Templates: the fields a file is expected to have.

A template lists keys, each with an optional suggested value.  It never puts a
blank field into a file.  It is used to show which fields a file lacks, and to
write the suggested values when someone asks for that.

A template file uses the same text form as the metadata itself:

    # Fields every report should have
    @prefix acme = http://acme.example/ns/
    dc:title
    dc:publisher = Acme Ltd
    acme:reviewed
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from .model import (ImprintError, KNOWN_PREFIXES, Metadata, Scope, format_key, parse_key,
                    parse_line)

DEFAULT_TEMPLATE = "dublin-core"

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
    """An ordered list of expected fields, with the prefixes they need declared."""

    def __init__(self, name: str, fields: List[TemplateField], prefixes: Dict[str, str]) -> None:
        self.name = name
        self.fields = fields
        self.prefixes = prefixes

    @classmethod
    def from_lines(cls, name: str, lines: Iterable[str]) -> "Template":
        """Parse a template from its text form.  Raises ImprintError naming the line."""
        parser = _TemplateParser(name)
        for number, line in enumerate(lines, 1):
            parser.read_line(number, line.rstrip("\r\n"))
        parser.check_prefixes()
        return cls(name, parser.fields, parser.declared.prefixes)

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
            raise ImprintError(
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
            else:
                self._read_field(number, text)
        except ImprintError as exc:
            raise self._error(number, str(exc))

    def check_prefixes(self) -> None:
        """Every prefix must be well known or declared somewhere in the template."""
        for number, field in zip(self.line_numbers, self.fields):
            prefix = field.key.split(":", 1)[0]
            if prefix in KNOWN_PREFIXES or prefix in self.declared.prefixes:
                continue
            raise self._error(
                number, "unknown prefix %r: declare it in the template, e.g. "
                "@prefix %s = http://example.org/ns/" % (prefix, prefix))

    def _read_prefix(self, text: str) -> None:
        name, _, iri = text[len("@prefix"):].partition("=")
        self.declared.declare_prefix(name.strip().rstrip(":"), iri)

    def _read_field(self, number: int, text: str) -> None:
        raw_key, value = _split_field(text)
        scope, key = parse_key(raw_key)
        if any(field.scope == scope and field.key == key for field in self.fields):
            raise ImprintError("%s is listed twice" % format_key(scope, key))
        self.fields.append(TemplateField(scope, key, value if value.strip() else ""))
        self.line_numbers.append(number)

    def _error(self, number: int, message: str) -> ImprintError:
        return ImprintError("template %s, line %d: %s" % (self.name, number, message))


def _split_field(text: str) -> Tuple[str, str]:
    """Split 'key = value' into its parts; a key on its own has no suggested value."""
    try:
        return parse_line(text)
    except ImprintError:
        # parse_line refuses only a line with no '=' after the key: a bare key.
        return text, ""


def template_names() -> List[str]:
    """The names of the built-in templates."""
    return sorted(_BUILT_IN)


def load_template(name_or_path: Optional[str] = None) -> Template:
    """Return a built-in template by name, or read one from a file.

    With no argument, returns the default template: the 15 Dublin Core elements.
    Raises ImprintError if the file cannot be read or is not a valid template.
    """
    name = name_or_path or DEFAULT_TEMPLATE
    if name in _BUILT_IN:
        return Template.from_lines(name, _BUILT_IN[name])
    try:
        with open(name, encoding="utf-8-sig") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        raise ImprintError(
            "no template %r: give the path of a template file, or a built-in name (%s)"
            % (name, ", ".join(template_names())))
    except (OSError, UnicodeDecodeError) as exc:
        raise ImprintError("cannot read template %s: %s" % (name, exc))
    return Template.from_lines(os.path.basename(name), lines)
