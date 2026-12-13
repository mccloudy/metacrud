# A template library and `metacrud.conf`

A team keeps its templates in a folder (on the machine, on a shared drive or in
a checked-out repository) and tells metacrud where it is, once. A template in
such a library is a file `NAME.template` and is used by name:
`--template team`. metacrud never fetches templates from the internet.

The folder is named in a configuration file, `metacrud.conf`:

```
[templates]
library =
    ~/metacrud-templates
    //server/share/team-templates
default = team

[window]
short names = yes

[values]
split = ;

[pdf]
compact = no

[json]
form = plain

[column fields]
source = dcterms:source
type =
```

- `library`: one folder on each line, searched in that order, then the
  built-in template. A relative folder is beside the `metacrud.conf` naming it.
  A library template named `dublin-core` replaces the built-in one.
- `default`: the template used on every file, in the window too, in place of
  `dublin-core`. For several, write one on each line.
- `short names`: whether the window's column views start with "Short names" checked.
- `view`: the view the window opens with: `sectioned` (the default), `all entries`,
  `column outline` or `column form`.
- `sections`: how the sections of the sectioned view start: `expanded` (the
  default) or `collapsed`.
- `split`: a separator `set` and `add` split values at, as if `--split` were
  typed each time; `--no-split` turns it off for one command.
- `compact`: whether a write to a PDF drops the earlier metadata updates
  (`yes` unless set); `--compact` and `--no-compact` decide for one command.
- `form`: the form a JSON file or notebook gets its metadata in: `json-ld`
  (the default: a standard other software reads) or `plain` (two simple
  lists for your own scripts). A file that has metadata keeps its form;
  `--json-form` converts it.
- `form` under `[xmp]`: the form a picture, PDF, sound or video file gets
  its metadata in: `plain` (the default: readable lines) or `rdf` (structures
  and links for RDF tools). A file that shows a form keeps it; `--xmp-form`
  converts it.
- `[column fields]`: the fields every column of a table is described by, in
  the window's column views and by short name in `metacrud column`. Each line
  is a short name, then the key it is stored under; the built-in ones are
  `unit`, `kind`, `type` and `desc`. A name with nothing after the `=` takes
  a field away. Added fields are listed before the description. Taking a
  field away removes nothing from a file: a value already stored is still
  shown, and the key can still be typed in full.

Up to three files are read. The user's wins over the project's, the project's
over the system's, and a command-line option over all of them:

| Level | Linux | Windows |
|---|---|---|
| user | `~/.config/metacrud/metacrud.conf` (or under `$XDG_CONFIG_HOME`) | `%APPDATA%\metacrud\metacrud.conf` |
| project | the nearest `metacrud.conf` in the file's folder or a folder above it | the same |
| system | `/etc/metacrud/metacrud.conf` | `%PROGRAMDATA%\metacrud\metacrud.conf` |

The column fields of all three levels are used together; where two files
give the same short name, the user's wins.

Library folders of all three levels are searched, the user's first, so
sharing a set of templates can be as simple as putting a `metacrud.conf`
with `library = templates` and that folder at the top of a shared drive or
repository. A folder named `templates` beside any of the three files is a
library without being listed, and is searched after the listed ones.
`METACRUD_CONFIG` names one file to read in place of the three (only listed
folders are then searched); `METACRUD_TEMPLATES` adds library folders that
are searched first.

`metacrud templates` lists the names that can be used and the folder each comes
from; `metacrud config` shows which files were looked for and the settings in
force. A setting metacrud does not know is an error naming the file. metacrud
only reads these files; it never writes them.
