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
    error    a template field that is not set
    error    in a file that keeps its metadata as XMP, a value XMP does not allow
    warning  a key that is not a term of its vocabulary
    warning  a value that is not on its key's list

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

    `severity` is ERROR or WARNING.  `scope` and `key` say what it is about;
    `key` is empty when it is about a column as a whole.  `value` is set when
    it is about one stored value of the key and not the others.
    """
    severity: str
    scope: Scope
    key: str
    message: str
    value: str = ""

    def subject(self) -> str:
        """What the finding is about, as it is typed: 'column[depth].qudt:hasUnit'."""
        if self.key:
            return format_key(self.scope, self.key)
        return format_scope(self.scope) if self.scope else ""

    def line(self, path: str) -> str:
        """The finding as `metacrud check` prints it for the file at `path`."""
        return "%s: %s: %s: %s" % (path, self.subject(), self.severity, self.message)

    def is_about(self, entry: Entry) -> bool:
        """Whether the finding is about this stored entry.

        One about a column as a whole is about every entry of the column,
        and one about a sheet about every entry of the sheet and its columns.
        """
        if not self.key:
            return self.scope in (entry.scope, scope_within(entry.scope))
        if (self.scope, self.key) != (entry.scope, entry.key):
            return False
        return not self.value or self.value == entry.value


def check(path: str, templates: Sequence[str] = (), include_default: bool = True,
          config: Optional[Config] = None) -> List[Finding]:
    """What looks like a slip in a file's metadata; an empty list when nothing does.

    The file is only read.  Its template fields are those of the default
    templates, unless `include_default` is False, and of the templates named
    in `templates`, each looked up as load_template does.  `config` is the
    configuration to use; without it the one that applies to the file is
    read.  Raises MetacrudError as read and load_templates do.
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
    """What looks like a slip in some metadata; an empty list when nothing does.

    `template` gives the fields that are expected to be set, `header` the
    column headings of a table, and `sheets` the sheets of a workbook, each
    as its name and its column headings; what is not given is not checked.
    `config` is the configuration whose vocabularies are used; without it
    the current folder's is read.  `form_kind` is "xmp" for metadata kept
    as XMP, whose values are held to what XMP allows.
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
    """An error for each template field the metadata has no value for."""
    missing = template.missing(md)
    return [Finding(ERROR, field.scope, field.key, "not set (template %s)" % title)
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
