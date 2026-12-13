# Using metacrud from Python

Everything the command does can be done from Python with `import metacrud`.
metacrud needs nothing but Python's standard library (h5py only for HDF5 and
NetCDF-4 files). This page walks through the main uses; the
[reference](api.md) describes every function and class, with its arguments,
what it returns, the errors it raises and an example.

## Reading and writing

```python
import metacrud

md = metacrud.read("report.pdf")
md.set("dc:title", ["Q3 Sales"])
md.add("dc:creator", "Jane Doe")
md.set("qudt:hasUnit", ["unit:DEG_C"], scope=("column", "air_temp"))
metacrud.write("report.pdf", md)

for entry in metacrud.read("report.pdf").entries:
    print(entry.scope, entry.key, entry.value)

metacrud.write("report.pdf", md, compact=False)     # keep the PDF's earlier metadata updates
notes = metacrud.write("old.gif", md)               # what the user should be told, usually []
metacrud.write("data.json", md, json_form="plain")  # the form a JSON file with no metadata gets
metacrud.write("data.json", md, json_form="json-ld", keep_form=False)   # convert what is there
metacrud.compact("report.pdf")                      # drop them; True if the file changed
```

## Checking, and writing RDF

Looking for slips, and writing the metadata as RDF:

```python
for finding in metacrud.check("weather.csv"):       # Finding: severity, scope, key, message
    print(finding.line("weather.csv"))
problems = metacrud.find_problems(md, template, header)   # the same for metadata in hand

turtle = metacrud.to_turtle(md)                     # RDF in Turtle
rdfxml = metacrud.to_rdfxml(md)                     # the same statements as RDF/XML
listing = metacrud.to_json(md)                      # the plain listing of `list --json`
```

`metacrud.parse_key("title")` turns what a user types into `(scope, key)`,
resolving aliases and bare names. `metacrud.split_values("dc:subject",
"sales, finance", ",")` gives `["sales", "finance"]`, as `--split ,` does on
the command line; a key that holds one value is returned whole.

## Columns of a table

The columns of a CSV or TSV table can be described by short field names
(`unit`, `kind`, `type`, `desc`; the table is `metacrud.COLUMN_FIELDS`) or by
any full key (`"dcterms:source"`):

```python
header = metacrud.column_names("weather.csv")       # the headings of the header row
md = metacrud.read("weather.csv")
notes = metacrud.set_column_fields(md, "air_temp", {"unit": "DEG_C", "type": "decimal"},
                                  header)
metacrud.write("weather.csv", md)
for note in notes:                                 # an unknown unit or column: stored, and
    print(note)                                    # reported here, never in the file

for column in metacrud.describe_columns(md, header):
    print(column.name, column.in_header, column.text("unit"), column.other_keys)
    for prop in column.properties():               # every key: the four fields, then the rest
        print(prop.key, prop.values, prop.text(short=True))
```

The configuration can add to those fields and take some away
(`[column fields]` in `metacrud.conf`). `metacrud.column_fields(config)` gives
the fields in force, which the functions above take as `usual`:

```python
usual = metacrud.column_fields(metacrud.load_config("weather.csv"))
metacrud.set_column_fields(md, "air_temp", {"source": "Station log"}, header, usual)
columns = metacrud.describe_columns(md, header, usual)
```

`Metadata.by_scope()` gives the entries grouped by the part of the file they
describe, and `metacrud.format_scope(("column", "air_temp"))` writes a part as
it appears in a key.

## Templates and configuration

Templates say which fields a file should have:

