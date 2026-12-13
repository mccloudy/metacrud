# metacrud

Embed metadata inside files that survives transfer.

metacrud stores facts about a file inside the file itself, as `key = value`
pairs, so they travel with it between computers and file systems. Each kind
of file keeps them in its own standard place (XMP in pictures and PDF files,
document properties in Office files, a block of comment lines in text, CSV
and source code), and one tool gives the same view of all of them, from the
command line, in a window, and from Python.

```console
$ metacrud set report.pdf title="Q3 sales report" author="Jane Doe"
$ metacrud list report.pdf
dc:title    Q3 sales report
dc:creator  Jane Doe
```

```{toctree}
:maxdepth: 2
:caption: Using the tool

install
guide
examples
commands
window
templates
configuration
vocabularies
terms
formats
```

```{toctree}
:maxdepth: 2
:caption: Using metacrud as a library

library
api
```

```{toctree}
:maxdepth: 1
:caption: About

principles
changelog
license
development
```
