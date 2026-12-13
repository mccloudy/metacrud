# Looking up terms

The terms of Dublin Core and CSV on the Web and the QUDT units and quantity
kinds are bundled, so
they can be looked up without a network connection:

```
metacrud terms              # the vocabularies, with version and license
metacrud terms dc           # the 15 Dublin Core elements and what each means
metacrud terms dcterms      # the wider DCMI Metadata Terms
metacrud terms csvw         # the CSV on the Web properties, used to describe columns
metacrud terms unit         # QUDT units: name, label, symbol, UCUM code, quantity kinds
metacrud terms quantitykind # QUDT quantity kinds
metacrud terms dcmitype     # the DCMI document types, the values of dc:type

metacrud terms unit hPa                        # search: a name, word, symbol or code
metacrud terms unit celsius --kind Temperature # only the units of one quantity kind
```

A search shows the closest match first. `--json` gives the same information
for other programs.

The vocabularies that come with metacrud, their versions and licenses, what
each index keeps of its vocabulary and the notices their licenses require
are on the [License](license.md) page, and `metacrud help licenses` prints
the notices from the installed tool.
