# Installing

metacrud needs Python 3.8 or later and nothing else. One kind of file is the
exception: HDF5 and NetCDF-4 files are handled through the h5py package
(`pip install h5py`), and are refused with a sentence saying so where it is
missing.

## With pip

```text
pip install --pre metacrud
pip install --pre "metacrud[hdf5]"
```

The first gives the `metacrud` and `mcrud` commands and the library; the
second brings h5py with it. The versions so far are pre-releases, which pip
installs only with `--pre`. From a copy of the source, `pip install .` does
the same.

## Without installing

The whole tool is one file, `dist/metacrud.pyz`, which Python runs as it is:

```text
python dist/metacrud.pyz list report.pdf
```

From a copy of the source, `python -m metacrud list report.pdf` does the
same.

## The command and the right-click entry

The installers below put the `metacrud` command, its short name `mcrud` and a
right-click "Show metadata" entry in place for the current user. Nothing is
installed system-wide.

```{include} ../../integration/README.md
:start-after: "administrator rights are needed."
```
