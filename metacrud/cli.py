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

"""Command-line interface.

    metacrud list   FILE [--flat] [--json] [--template [NAME]] [--no-default]
                                                      NAME: a template file or a template's name;
                                                      --template may be given several times
    metacrud get    FILE KEY
    metacrud set    FILE KEY=VALUE [KEY=VALUE ...]     replace the key's values
    metacrud add    FILE KEY=VALUE [KEY=VALUE ...]     append another value
    metacrud delete FILE KEY [KEY ...]
    metacrud clear  FILE
    metacrud column FILE NAME [FIELD=VALUE ...]        describe a column of a table (CSV, TSV, or
                                                      a workbook's sheet with --sheet NAME);
                                                      FIELD: unit, kind, type, desc or a full key
    metacrud columns FILE [--json]                     the columns of a table and their descriptions
    metacrud prefix FILE [NAME=IRI ...] [--remove NAME]
    metacrud apply  FILE [--template NAME] [--no-default]
                                                      write the templates' suggested values
    metacrud check  FILE [FILE ...] [--template NAME] [--no-default] [--strict]
                                                      report likely slips; changes nothing
    metacrud compact FILE [FILE ...]                   drop the earlier metadata updates of PDFs
    metacrud copy   SOURCE TARGET
    metacrud export FILE [--format turtle|rdfxml|json|lines]
    metacrud templates [FILE] [--json]                 the templates that can be used by name
    metacrud config [FILE] [--json]                    the configuration files and settings in force
    metacrud config --example DIR                      write the example set into DIR
    metacrud formats
    metacrud terms  [PREFIX] [--json]                  the vocabularies, or one's terms
    metacrud terms  --ucum-license                     the full license of the units' UCUM codes
    metacrud gui    [FILE] [--template NAME] [--no-default] [--debug]
    metacrud help   [TOPIC] [--markdown]               the guide, examples, a starter template,
                                                      an example configuration
    metacrud completion bash|zsh|powershell            print a Tab-completion script for a shell

The completion scripts call `metacrud complete`, which answers with the
candidates for a half-typed command; it is not meant to be typed.
"""
from __future__ import annotations

import argparse
import sys
from typing import Dict, List, Optional, Sequence, Tuple

from . import __version__
from .model import Entry, Metadata, MetacrudError, parse_key, format_key, format_scope, \
    split_values
from .registry import compact, read, write, handler_for, supported_formats
from .config import JSON_FORMS, XMP_FORMS, Config, load_config
from .template import (DEFAULT_TEMPLATE, Template, TemplateField, available_templates,
                       load_templates)
from .vocabulary import (Term, Vocabulary, load_vocabulary, local_prefixes,
                         ucum_license_text, vocabulary_names)
from .guide import help_text, help_topics, write_examples
from .keys import closest_name, near_miss_note, value_note
from .values import matching_terms, units_of_kind
from .columns import (COLUMN_FIELDS, ColumnDescription, ColumnField, column_fields,
                      column_note, column_scope, describe_columns, described_sheets,
                      set_column_fields, sheet_scope, table_header, workbook_sheets)
from .checks import ERROR, Finding, check
from .completion import complete_bash_line, complete_words, completion_script, shell_names
from . import export


def _pairs(items: List[str]) -> List[Tuple[str, str]]:
    out = []
    for item in items:
        # Split on the first '=' that is outside a [scope].
        depth, split = 0, -1
        i = 0
        while i < len(item):
            c = item[i]
            if c == "\\":
                i += 2
                continue
            if c == "[":
                depth += 1
            elif c == "]":
                depth = max(0, depth - 1)
            elif c == "=" and depth == 0:
                split = i
                break
            i += 1
        if split < 0:
            raise MetacrudError("expected KEY=VALUE, got %r" % item)
        out.append((item[:split].strip(), item[split + 1:]))
    return out


def _one_line(value: str) -> str:
    """A value as shown in a listing: newlines appear as \\n so each entry stays on one line."""
    return value.replace("\n", "\\n")


# The widest a key may be before the values stop lining up with it.
_KEY_WIDTH_LIMIT = 48
_PART_INDENT = "  "


def _key_width(keys: List[str]) -> int:
    return min(max(len(key) for key in keys), _KEY_WIDTH_LIMIT)


def _print_entries(entries: List[Entry], keys: List[str], width: int, indent: str,
                   stream) -> None:
    for key, entry in zip(keys, entries):
        print("%s%-*s  %s" % (indent, width, key, _one_line(entry.value)), file=stream)


def _print_flat(md: Metadata, stream) -> None:
    """One entry on each line, with its part written in front of the key."""
    keys = [format_key(e.scope, e.key) for e in md.entries]
    _print_entries(md.entries, keys, _key_width(keys), "", stream)


def _print_part(scope: Tuple[str, str], entries: List[Entry], width: int, stream) -> None:
    """A part of the file as a heading with its entries indented beneath."""
    print(format_scope(scope), file=stream)
    _print_entries(entries, [e.key for e in entries], width, _PART_INDENT, stream)


