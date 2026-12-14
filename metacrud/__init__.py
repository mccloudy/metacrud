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

"""metacrud - embed metadata inside files that survives transfer.

The metadata of a file is read, changed and stored again:

    >>> import metacrud
    >>> md = metacrud.Metadata()
    >>> md.set("dc:title", ["Harbor survey"])
    >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
    >>> md.lines()[-2:]
    ['dc:title = Harbor survey', 'column[depth].qudt:hasUnit = unit:M']

What there is, by what it is for:

    files         read, write, objections, compact, handler_for,
                  supported_formats
    metadata      Metadata, Entry, parse_key, format_key, format_scope,
                  split_values, MetacrudError
    checking      check, find_problems, Finding
    RDF           to_turtle, to_rdfxml, to_json
    tables        is_table, column_names, sheet_names, describe_columns,
                  set_column_fields, column_fields, column_notes,
                  column_note, COLUMN_FIELDS, ColumnField,
                  ColumnDescription, ColumnProperty
    templates     load_template, load_templates, combine_templates,
                  available_templates, template_names, Template,
                  TemplateField, TemplateSource
    vocabularies  load_vocabulary, vocabulary_names, find_term,
                  local_vocabularies, ucum_license_text, Vocabulary, Term,
                  PartLicense, VocabularySource
    keys, values  known_keys, describe_key, complete_key, suggest_key,
                  KeyChoice, Completion, value_choices, matching_values,
                  unit_fits_kind, ValueChoice
    settings      load_config, Config, ConfigFile
    help          help_text, help_topics, example_files, write_examples,
                  completion_script

Each has a docstring with its arguments, what it returns, the errors it
raises and an example; the examples assume ``import metacrud``.  Every error
metacrud reports is a MetacrudError.
"""
from .model import (Metadata, Entry, MetacrudError, parse_key, format_key, format_scope,
                    split_values)
from .registry import compact, handler_for, objections, read, write, supported_formats
from .template import (Template, TemplateField, TemplateSource, available_templates,
                       combine_templates, load_template, load_templates, template_names)
from .config import Config, ConfigFile, load_config
from .vocabulary import (PartLicense, Term, Vocabulary, VocabularySource, find_term,
                         load_vocabulary, local_vocabularies, ucum_license_text,
                         vocabulary_names)
from .guide import example_files, help_text, help_topics, write_examples
from .keys import Completion, KeyChoice, complete_key, describe_key, known_keys, suggest_key
from .completion import completion_script
from .values import ValueChoice, matching_values, unit_fits_kind, value_choices
from .columns import (COLUMN_FIELDS, ColumnDescription, ColumnField, ColumnProperty,
                      column_fields, column_names, column_note, column_notes, describe_columns,
                      is_table, set_column_fields, sheet_names)
from .checks import Finding, check, find_problems
from .export import to_json, to_rdfxml, to_turtle

__version__ = "0.1.0a2.dev0"
__all__ = [
    "Metadata", "Entry", "MetacrudError", "parse_key", "format_key", "format_scope",
    "split_values",
    "compact", "handler_for", "objections", "read", "write", "supported_formats",
    "Template", "TemplateField", "load_template", "load_templates",
    "combine_templates", "TemplateSource", "available_templates",
    "template_names", "Config", "ConfigFile", "load_config",
    "PartLicense", "Term", "Vocabulary", "find_term", "load_vocabulary", "vocabulary_names",
    "ucum_license_text", "VocabularySource", "local_vocabularies",
    "help_text", "help_topics", "example_files", "write_examples",
    "Completion", "KeyChoice", "complete_key", "describe_key", "known_keys", "suggest_key",
    "completion_script",
    "ValueChoice", "matching_values", "unit_fits_kind", "value_choices",
    "COLUMN_FIELDS", "ColumnDescription", "ColumnField", "ColumnProperty", "column_fields",
    "column_names",
    "column_note",
    "column_notes",
    "describe_columns", "is_table", "set_column_fields", "sheet_names",
    "Finding", "check", "find_problems",
    "to_json", "to_rdfxml", "to_turtle",
    "__version__",
]
