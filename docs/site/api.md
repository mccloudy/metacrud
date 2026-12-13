# Reference

Everything `import metacrud` gives, by what it is for. Each entry is the
docstring of the function or class: its arguments, what it returns, the
errors it raises and an example. The examples assume `import metacrud`, and
the tests run every one of them.

`metacrud.__version__` is the version, as text.

```{eval-rst}
.. currentmodule:: metacrud
```

## Files

Reading a file's metadata and storing it again.

```{eval-rst}
.. autofunction:: read

.. autofunction:: write

.. autofunction:: objections

.. autofunction:: compact

.. autofunction:: handler_for

.. autofunction:: supported_formats
```

## Metadata

What a file's metadata is made of, and keys as they are typed.

```{eval-rst}
.. autoclass:: Metadata
   :members:

.. autoclass:: Entry
   :members:

.. autofunction:: parse_key

.. autofunction:: format_key

.. autofunction:: format_scope

.. autofunction:: split_values

.. autoexception:: MetacrudError
```

## Checking

Looking for what may be a slip.

```{eval-rst}
.. autofunction:: check

.. autofunction:: find_problems

.. autoclass:: Finding
   :members:
```

## RDF and JSON

Writing metadata out in other forms.

```{eval-rst}
.. autofunction:: to_turtle

.. autofunction:: to_rdfxml

.. autofunction:: to_json
```

## Tables and their columns

The columns of CSV and TSV files and of workbooks.

```{eval-rst}
.. autofunction:: is_table

.. autofunction:: column_names

.. autofunction:: sheet_names

.. autofunction:: describe_columns

.. autofunction:: set_column_fields

.. autofunction:: column_fields

.. autofunction:: column_notes

.. autofunction:: column_note

.. autodata:: COLUMN_FIELDS
   :no-value:

.. autoclass:: ColumnField
   :members:

.. autoclass:: ColumnDescription
   :members:

.. autoclass:: ColumnProperty
   :members:
```

## Templates

The fields a file is expected to have.

```{eval-rst}
.. autofunction:: load_template

.. autofunction:: load_templates

.. autofunction:: combine_templates

.. autofunction:: available_templates

.. autofunction:: template_names

.. autoclass:: Template
   :members:

.. autoclass:: TemplateField
   :members:

.. autoclass:: TemplateSource
   :members:
```

## Vocabularies

The terms that keys and values are taken from.

```{eval-rst}
.. autofunction:: load_vocabulary

.. autofunction:: vocabulary_names

.. autofunction:: find_term

.. autofunction:: local_vocabularies

.. autofunction:: ucum_license_text

.. autoclass:: Vocabulary
   :members:

.. autoclass:: Term
   :members:

.. autoclass:: PartLicense
   :members:

.. autoclass:: VocabularySource
   :members:
```

## Known keys and values

What to offer someone who is typing a key or a value.

```{eval-rst}
.. autofunction:: known_keys

.. autofunction:: describe_key

.. autofunction:: complete_key

.. autofunction:: suggest_key

.. autoclass:: KeyChoice
   :members:

.. autoclass:: Completion
   :members:

.. autofunction:: value_choices

.. autofunction:: matching_values

.. autofunction:: unit_fits_kind

.. autoclass:: ValueChoice
   :members:
```

## Configuration

The settings of `metacrud.conf`.

```{eval-rst}
.. autofunction:: load_config

.. autoclass:: Config
   :members:

.. autoclass:: ConfigFile
   :members:
```

## Help and shell completion

The texts that come with metacrud.

```{eval-rst}
.. autofunction:: help_text

.. autofunction:: help_topics

.. autofunction:: example_files

.. autofunction:: write_examples

.. autofunction:: completion_script
```