def _print_grouped(md: Metadata, stream) -> None:
    """The entries about the whole file, then each part of it under its own heading."""
    groups = md.by_scope()
    parts = [(scope, entries) for scope, entries in groups if scope is not None]
    if groups[0][0] is None:
        keys = [e.key for e in groups[0][1]]
        _print_entries(groups[0][1], keys, _key_width(keys), "", stream)
    if not parts:
        return
    width = _key_width([e.key for _, entries in parts for e in entries])
    for number, (scope, entries) in enumerate(parts):
        if number or groups[0][0] is None:
            print("", file=stream)
        _print_part(scope, entries, width, stream)


def _print_listing(md: Metadata, stream, flat: bool = False) -> None:
    if not md.entries:
        print("(no metadata)", file=stream)
    elif flat:
        _print_flat(md, stream)
    else:
        _print_grouped(md, stream)
    if md.opaque:
        print("", file=stream)
        print("Also present, not editable by metacrud: %s" % ", ".join(sorted(set(md.opaque))),
              file=stream)


def _read(path: str) -> Metadata:
    """A file's metadata, with what its reader had to say about it on stderr."""
    md = read(path)
    _print_file_notes(path, md.notes)
    return md


def _print_file_notes(path: str, notes: List[str]) -> None:
    """Tell the user what reading or writing a file brought up.  Never stored."""
    for note in notes:
        print("metacrud: %s: %s" % (path, note), file=sys.stderr)


def _keeps_form(path: str, args) -> bool:
    """Whether a file is to stay in the form it has: no option named
    another for its kind of format."""
    named = {"json": args.json_form, "xmp": args.xmp_form}
    return named.get(handler_for(path).form_kind) is None


def _write(path: str, md: Metadata, args, config: Config) -> None:
    """Write a file's metadata, with what its writer had to say about it on stderr."""
    notes = write(path, md, backup=args.backup, compact=_compacting(args, config),
                  force=args.force, json_form=args.json_form or config.json_form,
                  xmp_form=args.xmp_form or config.xmp_form,
                  keep_form=_keeps_form(path, args))
    _print_file_notes(path, notes)


def _read_to_change(path: str, config: Config) -> Metadata:
    """A file's metadata, in which the prefixes of the local vocabularies need no declaring."""
    md = read(path)
    md.offered = local_prefixes(config)
    return md


def _templates(args) -> Template:
    """The templates a command is to use, combined: the default ones, then those named."""
    names = [name for name in args.template or [] if name]
    return load_templates(names, load_config(args.file), not args.no_default)


def _print_missing(template: Template, missing: List[TemplateField], stream) -> None:
    """The fields the file lacks, under the heading of the template that lists each."""
    if not missing:
        word = "template" if len(template.parts) == 1 else "templates"
        print("", file=stream)
        print("Every field of %s %s is set." % (word, template.title), file=stream)
        return
    for title, fields in template.sections():
        lacking = [field for field in fields if field in missing]
        if lacking:
            _print_not_set(title, lacking, stream)


def _print_not_set(title: str, fields: List[TemplateField], stream) -> None:
    print("", file=stream)
    print("Not set (template %s):" % title, file=stream)
    for field in fields:
        hint = "  (suggested: %s)" % _one_line(field.suggestion) if field.suggestion else ""
        print("  %s%s" % (field.label(), hint), file=stream)


def _missing_document(template: Template, missing: List[TemplateField]) -> dict:
    return {"name": template.name, "missing": [_field_document(field) for field in missing]}


def _sections_document(template: Template, missing: List[TemplateField]) -> List[dict]:
    """What the file lacks, template by template."""
    return [{"title": title,
             "missing": [_field_document(field) for field in fields if field in missing]}
            for title, fields in template.sections()]


def _field_document(field: TemplateField) -> dict:
    return {
        "scope": export.scope_document(field.scope),
        "key": field.key,
        "suggestion": field.suggestion or None,
    }


def cmd_list(args) -> int:
    md = _read(args.file)
    if args.template is None:
        if args.json:
            print(export.to_json(md))
        else:
            _print_listing(md, sys.stdout, args.flat)
        return 0
    template = _templates(args)
    missing = template.missing(md)
    if args.json:
        doc = export.to_document(md)
        doc["template"] = _missing_document(template, missing)
        doc["templates"] = _sections_document(template, missing)
        print(export.dump_json(doc))
    else:
        _print_listing(md, sys.stdout, args.flat)
        _print_missing(template, missing, sys.stdout)
    return 0


def cmd_get(args) -> int:
    md = _read(args.file)
    scope, key = parse_key(args.key)
    values = md.get(key, scope)
    if not values:
        return 1
    for v in values:
        print(v)
    return 0


def cmd_set(args) -> int:
    config = load_config(args.file)
    md = _read_to_change(args.file, config)
    for name, iri in _pairs(args.prefix or []):
        md.declare_prefix(name, iri)
    separator = _separator(args, config)
    grouped = {}
    for raw_key, value in _pairs(args.pairs):
        scope, key = parse_key(raw_key)
        values = [value] if separator is None else split_values(key, value, separator)
        grouped.setdefault((scope, key), []).extend(values)
    for (scope, key), values in grouped.items():
        if args.append:
            for v in values:
                md.add(key, v, scope)
        else:
            md.set(key, values, scope)
    _write(args.file, md, args, config)
    _print_near_misses([key for key, _ in _pairs(args.pairs)], config, sys.stderr)
    values = [value for values in grouped.values() for value in values]
    notes = [value_note(value, config) for value in dict.fromkeys(values)]
    _print_notes([note for note in notes if note], sys.stderr)
    return 0


