# Example files

The files that the worked examples act on. The examples themselves, with every
command and its output, are in [`metacrud/help/examples.md`](../../metacrud/help/examples.md)
(`metacrud help examples`), and the guide is
[`metacrud/help/guide.md`](../../metacrud/help/guide.md) (`metacrud help syntax`).

| File | What the example shows |
|---|---|
| `report.docx` | A Word document given the standard Dublin Core fields |
| `weather.csv` | A data table whose columns are described, with units |
| `ingest.py` | A source file given a title, owner, authors and license |
| `photo.jpg` | A photo given a title, creator and rights information |
| `team.template` | A template: the fields a team expects, with suggested values |

`before/` holds the files as they start and `after/` the same files once the
commands in the examples have been run. To follow along, copy `before/` and
`team.template` into a folder of your own and type the commands there.

The test suite runs every command in the guide and the examples on copies of
the `before` files and compares the results with the documented output and
with the `after` files, so do not edit these files by hand. If an example
changes, run its commands again and replace the `after` file.
