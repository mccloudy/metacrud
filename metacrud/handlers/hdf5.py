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

"""HDF5 files: the entries are attributes.  Needs the h5py package.

HDF5 is too large a format to write safely with code of metacrud's own, so
this is the one handler that uses a library that does not come with Python.
metacrud itself needs nothing but Python; a file of this kind is refused,
with a sentence saying why, on a machine where h5py is not installed.

    any key               an attribute of the root group, named by the key
                          in full: dc:title, column[depth].qudt:hasUnit
    the prefixes in use   the attribute metacrud:prefixes of the root group

Every such attribute is a text string in UTF-8.  A key with several values
has them one to a line.  Attributes metacrud did not write stay as they are.

A dataset is not taken for a column; `column[casts/depth]` is a name like
any other.  An earlier version kept a key about a column named as a dataset
in that dataset's attributes; that is still read, and moved to the root
group on the next write.

h5py changes the file in place and decides where in it the attributes go,
so a file is not byte for byte what it was after a write, nor after its
metadata is cleared again; its groups, datasets and other attributes are
what they were.

A NetCDF-4 file is an HDF5 file, and the NetCDF handler passes one here
with the attribute names its conventions have (`title` and the rest), which
are kept as copies of their keys.
"""
from __future__ import annotations

import io
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..model import Entry, MetacrudError, Metadata
from ..registry import Handler, register
from . import nativeattrs
from .nativeattrs import (COLUMN, NativeNames, Wanted, change_notes, copy_notes, declared_among,
                          entries_among, part_entries, part_keys, with_those_of_parts)

SIGNATURE = b"\x89HDF\r\n\x1a\n"
NEEDS_H5PY = "HDF5 needs the h5py package"
UNREADABLE = "HDF5 file cannot be read"
# What h5py raises for a file or an attribute it cannot make sense of.
_FAILURES = (OSError, RuntimeError, ValueError, KeyError, TypeError)


def _h5py() -> Any:
    """The h5py package.  Raises MetacrudError where it is not installed."""
    try:
        import h5py
    except ImportError:
        raise MetacrudError(NEEDS_H5PY)
    return h5py


def _text(attributes: Any, name: str) -> Optional[str]:
    """An attribute's value as text, or None when it is not one text string
    metacrud can keep exactly."""
    try:
        value = attributes[name]
    except _FAILURES:
        return None
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if not isinstance(value, str) or "\x00" in value:
        return None
    return str(value)


def _named(attributes: Any) -> List[Tuple[str, Optional[str]]]:
    """The attributes of a group or dataset, each as its name and its text."""
    return [(name, _text(attributes, name)) for name in attributes]


class _Datasets:
    """Gathers the datasets of a file by their paths as h5py visits them."""

    def __init__(self, dataset_class: type) -> None:
        self.dataset_class = dataset_class
        self.found: Dict[str, Any] = {}

    def visit(self, name: str, item: Any) -> None:
        if isinstance(item, self.dataset_class):
            self.found[name] = item


def _datasets(file: Any, h5py: Any) -> Dict[str, Any]:
    gathered = _Datasets(h5py.Dataset)
    file.visititems(gathered.visit)
    return gathered.found


def read(data: bytes, native: NativeNames = ()) -> Metadata:
    """The metadata of an HDF5 file.  `native` are the attribute names the
    file's conventions have for some keys.  Raises MetacrudError."""
    h5py = _h5py()
    md = Metadata()
    try:
        with h5py.File(io.BytesIO(data), "r") as file:
            present = _named(file.attrs)
            entries, foreign = entries_among(present, native)
            declared = declared_among(present)
            md.entries.extend(with_those_of_parts(entries, [
                entry for name, dataset in _datasets(file, h5py).items()
                for entry in part_entries(_named(dataset.attrs), declared, (COLUMN, name))]))
    except _FAILURES:
        raise MetacrudError(UNREADABLE)
    md.prefixes.update(declared)
    md.opaque = foreign
    md.notes.extend(copy_notes(present, native))
    return md


def write(data: bytes, md: Metadata, native: NativeNames = ()) -> bytes:
    """The content of an HDF5 file with its metadata made md.  Raises MetacrudError."""
    h5py = _h5py()
    buffer = io.BytesIO(data)
    try:
        with h5py.File(buffer, "r+") as file:
            changed = _write_into(file, md, native, h5py)
    except _FAILURES:
        raise MetacrudError(UNREADABLE)
    return buffer.getvalue() if changed else data


def _write_into(file: Any, md: Metadata, native: NativeNames, h5py: Any) -> bool:
    """Make the attributes of an open file hold md; whether anything changed."""
    present = _named(file.attrs)
    wanted = Wanted(md, present, native)
    was = declared_among(present)
    foreign = entries_among(present, native)[1]
    changes = [(file.attrs, present, [name for name, _ in present if name not in foreign],
                wanted.globals)]
    for dataset in _datasets(file, h5py).values():
        held = _named(dataset.attrs)
        changes.append((dataset.attrs, held, list(part_keys(held, was)), {}))
    return any([_update(attributes, held, ours, texts)
                for attributes, held, ours, texts in changes])


def _update(attributes: Any, held: Sequence[Tuple[str, Optional[str]]], ours: Sequence[str],
            wanted: Mapping[str, str]) -> bool:
    """Make metacrud's attributes of a group or dataset those wanted;
    whether anything changed."""
    texts = dict(held)
    changed = False
    for name in ours:
        if name not in wanted:
            del attributes[name]
            changed = True
    for name, text in wanted.items():
        if name in ours and texts[name] == text:
            continue
        # Someone else's attribute of this name is replaced, as the user asked.
        if name in texts:
            del attributes[name]
        attributes[name] = text
        changed = True
    return changed


def taken_in(data: bytes, md: Metadata) -> List[Entry]:
    """The entries that someone else's attributes become once the file
    declares the prefixes md uses.  Raises MetacrudError."""
    h5py = _h5py()
    try:
        with h5py.File(io.BytesIO(data), "r") as file:
            return nativeattrs.taken_in(_named(file.attrs), md, [
                ((COLUMN, name), _named(dataset.attrs))
                for name, dataset in _datasets(file, h5py).items()])
    except _FAILURES:
        raise MetacrudError(UNREADABLE)


def write_notes(old: bytes, new: bytes) -> List[str]:
    """What the user is to be told about someone else's attributes of the
    root group after a write."""
    h5py = _h5py()
    with h5py.File(io.BytesIO(old), "r") as before, h5py.File(io.BytesIO(new), "r") as after:
        return change_notes(_named(before.attrs), _named(after.attrs))


@register
class Hdf5Handler(Handler):
    name = "hdf5"
    description = "HDF5 (needs the h5py package)"
    extensions = (".h5", ".hdf5")
    storage = "attributes of the root group, and of the datasets"
    binary = True
    # Other formats are HDF5 underneath and begin as it does.
    shared_signature = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(SIGNATURE)

    def read_bytes(self, data: bytes) -> Metadata:
        return read(data)

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        return write(data, md)

    def taken_in(self, data: bytes, md: Metadata) -> List[Entry]:
        return taken_in(data, md)

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        return write_notes(old, new)