def _compacting(args, config: Config) -> bool:
    """Whether a write compacts: as the command says, else as the configuration says."""
    if args.compact is not None:
        return args.compact
    return config.compact


def _separator(args, config: Config) -> Optional[str]:
    """Where values are split: as the command says, else as the configuration says."""
    if args.no_split:
        return None
    if args.split is not None:
        return args.split
    return config.split


def _print_notes(notes: List[str], stream) -> None:
    """Tell the user about something that looks like a slip.  Notes are never stored."""
    for note in notes:
        print("metacrud: note: %s" % note, file=stream)


def _print_near_misses(raw_keys: List[str], config: Config, stream) -> None:
    """Point out keys that look like a slip.  They have been stored as typed."""
    notes = [near_miss_note(raw, config) for raw in dict.fromkeys(raw_keys)]
    _print_notes([note for note in notes if note], stream)


def _column_fields(items: List[str]) -> Dict[str, str]:
    """FIELD=VALUE arguments as a mapping; a field may be given only once."""
    fields: Dict[str, str] = {}
    for name, value in _pairs(items):
        if name in fields:
            raise MetacrudError("%s is given twice" % name)
        fields[name] = value
    return fields


def _show_column(md: Metadata, name: str, sheet: Optional[str], stream) -> None:
    scope = column_scope(name, sheet)
    entries = [e for e in md.entries if e.scope == scope]
    if not entries:
        print(format_scope(scope), file=stream)
        print("%s(no metadata)" % _PART_INDENT, file=stream)
        return
    _print_part(scope, entries, _key_width([e.key for e in entries]), stream)


def cmd_column(args) -> int:
    if not args.name:
        raise MetacrudError("the column name is empty")
    sheet, header = table_header(args.file, args.sheet)
    config = load_config(args.file)
    md = _read_to_change(args.file, config)
    if not args.fields:
        _show_column(md, args.name, sheet, sys.stdout)
        note = column_note(args.name, header)
        _print_notes([note] if note else [], sys.stderr)
        return 0
    notes = set_column_fields(md, args.name, _column_fields(args.fields), header,
                              column_fields(config), config, sheet)
    _write(args.file, md, args, config)
    _print_notes(notes, sys.stderr)
    return 0


_NOT_IN_HEADER = " (not in the header)"


def _column_row(column: ColumnDescription) -> List[str]:
    """A column as a row of the table: its name, then each field."""
    name = column.name if column.in_header else column.name + _NOT_IN_HEADER
    return [name] + [column.text(field.name) for field in column.fields]


def _print_columns(columns: List[ColumnDescription], usual: Sequence[ColumnField],
                   stream) -> None:
    if not columns:
        print("(no columns)", file=stream)
        return
    rows = [["Column"] + [field.label for field in usual]]
    rows.extend(_column_row(column) for column in columns)
    widths = [max(len(_one_line(row[i])) for row in rows) for i in range(len(rows[0]))]
    for row in rows:
        cells = ["%-*s" % (width, _one_line(cell)) for width, cell in zip(widths, row)]
        print("  ".join(cells).rstrip(), file=stream)
    others = [column.name for column in columns if column.other_keys]
    if others:
        print("", file=stream)
        print("Also described with other keys (see metacrud list): %s" % ", ".join(others),
              file=stream)


def _columns_document(columns: List[ColumnDescription]) -> dict:
    return {
        "columns": [
            {
                "name": column.name,
                "in_header": column.in_header,
                "fields": {name: list(values) for name, values in column.values.items()},
                "other_keys": list(column.other_keys),
            }
            for column in columns
        ],
    }


_NOT_IN_WORKBOOK = " (not in the workbook)"


def _sheet_tables(path: str, sheet: Optional[str], md: Metadata
                  ) -> Optional[List[Tuple[str, bool, List[str]]]]:
    """The sheets `metacrud columns` is to show: the one named, else every
    sheet of the workbook and then any other sheet with a described column.
    Each is (name, whether the workbook has it, its headings).  None for a
    file that is not a workbook."""
    sheets = workbook_sheets(path)
    if sheets is None:
        return None
    if sheet is not None:
        name, header = table_header(path, sheet)
        return [(name, True, header)]
    names = [name for name, _ in sheets]
    absent = [name for name in described_sheets(md) if name not in names]
    return [(name, True, header) for name, header in sheets] \
        + [(name, False, []) for name in absent]


def _print_sheets(md: Metadata, tables: List[Tuple[str, bool, List[str]]],
                  usual: Sequence[ColumnField], stream) -> None:
    """Each sheet under its name, its columns beneath as for a single table."""
    for number, (name, present, header) in enumerate(tables):
        if number:
            print("", file=stream)
        print(format_scope(sheet_scope(name)) + ("" if present else _NOT_IN_WORKBOOK),
              file=stream)
        _print_columns(describe_columns(md, header, usual, name), usual, stream)


