# Vocabularies of your own

A team can keep its own vocabulary in a folder, and metacrud then offers its
keys and values in the window and in Tab completion, notes near misses, and
knows its prefix without a declaration. Nothing is fetched from the internet.

A vocabulary is a folder inside a vocabulary folder, named after its prefix:

```
vocabularies/
    wx/
        weather.ttl
        vocabulary.conf      optional
```

Vocabulary folders are a folder named `vocabularies` beside any
`metacrud.conf`, the folders listed under `[vocabularies] library` (one to a
line, as for templates), and those in `METACRUD_VOCABULARIES`. The folder
holds one vocabulary file:

| File | What it is |
|---|---|
| `.ttl` | Turtle |
| `.jsonld` | JSON-LD whose `@context` is written in the file |
| `.vocabulary` | a hand-written list: `key NAME = description`, `value NAME = description`, `values of KEY = NAME, NAME` |
| `.json` | an index in the form of the bundled ones (`metacrud/vocabularies/`) |

A template says what a file is expected to have; a vocabulary says where a
key comes from and which values it takes. For Turtle and JSON-LD metacrud
works the second out: a property is a key, and the things whose type is a
property's `rdfs:range` are that key's values. A `vocabulary.conf` beside the
file replaces that with exactly what it names:

```
[vocabulary]
prefix = wx

[keys]
terms =
    station
    sensorType

[values of wx:sensorType]
type = wx:SensorType
except = Prototype

[values of dc:subject]
under = wx:Phenomenon
```

`terms` lists names, `type` takes every term of a class, `under` every term
below one in the hierarchy (`skos:broader`, `rdfs:subClassOf`), `except`
takes names away. `metacrud terms wx` shows the keys and the values of each
key that result. A local vocabulary with the prefix of a bundled one is used
in its place.

The Turtle reader handles what vocabularies are normally written in (not
TriG or quoted statements), and a JSON-LD context given as an address is
refused; either is reported with the file's name, and for Turtle the line.

An example of all of it, with every setting explained in comments, ships
with the tool: `metacrud help config` and `metacrud help vocabulary` print the
two settings files, and `metacrud config --example DIR` writes them into a
folder with a small vocabulary and a template. The installers put the set in
`~/.config/metacrud/examples` (Windows: `%APPDATA%\metacrud\examples`), where
it is not in use until copied or pointed at.
