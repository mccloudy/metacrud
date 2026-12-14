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

"""Checking a file's metadata for likely slips.

`metacrud check` and the window both ask here, so they find the same things:

    error    a unit that is not a unit of the quantity kind beside it
    error    a unit or quantity kind that is not a term at all
    error    a described column the header row does not have
    error    in a file that keeps its metadata as XMP, a value XMP does not allow
    warning  a key that is not a term of its vocabulary
    warning  a value that is not on its key's list
    warning  a template field that is not set

Nothing here changes or refuses anything: any key and any value may be
stored, and a finding only says that one of them looks like a slip.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .columns import (column_names, column_scope, describe_columns, described_sheets, is_table,
                      sheet_scope, workbook_sheets)
from .config import Config, load_config
from .keys import closest_name, suggest_key
from .model import Entry, Metadata, Scope, format_key, format_scope, scope_within
from .registry import handler_for, read
from .template import Template, load_templates
from .xmp import misfits
from .values import KIND_KEY, UNIT_KEY, ValueChoice, term_prefix, unit_fits_kind, value_choices
from .vocabulary import key_vocabularies

ERROR = "error"
WARNING = "warning"

# The keys whose value must be a term: anything else in them is an error.
_TERM_KEYS = (UNIT_KEY, KIND_KEY)


@dataclass(frozen=True)
class Finding:
    """One thing a check found.

    Any key and any value may be stored, so a finding is only a pointer to
    what may be a slip.  An error is something that cannot be right as it
    stands (a unit that does not fit its quantity kind); a warning is
    something unusual or left out (a key its vocabulary lacks, a template
    field not set).

    Attributes:
        severity: ``"error"`` or ``"warning"``.
        scope: The part of the file it is about, None for the whole file.
        key: The key it is about; empty when it is about a column as a
            whole.
        message: What was found, as a sentence.
        value: The one stored value it is about, when it is not about the
            others of its key.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:Meter"], ("column", "depth"))
        >>> finding = metacrud.find_problems(md, config=metacrud.Config())[0]
        >>> finding.severity, finding.key, finding.message
        ('error', 'qudt:hasUnit', 'unit:Meter not a unit term')
    """
    severity: str
    scope: Scope
    key: str
    message: str
    value: str = ""

    def subject(self) -> str:
        """What the finding is about, as it is typed.

        Returns:
            The key with its scope, or the part alone for a finding about a
            column as a whole.

        Example:
            >>> column = ("column", "depth")
            >>> metacrud.Finding("error", column, "qudt:hasUnit", "no such unit").subject()
            'column[depth].qudt:hasUnit'
        """
        if self.key:
            return format_key(self.scope, self.key)
        return format_scope(self.scope) if self.scope else ""

    def line(self, path: str) -> str:
        """The finding as ``metacrud check`` prints it.

        Args:
            path: The file the finding is about.

        Returns:
            One line holding the file, the subject, the severity and the
            message.

        Example:
            >>> finding = metacrud.Finding("warning", None, "dc:titel", "not a term of dc")
            >>> finding.line("table.csv")
            'table.csv: dc:titel: warning: not a term of dc'
        """
        return "%s: %s: %s: %s" % (path, self.subject(), self.severity, self.message)

    def is_about(self, entry: Entry) -> bool:
        """Whether the finding is about a stored entry.

        A finding about a column as a whole is about every entry of the
        column, and one about a sheet about every entry of the sheet and its
        columns.

        Args:
            entry: The entry.

        Returns:
            True when the finding is about that entry.

        Example:
            >>> column = ("column", "depth")
            >>> finding = metacrud.Finding("error", column, "qudt:hasUnit", "no such unit")
            >>> finding.is_about(metacrud.Entry(column, "qudt:hasUnit", "unit:Meter"))
            True
            >>> finding.is_about(metacrud.Entry(None, "dc:title", "Harbor survey"))
            False
        """
        if not self.key:
            return self.scope in (entry.scope, scope_within(entry.scope))
        if (self.scope, self.key) != (entry.scope, entry.key):
            return False
        return not self.value or self.value == entry.value


def check(path: str, templates: Sequence[str] = (), include_default: bool = True,
          config: Optional[Config] = None) -> List[Finding]:
    r"""Look for what may be a slip in a file's metadata.

    The file is only read.  It is held against its vocabularies, its own
    column headings, and the fields of the templates that apply.

    Args:
        path: The file.
        templates: Names or paths of templates whose fields are expected,
            each looked up as by :func:`load_template`.
        include_default: False leaves the default templates out.
        config: The configuration to use; without it, the one that applies
            to the file is read (:func:`load_config`).

    Returns:
        The findings; empty when nothing looks like a slip.

    Raises:
        MetacrudError: As :func:`read` and :func:`load_templates`.
        OSError: The file cannot be opened.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "table.csv")
        >>> with open(path, "w") as table:
        ...     _ = table.write("depth,temp\n1.5,11.2\n")
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "dept"))
        >>> metacrud.write(path, md)
        []
        >>> for finding in metacrud.check(path, include_default=False, config=metacrud.Config()):
        ...     print(finding.line("table.csv"))
        table.csv: column[dept]: error: not a column in the header; did you mean depth?
    """
    config = config or load_config(path)
    md = read(path)
    template = None
    if include_default or templates:
        template = load_templates(templates, config, include_default)
    sheets = workbook_sheets(path)
    header = column_names(path) if sheets is None and is_table(path) else None
    return find_problems(md, template, header, config, handler_for(path).form_kind, sheets)


def find_problems(md: Metadata, template: Optional[Template] = None,
                  header: Optional[Sequence[str]] = None,
                  config: Optional[Config] = None,
                  form_kind: str = "",
                  sheets: Optional[Sequence[Tuple[str, Sequence[str]]]] = None
                  ) -> List[Finding]:
    """Look for what may be a slip in some metadata.

    What is not given is not checked: without a template no field is
    expected, and without a header the columns are not held against one.

    Args:
        md: The metadata.
        template: A template whose fields are expected to be set.
        header: The column headings of a table.
        config: The configuration whose vocabularies are used; without
            it, the one in force in the current folder is read
            (:func:`load_config`).
        form_kind: ``"xmp"`` for metadata kept as XMP, whose values are
            held to what XMP allows.
        sheets: The sheets of a workbook, each as its name and its column
            headings.

    Returns:
        The findings; empty when nothing looks like a slip.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasQuantityKind", ["quantitykind:Temperature"], ("column", "depth"))
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> template = metacrud.Template.from_lines("team", ["dc:title"])
        >>> for finding in metacrud.find_problems(md, template, ["depth"], metacrud.Config()):
        ...     print(finding.severity, finding.subject(), finding.message, sep=" | ")
        error | column[depth].qudt:hasUnit | unit:M not a unit of quantitykind:Temperature
        warning | dc:title | not set (template team)
    """
    config = config or load_config()
    findings = _unknown_keys(md, config)
    findings.extend(_off_list_values(md, config))
    findings.extend(_unit_kind_mismatches(md, config))
    if form_kind == "xmp":
        findings.extend(_xmp_misfits(md))
    if header is not None:
        findings.extend(_columns_not_in_header(md, header))
    if sheets is not None:
        findings.extend(_sheet_slips(md, sheets))
    if template is not None:
        findings.extend(_absent_fields(md, template))
    return findings


def _unknown_keys(md: Metadata, config: Config) -> List[Finding]:
    """A warning for each key its own vocabulary lacks, or that is close to a well-known one."""
    key_lists = {vocabulary.prefix: vocabulary for vocabulary in key_vocabularies(config)}
    found: Dict[str, Finding] = {}
    for entry in md.entries:
        written = format_key(entry.scope, entry.key)
        if written in found:
            continue
        prefix, _, name = entry.key.partition(":")
        suggestion = suggest_key(written, config)
        if prefix in key_lists and not key_lists[prefix].is_key(name):
            message = _with_hint("not a %s term" % prefix, suggestion)
        elif suggestion:
            message = _with_hint("", suggestion)
        else:
            continue
        found[written] = Finding(WARNING, entry.scope, entry.key, message)
    return list(found.values())


def _off_list_values(md: Metadata, config: Config) -> List[Finding]:
    """A finding for each value that is not one of those its key takes."""
    lists: Dict[str, List[ValueChoice]] = {}
    findings = []
    for entry in md.entries:
        if entry.key not in lists:
            lists[entry.key] = value_choices(entry.key, config=config)
        choices = lists[entry.key]
        if not choices or any(choice.value == entry.value for choice in choices):
            continue
        severity = ERROR if entry.key in _TERM_KEYS else WARNING
        findings.append(Finding(severity, entry.scope, entry.key,
                                _off_list_message(entry, choices, config), entry.value))
    return findings


def _off_list_message(entry: Entry, choices: List[ValueChoice], config: Config) -> str:
    prefix = term_prefix(entry.key, config)
    value = _one_line(entry.value)
    said = "%s not a %s term" % (value, prefix) if prefix else "%s not a listed value" % value
    return _with_hint(said, _closest_value(entry.value, choices))


def _closest_value(value: str, choices: List[ValueChoice]) -> Optional[str]:
    """The listed value most like one that is not listed, if any is close."""
    by_name = {choice.name(): choice.value for choice in choices}
    close = closest_name(value.partition(":")[2] or value, list(by_name))
    return by_name[close] if close else None


def _unit_kind_mismatches(md: Metadata, config: Config) -> List[Finding]:
    """An error for each unit that measures none of the quantity kinds stored beside it."""
    findings = []
    for scope, _ in md.by_scope():
        kinds = md.get(KIND_KEY, scope)
        for unit in md.get(UNIT_KEY, scope):
            others = _kinds_not_measured(unit, kinds, config)
            if others:
                findings.append(Finding(ERROR, scope, UNIT_KEY,
                                        "%s not a unit of %s" % (unit, ", ".join(others)),
                                        unit))
    return findings


def _kinds_not_measured(unit: str, kinds: List[str], config: Config) -> List[str]:
    """The kinds a unit certainly does not measure; none if it measures any of them."""
    verdicts = [(kind, unit_fits_kind(unit, kind, config)) for kind in kinds]
    if any(fits for _, fits in verdicts):
        return []
    return [kind for kind, fits in verdicts if fits is False]


def _xmp_misfits(md: Metadata) -> List[Finding]:
    """Values that XMP's definition of their property does not allow."""
    return [Finding(ERROR, None, misfit.key, misfit.message, misfit.value)
            for misfit in misfits(md)]