def _sheets_document(md: Metadata, tables: List[Tuple[str, bool, List[str]]],
                     usual: Sequence[ColumnField]) -> dict:
    return {"sheets": [dict(_columns_document(describe_columns(md, header, usual, name)),
                            name=name, in_workbook=present)
                       for name, present, header in tables]}


def cmd_columns(args) -> int:
    usual = column_fields(load_config(args.file))
    md = _read(args.file)
    tables = _sheet_tables(args.file, args.sheet, md)
    if tables is None:
        columns = describe_columns(md, table_header(args.file, args.sheet)[1], usual)
        if args.json:
            print(export.dump_json(_columns_document(columns)))
        else:
            _print_columns(columns, usual, sys.stdout)
    elif args.json:
        print(export.dump_json(_sheets_document(md, tables, usual)))
    else:
        _print_sheets(md, tables, usual, sys.stdout)
    return 0


def cmd_delete(args) -> int:
    md = read(args.file)
    missing = 0
    for raw in args.keys:
        scope, key = parse_key(raw)
        if md.delete(key, scope) == 0:
            print("metacrud: %s: no such key %s" % (args.file, format_key(scope, key)),
                  file=sys.stderr)
            missing += 1
    _write(args.file, md, args, load_config(args.file))
    return 1 if missing else 0


def cmd_clear(args) -> int:
    md = read(args.file)
    md.clear()
    _write(args.file, md, args, load_config(args.file))
    return 0


def cmd_prefix(args) -> int:
    md = read(args.file)
    changed = False
    for name, iri in _pairs(args.pairs):
        md.declare_prefix(name, iri)
        changed = True
    for name in args.remove or []:
        if any(e.key.startswith(name + ":") for e in md.entries):
            raise MetacrudError("prefix %r is in use; delete its keys first" % name)
        md.prefixes.pop(name, None)
        changed = True
    if changed:
        _write(args.file, md, args, load_config(args.file))
    else:
        for name, iri in md.used_prefixes().items():
            print("%-14s %s" % (name, iri))
    return 0


def cmd_apply(args) -> int:
    md = read(args.file)
    template = _templates(args)
    applied = template.apply_suggestions(md)
    if not applied:
        print("Nothing to apply: template %s suggests no value this file lacks."
              % template.name)
        return 0
    _write(args.file, md, args, load_config(args.file))
    for field in applied:
        print("%s = %s" % (field.label(), _one_line(field.suggestion)))
    return 0


def cmd_copy(args) -> int:
    src = _read(args.source)
    dst = read(args.target)
    for name, iri in src.used_prefixes().items():
        dst.prefixes.setdefault(name, iri)
    seen = set()
    for e in src.entries:
        ident = (e.scope, e.key)
        if ident in seen:
            continue
        seen.add(ident)
        dst.set(e.key, src.get(e.key, e.scope), e.scope)
    _write(args.target, dst, args, load_config(args.target))
    return 0


def _rdfxml(path: str, md: Metadata) -> str:
    """A file's metadata as RDF/XML; a refusal names the file."""
    try:
        return export.to_rdfxml(md)
    except MetacrudError as error:
        raise MetacrudError("%s: %s" % (path, error))


def cmd_export(args) -> int:
    md = _read(args.file)
    if args.format == "json":
        print(export.to_json(md))
    elif args.format == "turtle":
        sys.stdout.write(export.to_turtle(md))
    elif args.format == "rdfxml":
        sys.stdout.write(_rdfxml(args.file, md))
    else:
        for line in md.lines():
            print(line)
    return 0


def cmd_templates(args) -> int:
    sources = available_templates(load_config(args.file))
    if args.json:
        print(export.dump_json([
            {"name": source.name, "location": source.location,
             "hidden_by": source.hidden_by or None} for source in sources]))
        return 0
    width = max(len(source.name) for source in sources)
    for source in sources:
        hidden = "  (not used: %s has one of this name)" % source.hidden_by \
            if source.hidden_by else ""
        print("%-*s  %s%s" % (width, source.name, source.location, hidden))
    return 0


def _config_document(config: Config) -> dict:
    return {
        "files": [{"level": file.level, "path": file.path, "found": file.found}
                  for file in config.files],
        "template_libraries": list(config.libraries),
        "vocabulary_folders": list(config.vocabulary_folders),
        "default_templates": list(config.default_templates or (DEFAULT_TEMPLATE,)),
        "short_names": config.short_names,
        "view": config.view,
        "sections": config.sections,
        "split": config.split,
        "compact": config.compact,
        "json_form": config.json_form,
        "xmp_form": config.xmp_form,
        "column_fields": [{"name": field.name, "key": field.key}
                          for field in column_fields(config)],
    }


def _print_config(config: Config, stream) -> None:
    print("Configuration files, the first to set a value wins:", file=stream)
    for file in config.files:
        print("  %-8s %s%s" % (file.level, file.path, "" if file.found else "  (missing)"),
              file=stream)
    print("", file=stream)
    print("Settings in force:", file=stream)
    _print_setting("template libraries", list(config.libraries), stream)
    _print_setting("vocabulary folders", list(config.vocabulary_folders), stream)
    _print_setting("default templates", list(config.default_templates or (DEFAULT_TEMPLATE,)),
                   stream)
    print("  %-19s %s" % ("short names", "yes" if config.short_names else "no"), file=stream)
    print("  %-19s %s" % ("view", config.view), file=stream)
    print("  %-19s %s" % ("sections", config.sections), file=stream)
    print("  %-19s %s" % ("split values at",
                          "(never)" if config.split is None else repr(config.split)),
          file=stream)
    print("  %-19s %s" % ("compact PDFs", "yes" if config.compact else "no"), file=stream)
    print("  %-19s %s" % ("JSON form", config.json_form), file=stream)
    print("  %-19s %s" % ("XMP form", config.xmp_form), file=stream)
    _print_setting("column fields",
                   ["%s = %s" % (field.name, field.key) for field in column_fields(config)],
                   stream)