```python
template = metacrud.load_template()                 # the 15 Dublin Core elements
template = metacrud.load_template("team.template")  # or a template file
template = metacrud.load_template("team")           # or one in a configured library

config = metacrud.load_config("report.pdf")         # the metacrud.conf files that apply to a file
config.libraries, config.default_templates         # also vocabulary_folders, short_names, split,
                                                   # compact, json_form, column_fields, files
metacrud.available_templates(config)                # each name and the folder it comes from
template = metacrud.load_template(None, config)     # the configured default templates

both = metacrud.load_templates(["ttrpg", "astronomy"], config)   # the default, then these two
only = metacrud.load_templates(["ttrpg"], config, include_default=False)
both = metacrud.combine_templates([template, only]) # or combine templates already loaded
for title, fields in both.sections():              # each template's heading and own fields
    print(title, [field.label() for field in fields])

md = metacrud.read("report.pdf")
for field in template.missing(md):                 # fields with no value in the file
    print(field.label(), field.suggestion)

template.fill(md, template.fields[0], "Q3 Sales")  # set one field
template.apply_suggestions(md)                     # set every suggested value md lacks
metacrud.write("report.pdf", md)
```

## Vocabularies

The vocabularies say what a term means:

```python
term = metacrud.find_term("dc:title")               # None if no vocabulary has the term
print(term.label, term.definition, term.value)     # value: "text", "date", "resource" or ""

unit = metacrud.find_term("unit:DEG_C")
print(unit.label, unit.symbol, unit.quantity_kinds)

for prefix in metacrud.vocabulary_names():          # csvw, dc, dcmitype, dcterms, quantitykind, unit
    vocabulary = metacrud.load_vocabulary(prefix)
    print(vocabulary.title, vocabulary.version, vocabulary.license, len(vocabulary.terms))

config = metacrud.load_config("weather.csv")        # local vocabularies come from its folders
for source in metacrud.local_vocabularies(config):  # prefix, folder, hidden_by
    vocabulary = metacrud.load_vocabulary(source.prefix, config)
    print(vocabulary.path, [term.key() for term in vocabulary.keys()])
    for key in vocabulary.value_keys():            # the keys that take its terms as values
        print(key, [term.key() for term in vocabulary.values_of(key)])
```

`find_term`, `load_vocabulary`, `vocabulary_names`, `known_keys`,
`describe_key`, `suggest_key` and `value_choices` take the configuration as
`config`; without it they read the one of the current folder.

## The example set and the help

The example configuration, template and vocabulary:

```python
for name, text in metacrud.example_files():         # "metacrud.conf", "templates/weather.template", ...
    print(name, len(text))
metacrud.write_examples("examples")                 # never replaces a file
```

The built-in help is available as text:

```python
for topic, description in metacrud.help_topics():   # syntax, examples, template, config, vocabulary
    print(topic, description)
guide = metacrud.help_text("syntax")                # the guide, as plain text
source = metacrud.help_text("syntax", markdown=True)  # the Markdown it is written in
```

## Known keys and values

Known keys can be listed, described, completed and suggested, as the window
and shell completion do:

```python
choices = metacrud.known_keys()                        # KeyChoice: key, label, definition, group, single
metacrud.describe_key("author").description()          # "Creator  Short for dc:creator.  An entity ..."
metacrud.complete_key("dc:cre", choices).text          # "dc:creator"
metacrud.suggest_key("dc:creater")                     # "dc:creator"; None when nothing is close
script = metacrud.completion_script("bash")            # also "zsh", "powershell"
```

Some keys take their value from a list, which can be asked for and searched:

```python
units = metacrud.value_choices("qudt:hasUnit")         # ValueChoice: value, label, symbol, ...
metacrud.matching_values("hPa", units)[0].value        # "unit:HectoPA"; the closest first
metacrud.value_choices("dc:type")                      # dcmitype:Dataset, dcmitype:Image, ...
metacrud.value_choices("csvw:datatype")                # string, integer, decimal, ...
metacrud.value_choices("dc:title")                     # []: any text

md = metacrud.read("weather.csv")                      # a column that has a quantity kind
metacrud.value_choices("qudt:hasUnit", ("column", "air_temp"), md)   # gets its units first
```

A value that is on no list is still accepted, and so is a key that is not
known: none of this restricts what can be stored.

## Errors

Every error metacrud reports is a `metacrud.MetacrudError`, with a one-line
message written for the person who made the request; one about a file names
the file first. A file that cannot be opened at all raises Python's own
`OSError`. Whatever the error, the file is left as it was.

```python
try:
    metacrud.write("report.pdf", md)
except metacrud.MetacrudError as error:
    print("metacrud:", error)
```
