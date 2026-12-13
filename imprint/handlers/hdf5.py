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

HDF5 is too large a format to write safely with code of imprint's own, so
this is the one handler that uses a library that does not come with Python.
imprint itself needs nothing but Python; a file of this kind is refused,
with a sentence saying why, on a machine where h5py is not installed.

    any key                             an attribute of the root group,
                                        named by the key in full: dc:title
    a key about a column that is a      an attribute of that dataset, named
    dataset: column[depth].qudt:hasUnit by the key: qudt:hasUnit
    a key about any other part          an attribute of the root group
    the prefixes in use                 the attribute imprint:prefixes

A dataset in a group is the column named by its path, `casts/depth`.  Every
such attribute is a text string in UTF-8.  A key with several values has
them one to a line.  Attributes imprint did not write stay as they are.

h5py changes the file in place and decides where in it the attributes go,
so a file is not byte for byte what it was after a write, nor after its
metadata is cleared again; its groups, datasets and other attributes are
what they were.

A NetCDF-4 file is an HDF5 file, and the NetCDF handler passes one here
with the attribute names its conventions have (`title` and the rest).
"""
from __future__ import annotations

import io
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..model import ImprintError, Metadata
from ..registry import Handler, register
from .nativeattrs import (COLUMN, NativeNames, Wanted, declared_among, entries_among,
                          newly_read, not_ours, part_entries, part_keys)

SIGNATURE = b"\x89HDF\r\n\x1a\n"
NEEDS_H5PY = "HDF5 needs the h5py package"
UNREADABLE = "HDF5 file cannot be read"
THEIR_OWN = "the file has an attribute %s of its own"
# What h5py raises for a file or an attribute it cannot make sense of.
_FAILURES = (OSError, RuntimeError, ValueError, KeyError, TypeError)


def _h5py() -> Any:
    """The h5py package.  Raises ImprintError where it is not installed."""
    try:
        import h5py
    except ImportError:
        raise ImprintError(NEEDS_H5PY)
    return h5py


def _text(attributes: Any, name: str) -> Optional[str]:
    """An attribute's value as text, or None when it is not one text string
    imprint can keep exactly."""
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
    file's conventions have for some keys.  Raises ImprintError."""
    h5py = _h5py()
    md = Metadata()
    try:
        with h5py.File(io.BytesIO(data), "r") as file:
            present = _named(file.attrs)
            entries, foreign = entries_among(present, native)
            md.entries.extend(entries)
            declared = declared_among(present)
            for name, dataset in _datasets(file, h5py).items():
                md.entries.extend(part_entries(_named(dataset.attrs), declared, (COLUMN, name)))
    except _FAILURES:
        raise ImprintError(UNREADABLE)
    md.prefixes.update(declared)
    md.opaque = foreign
    return md


def write(data: bytes, md: Metadata, native: NativeNames = (),
          native_prefixes: Sequence[str] = ()) -> bytes:
    """The content of an HDF5 file with its metadata made md.  Raises ImprintError."""
    h5py = _h5py()
    buffer = io.BytesIO(data)
    try:
        with h5py.File(buffer, "r+") as file:
            changed = _write_into(file, md, native, native_prefixes, h5py)
    except _FAILURES:
        raise ImprintError(UNREADABLE)
    return buffer.getvalue() if changed else data


def _write_into(file: Any, md: Metadata, native: NativeNames,
                native_prefixes: Sequence[str], h5py: Any) -> bool:
    """Make the attributes of an open file hold md; whether anything changed."""
    datasets = _datasets(file, h5py)
    present = _named(file.attrs)
    wanted = Wanted(md, datasets, present, native, native_prefixes)
    was = declared_among(present)
    foreign = entries_among(present, native)[1]
    changes = [(file.attrs, present, [name for name, _ in present if name not in foreign],
                wanted.globals)]
    for name, dataset in datasets.items():
        held = _named(dataset.attrs)
        changes.append((dataset.attrs, held, list(part_keys(held, was)),
                        wanted.of_column.get(name, {})))
    for _, held, ours, texts in changes:
        taken = newly_read(held, was, wanted.prefixes) or not_ours(held, ours, texts)
        if taken is not None:
            raise ImprintError(THEIR_OWN % taken)
    return any([_update(attributes, held, ours, texts)
                for attributes, held, ours, texts in changes])


def _update(attributes: Any, held: Sequence[Tuple[str, Optional[str]]], ours: Sequence[str],
            wanted: Mapping[str, str]) -> bool:
    """Make imprint's attributes of a group or dataset those wanted;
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
        if name in ours:
            del attributes[name]
        attributes[name] = text
        changed = True
    return changed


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