def _print_setting(label: str, values: List[str], stream) -> None:
    """A setting that holds several things: its name once, then one thing to a line."""
    for name, value in zip([label] + [""] * len(values), values or ["(none)"]):
        print("  %-19s %s" % (name, value), file=stream)


def cmd_config(args) -> int:
    if args.example:
        write_examples(args.example)
        return 0
    config = load_config(args.file)
    if args.json:
        print(export.dump_json(_config_document(config)))
    else:
        _print_config(config, sys.stdout)
    return 0


def cmd_formats(args) -> int:
    for handler in supported_formats():
        print("%-8s %-44s %s" % (handler.name, handler.description,
                                 " ".join(handler.extensions)))
        print("%-8s   stored as: %s" % ("", handler.storage))
    return 0


def _vocabulary_document(vocabulary: Vocabulary) -> dict:
    return {
        "prefix": vocabulary.prefix,
        "namespace": vocabulary.namespace,
        "title": vocabulary.title,
        "version": vocabulary.version,
        "source": vocabulary.source,
        "license": vocabulary.license,
        "license_url": vocabulary.license_url,
        "other_licenses": [{"covers": part.covers, "license": part.license,
                            "license_url": part.license_url}
                           for part in vocabulary.other_licenses],
        "attribution": vocabulary.attribution,
        "path": vocabulary.path,
        "term_count": len(vocabulary.terms),
    }


def _term_document(term: Term) -> dict:
    return {
        "key": term.key(),
        "label": term.label,
        "definition": term.definition or None,
        "value": term.value or None,
        "symbol": term.symbol or None,
        "quantity_kinds": list(term.quantity_kinds),
        "ucum_codes": list(term.ucum_codes),
    }


def _term_summary(term: Term) -> str:
    """What a term means, on one line: label, symbol, UCUM code, definition, expected value."""
    text = term.label
    if term.symbol:
        text += " [%s]" % term.symbol
    if term.ucum_codes:
        text += ", UCUM " + " or ".join(term.ucum_codes)
    if term.definition:
        text += ": " + term.definition
    if term.value:
        text += " (%s)" % term.value
    if term.quantity_kinds:
        text += " (%s)" % ", ".join(term.quantity_kinds)
    return text


def _license_names(vocabulary: Vocabulary) -> str:
    """The vocabulary's license by name, then the license of any part under another.
    For a local vocabulary that names no license, its file."""
    if vocabulary.path and not vocabulary.license:
        return vocabulary.path
    names = [vocabulary.license]
    names.extend("%s: %s" % (part.covers, part.license) for part in vocabulary.other_licenses)
    return "; ".join(names)


def _print_vocabularies(vocabularies: List[Vocabulary], stream) -> None:
    for vocabulary in vocabularies:
        print("%-13s %-46s %-11s %5d terms  %s"
              % (vocabulary.prefix, vocabulary.title, vocabulary.version,
                 len(vocabulary.terms), _license_names(vocabulary)), file=stream)


def _print_local_terms(vocabulary: Vocabulary, stream) -> None:
    """A local vocabulary: its file, then its keys and the values of each key that takes some."""
    print("%s (%s: = %s)" % (vocabulary.title, vocabulary.prefix, vocabulary.namespace),
          file=stream)
    print("From %s" % vocabulary.path, file=stream)
    groups = [("Keys:", vocabulary.keys())]
    groups.extend(("Values of %s:" % key, vocabulary.values_of(key))
                  for key in vocabulary.value_keys())
    placed = {term.name for _, terms in groups for term in terms}
    groups.append(("Offered nowhere:", [term for term in vocabulary.terms
                                        if term.name not in placed]))
    for heading, terms in groups:
        if terms:
            print("", file=stream)
            print(heading, file=stream)
            _print_term_lines(terms, stream)


def _print_terms(vocabulary: Vocabulary, stream) -> None:
    if vocabulary.path:
        _print_local_terms(vocabulary, stream)
        return
    _print_term_lines(vocabulary.terms, stream)


def _print_term_lines(terms: List[Term], stream) -> None:
    keys = [term.key() for term in terms]
    width = min(max(len(key) for key in keys), 32)
    for key, term in zip(keys, terms):
        print("%-*s  %s" % (width, key, _term_summary(term)), file=stream)


def _units_of(kind: str, prefix: str, config: Config) -> List[Term]:
    """The units of a quantity kind, for `terms unit --kind`.  Raises MetacrudError."""
    if prefix != "unit":
        raise MetacrudError("--kind picks units by quantity kind: metacrud terms unit --kind %s"
                            % kind)
    name = kind.partition(":")[2] or kind
    kinds = load_vocabulary("quantitykind", config)
    if kinds.term(name) is None:
        close = closest_name(name, [term.name for term in kinds.terms])
        hint = "did you mean %s?" % close if close else "to list them: metacrud terms quantitykind"
        raise MetacrudError("%s is not a quantity kind; %s" % (name, hint))
    return units_of_kind(name, config)