def _columns_not_in_header(md: Metadata, header: Sequence[str],
                           sheet: Optional[str] = None) -> List[Finding]:
    """An error for each described column the header row does not have."""
    findings = []
    for column in describe_columns(md, header, sheet=sheet):
        if column.in_header:
            continue
        message = _with_hint("not a column in the header",
                             closest_name(column.name, list(header)))
        findings.append(Finding(ERROR, column_scope(column.name, sheet), "", message))
    return findings


def _sheet_slips(md: Metadata, sheets: Sequence[Tuple[str, Sequence[str]]]) -> List[Finding]:
    """An error for each sheet with a described column that the workbook
    does not have, and for each described column its sheet does not have."""
    names = [name for name, _ in sheets]
    findings = []
    for name in described_sheets(md):
        if name not in names:
            message = _with_hint("not a sheet in the workbook", closest_name(name, names))
            findings.append(Finding(ERROR, sheet_scope(name), "", message))
    for name, header in sheets:
        findings.extend(_columns_not_in_header(md, header, name))
    return findings


def _absent_fields(md: Metadata, template: Template) -> List[Finding]:
    """A warning for each template field the metadata has no value for: a
    template says what a file is expected to have and requires nothing."""
    missing = template.missing(md)
    return [Finding(WARNING, field.scope, field.key, "not set (template %s)" % title)
            for title, fields in template.sections()
            for field in fields if field in missing]


def _with_hint(message: str, suggestion: Optional[str]) -> str:
    """A message followed by the one hint a finding gives: what was probably meant."""
    if not suggestion:
        return message
    hint = "did you mean %s?" % suggestion
    return "%s; %s" % (message, hint) if message else hint


def _one_line(value: str) -> str:
    """A value as it is printed in a message, which is one line."""
    return value.replace("\n", "\\n")
