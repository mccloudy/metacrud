# Templates

A template is a list of fields every file should have. The built-in one,
`dublin-core`, is the 15 Dublin Core elements: title, creator, subject,
description, publisher, contributor, date, type, format, identifier, source,
language, relation, coverage and rights.

A template never puts a blank field into a file. It shows what is missing:

```
metacrud list report.pdf --template
```

prints the file's metadata, then the template fields it has no value for. The
window's "Sectioned" view shows the same fields as gray rows below the stored
ones; double-click a gray row to fill it in.

## Writing your own template

The guide has a fuller section on templates, and `metacrud help template`
prints a commented starter to save and edit
(`metacrud help template > team.template`).

A template is a small text file, one field per line, in the same form as the
metadata itself:

```
# Fields every dataset in the team should have
@prefix acme = http://acme.example/ns/

dc:title
dc:creator
dc:publisher = Acme Ltd
dc:rights = CC BY 4.0
acme:reviewed = no
column[air_temp].qudt:hasUnit = unit:DEG_C
```

- A key on its own is a field that should be filled in.
- `key = value` also suggests a value. A suggestion is shown, and offered in
  the window's edit box, but is not stored until someone confirms it.
- The aliases work here too (`title`, `author`, `publisher`, ...).
- A prefix that is not built in must be declared with an `@prefix` line.
- Lines starting with `#` are comments.
- `@title Weather team` gives the heading the template's fields are shown
  under; without it the heading is the file's name.

Use it by giving its path:

```
metacrud list data.csv --template team.template
metacrud gui  data.csv --template team.template
```

To write every suggested value the file lacks in one go:

```
metacrud apply data.csv --template team.template
```

`apply` never replaces a value the file already has and never writes a blank.
The window's "Apply suggestions" button does the same, and takes effect on Save.

## Several templates on one file

A template you name is used together with the default one (`dublin-core`,
unless `metacrud.conf` says otherwise), and `--template` can be given more
than once:

```
metacrud list notes.md --template ttrpg --template astronomy
metacrud list notes.md --template ttrpg --no-default
```

- The default comes first, then the others in the order named.
  `--no-default` leaves the default out.
- `metacrud list` prints one "Not set" list per template. A field that two
  templates have is listed once, under the first.
- When two templates suggest a value for the same key, the last one wins.
- Two templates that give one prefix different addresses cannot be combined.
- In the window, the Templates button lists the templates with check boxes.
  The "Sectioned" view shows the entries under a heading per template
  ("Template dublin-core"), and those in no template under the name of their
  key's vocabulary; "All entries" lists them with no headings. The Add
  dialog groups the keys it offers by vocabulary only.

Nothing about the templates used is stored in the file.