def _found_terms(args, vocabulary: Vocabulary, config: Config) -> List[Term]:
    """The terms a search and --kind leave of a vocabulary."""
    terms = _units_of(args.kind, vocabulary.prefix, config) if args.kind \
        else list(vocabulary.terms)
    return matching_terms(args.search, terms) if args.search else terms


def cmd_terms(args) -> int:
    if args.ucum_license:
        sys.stdout.write(ucum_license_text())
        return 0
    config = load_config()
    if args.prefix is None:
        if args.kind:
            raise MetacrudError("--kind picks units by quantity kind: metacrud terms unit --kind %s"
                                % args.kind)
        vocabularies = [load_vocabulary(name, config) for name in vocabulary_names(config)]
        if args.json:
            print(export.dump_json(
                {"vocabularies": [_vocabulary_document(v) for v in vocabularies]}))
        else:
            _print_vocabularies(vocabularies, sys.stdout)
        return 0
    vocabulary = load_vocabulary(args.prefix, config)
    terms = _found_terms(args, vocabulary, config)
    if args.json:
        doc = _vocabulary_document(vocabulary)
        doc["terms"] = [_term_document(term) for term in terms]
        print(export.dump_json(doc))
    elif not (args.search or args.kind):
        _print_terms(vocabulary, sys.stdout)
    elif terms:
        _print_term_lines(terms, sys.stdout)
    else:
        print("metacrud: nothing in %s matches" % vocabulary.prefix, file=sys.stderr)
    return 0 if terms else 1


def cmd_help(args) -> int:
    if args.topic is None:
        for name, description in help_topics():
            print("metacrud help %-10s %s" % (name, description))
        return 0
    sys.stdout.write(help_text(args.topic, markdown=args.markdown))
    return 0


def cmd_completion(args) -> int:
    sys.stdout.write(completion_script(args.shell))
    return 0


def cmd_complete(argv: List[str]) -> int:
    """Answer a completion script: print the candidates for the words it passes.

    The words are given as typed, after "--".  A script that is to complete a
    word not yet begun passes --new-word first instead of an empty word last,
    because PowerShell passes an empty argument differently from version to
    version.  bash instead passes --bash-line LINE WORDBREAKS.  Nothing is ever
    reported as an error, because the output goes to someone in the middle of
    typing a command.
    """
    parser = build_parser()
    try:
        if argv[:1] == ["--bash-line"] and len(argv) == 3:
            replies = complete_bash_line(argv[1], argv[2], parser)
        else:
            replies = complete_words(_typed_words(argv), parser)
    except MetacrudError:
        # A configuration or vocabulary that cannot be read: the command itself will say so.
        replies = []
    for reply in replies:
        print(reply)
    return 0


def _typed_words(argv: List[str]) -> List[str]:
    """The words a completion script passes, with an empty one at the end
    when it begins with --new-word."""
    new_word = argv[:1] == ["--new-word"]
    words = argv[1:] if new_word else argv
    words = words[1:] if words[:1] == ["--"] else words
    return words + [""] if new_word else words


def cmd_check(args) -> int:
    """Print what looks like a slip in each file; the status is the worst of the files'."""
    return max(_check_file(path, args) for path in args.files)


def _check_file(path: str, args) -> int:
    """Check one file: 0 for nothing that counts, 1 for a finding that does, 2 if unreadable."""
    try:
        findings = check(path, args.template or (), not args.no_default)
    except _FAILURES as exc:
        _print_failure(exc)
        return 2
    for finding in findings:
        print(finding.line(path))
    return 1 if _counts(findings, args.strict) else 0


def _counts(findings: List[Finding], strict: bool) -> bool:
    """Whether the findings make a check fail: any error, or anything at all when strict."""
    if strict:
        return bool(findings)
    return any(finding.severity == ERROR for finding in findings)


def cmd_compact(args) -> int:
    """Compact each file; the status is the worst of the files'."""
    return max(_compact_file(path, args.backup) for path in args.files)


def _compact_file(path: str, backup: bool) -> int:
    """Compact one file: 0 when done or nothing to do, 2 if it cannot be."""
    try:
        compact(path, backup=backup)
    except _FAILURES as exc:
        _print_failure(exc)
        return 2
    return 0


def cmd_gui(args) -> int:
    from . import gui
    return gui.main(args.file, debug=args.debug, templates=args.template or (),
                    include_default=not args.no_default)


def _add_no_default(sp) -> None:
    sp.add_argument("--no-default", action="store_true",
                    help="leave the default templates out and use only those named")


def _add_file_command(sub, name, func, help_text, writes=False, aliases=()):
    """Add a subcommand that works on one FILE; commands that write also get
    --backup, --compact and --no-compact."""
    sp = sub.add_parser(name, help=help_text, aliases=list(aliases))
    sp.add_argument("file", metavar="FILE")
    if writes:
        _add_write_options(sp)
    sp.set_defaults(func=func)
    return sp


def _add_write_options(sp) -> None:
    """Add the options shared by the commands that change a file."""
    sp.add_argument("--backup", action="store_true",
                    help="keep the original as FILE.bak")
    _add_force_option(sp)
    _add_compact_options(sp)
    _add_form_options(sp)


def _add_form_options(sp) -> None:
    """Add the options that name the form a file's metadata is put in."""
    sp.add_argument("--json-form", choices=JSON_FORMS, metavar="FORM",
                    help="write the metadata of a JSON file or notebook as json-ld or "
                         "plain, converting what is there")
    sp.add_argument("--xmp-form", choices=XMP_FORMS, metavar="FORM",
                    help="write metadata kept as XMP (pictures, PDF, sound, video) as "
                         "plain or rdf, converting what is there")


def _add_force_option(sp) -> None:
    """Add the option that lets a write go against what a format requires."""
    sp.add_argument("--force", action="store_true",
                    help="write even what the file's format does not allow")


def _add_compact_options(sp) -> None:
    """Add the options that say whether a write to a PDF compacts it."""
    choice = sp.add_mutually_exclusive_group()
    choice.add_argument("--compact", dest="compact", action="store_const", const=True,
                        help="drop the earlier metadata updates of a PDF, "
                             "whatever the configuration says")
    choice.add_argument("--no-compact", dest="compact", action="store_const", const=False,
                        help="keep the earlier metadata updates of a PDF in the file")


def _add_value_options(sp) -> None:
    """Add the options shared by the commands that take KEY=VALUE arguments."""
    sp.add_argument("--prefix", metavar="NAME=IRI", action="append",
                    help="declare a namespace prefix first")
    sp.add_argument("--split", metavar="TEXT",
                    help="split each VALUE into several values at TEXT, so that "
                         "--split , stores keywords=sales,finance as two values; "
                         "a key that holds one value, such as title, is not split")
    sp.add_argument("--no-split", action="store_true",
                    help="store each VALUE whole, whatever separator the configuration sets")


def _add_column_commands(sub) -> None:
    """Add the commands that describe the columns of a table."""
    names = ", ".join(field.name for field in COLUMN_FIELDS)
    sp = _add_file_command(sub, "column", cmd_column,
                           "describe one column of a table or of a workbook's sheet",
                           writes=True)
    sp.add_argument("name", metavar="NAME", help="the column's heading")
    _add_sheet_option(sp)
    sp.add_argument("fields", metavar="FIELD=VALUE", nargs="*",
                    help="FIELD is one of: %s (unless metacrud.conf changes them), or a "
                         "full key such as dcterms:source; an empty VALUE removes the field"
                         % names)
    sp = _add_file_command(sub, "columns", cmd_columns,
                           "list the columns of a table or workbook and their descriptions")
    sp.add_argument("--json", action="store_true", help="output JSON")
    _add_sheet_option(sp)


def _add_sheet_option(sp) -> None:
    sp.add_argument("--sheet", metavar="NAME",
                    help="the sheet of a workbook; not needed when it has one sheet")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="metacrud",
        description="Embed metadata inside files that survives transfer.",
    )
    p.add_argument("--version", action="version", version="metacrud " + __version__)
    sub = p.add_subparsers(dest="command", metavar="COMMAND")

    sp = _add_file_command(sub, "list", cmd_list, "show all metadata in a file", aliases=("ls",))
    sp.add_argument("--flat", action="store_true",
                    help="show each entry on one line, with its part written in front of the key")
    sp.add_argument("--json", action="store_true", help="output JSON")
    sp.add_argument("--template", metavar="NAME", nargs="?", const="", action="append",
                    help="also show the fields the file lacks of the default templates "
                         "(the configured ones, else %s) and of NAME, a template file or "
                         "a name listed by 'metacrud templates'; may be given several times"
                         % DEFAULT_TEMPLATE)
    _add_no_default(sp)

    sp = _add_file_command(sub, "get", cmd_get, "print the value(s) of one key")
    sp.add_argument("key", metavar="KEY")

    sp = _add_file_command(sub, "set", cmd_set, "create or replace keys", writes=True)
    sp.add_argument("pairs", metavar="KEY=VALUE", nargs="+")
    _add_value_options(sp)
    sp.set_defaults(append=False)

    sp = _add_file_command(sub, "add", cmd_set, "append a further value to keys", writes=True)
    sp.add_argument("pairs", metavar="KEY=VALUE", nargs="+")
    _add_value_options(sp)
    sp.set_defaults(append=True)

    sp = _add_file_command(sub, "delete", cmd_delete, "remove keys", writes=True, aliases=("rm",))
    sp.add_argument("keys", metavar="KEY", nargs="+")

    _add_file_command(sub, "clear", cmd_clear, "remove all metadata", writes=True)
    _add_column_commands(sub)

    sp = _add_file_command(sub, "prefix", cmd_prefix, "list or declare namespace prefixes",
                           writes=True)
    sp.add_argument("pairs", metavar="NAME=IRI", nargs="*")
    sp.add_argument("--remove", metavar="NAME", action="append",
                    help="stop declaring a prefix that no key uses any more")

    sp = _add_file_command(sub, "apply", cmd_apply,
                           "write a template's suggested values for the fields a file lacks",
                           writes=True)
    sp.add_argument("--template", metavar="NAME", action="append",
                    help="a template to use besides the default ones (the configured ones, "
                         "else %s): a template file or a name listed by 'metacrud "
                         "templates'; may be given several times" % DEFAULT_TEMPLATE)
    _add_no_default(sp)

    sp = sub.add_parser("check", help="report likely slips in files' metadata")
    sp.add_argument("files", metavar="FILE", nargs="+")
    sp.add_argument("--template", metavar="NAME", action="append",
                    help="a template whose fields must be set, besides the default ones; "
                         "may be given several times")
    _add_no_default(sp)
    sp.add_argument("--strict", action="store_true", help="count a warning as a failure")
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("compact", help="drop the earlier metadata updates kept in PDF files")
    sp.add_argument("files", metavar="FILE", nargs="+")
    sp.add_argument("--backup", action="store_true", help="keep each original as FILE.bak")
    sp.set_defaults(func=cmd_compact)

    sp = sub.add_parser("copy", help="copy metadata from one file to another")
    sp.add_argument("source", metavar="SOURCE")
    sp.add_argument("target", metavar="TARGET")
    sp.add_argument("--backup", action="store_true",
                    help="keep the original as TARGET.bak")
    _add_force_option(sp)
    _add_compact_options(sp)
    _add_form_options(sp)
    sp.set_defaults(func=cmd_copy)

    sp = _add_file_command(sub, "export", cmd_export,
                           "convert metadata to Turtle, RDF/XML, JSON or plain lines")
    sp.add_argument("--format", choices=("turtle", "rdfxml", "json", "lines"), default="turtle",
                    help="the form to write (default: turtle)")

    sp = sub.add_parser("templates", help="list the templates that can be used by name, "
                                          "and where each comes from")
    sp.add_argument("file", metavar="FILE", nargs="?",
                    help="list those available for this file (default: for the current folder)")
    sp.add_argument("--json", action="store_true", help="output JSON")
    sp.set_defaults(func=cmd_templates)

    sp = sub.add_parser("config", help="show the configuration files and the settings in force")
    sp.add_argument("file", metavar="FILE", nargs="?",
                    help="show what applies to this file (default: to the current folder)")
    sp.add_argument("--json", action="store_true", help="output JSON")
    sp.add_argument("--example", metavar="DIR",
                    help="write the example configuration, template and vocabulary into DIR")
    sp.set_defaults(func=cmd_config)

    sp = sub.add_parser("formats", help="list supported file formats")
    sp.set_defaults(func=cmd_formats)

    sp = sub.add_parser("terms", help="list the vocabularies, or the terms of one")
    sp.add_argument("prefix", metavar="PREFIX", nargs="?",
                    help="a vocabulary's prefix, such as dc, unit or a local one")
    sp.add_argument("search", metavar="SEARCH", nargs="?",
                    help="show only the terms whose name, label, symbol or code has this "
                         "text in it, the closest first")
    sp.add_argument("--kind", metavar="NAME",
                    help="with PREFIX unit: show only the units of this quantity kind, "
                         "such as Temperature")
    sp.add_argument("--json", action="store_true", help="output JSON")
    sp.add_argument("--ucum-license", action="store_true",
                    help="print the full license of the UCUM codes listed with the units")
    sp.set_defaults(func=cmd_terms)

    sp = sub.add_parser("gui", help="open the metadata window")
    sp.add_argument("file", metavar="FILE", nargs="?")
    sp.add_argument("--template", metavar="NAME", action="append",
                    help="show the fields of this template besides the default ones; a "
                         "template file or a name listed by 'metacrud templates'; may be "
                         "given several times")
    _add_no_default(sp)
    sp.add_argument("--debug", action="store_true",
                    help="print step timings, to find out where the window is slow")
    sp.set_defaults(func=cmd_gui)

    sp = sub.add_parser("help", help="show the guide, worked examples or a starter template")
    sp.add_argument("topic", metavar="TOPIC", nargs="?",
                    help="one of: %s" % ", ".join(name for name, _ in help_topics()))
    sp.add_argument("--markdown", action="store_true",
                    help="print the guide or the examples as Markdown, not as plain text")
    sp.set_defaults(func=cmd_help)

    sp = sub.add_parser("completion", help="print a Tab-completion script for a shell")
    sp.add_argument("shell", metavar="SHELL",
                    help="one of: %s" % ", ".join(shell_names()))
    sp.set_defaults(func=cmd_completion)
    return p


# What stops a command, each reported in one line with exit status 2.
_FAILURES = (MetacrudError, FileNotFoundError, PermissionError)


def _print_failure(exc: Exception) -> None:
    """Say on stderr why a command, or its work on one file, could not be done."""
    if isinstance(exc, FileNotFoundError):
        reason = "%s: no such file" % exc.filename
    elif isinstance(exc, PermissionError):
        reason = "%s: permission denied" % exc.filename
    else:
        reason = str(exc)
    print("metacrud: %s" % reason, file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["complete"]:
        # The words to complete are passed on untouched: they are a half-typed
        # command, which the argument parser would reject.
        return cmd_complete(argv[1:])
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except _FAILURES as exc:
        _print_failure(exc)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
