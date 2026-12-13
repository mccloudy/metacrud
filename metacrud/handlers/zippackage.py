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

"""What the document formats that are ZIP packages of XML parts share.

Office Open XML and OpenDocument both keep standard properties in fields of
their own and everything else as named text properties, and both are
changed by copying the package with a few parts replaced or added.
"""
from __future__ import annotations

import io
import re
import zipfile
from typing import Dict, List, Tuple

from ..model import Entry, MetacrudError, format_key, parse_key

PREFIX_NAME = "@prefix "
_NUMBERED = re.compile(r"#\d+$")


def exact_in_xml(value: str) -> bool:
    """Whether a value comes back from a field of the format exactly as given."""
    return value != "" and value == value.strip() and "\r" not in value


def named_properties(entries: List[Entry], prefixes: Dict[str, str]) -> List[Tuple[str, str]]:
    """The name and text of the property for each prefix declaration and entry.

    An entry's property is named by its full key; a second value of one key
    gets "#2" after the name, since names must differ.
    """
    properties = [(PREFIX_NAME + prefix, iri) for prefix, iri in prefixes.items()]
    counts: Dict[str, int] = {}
    for entry in entries:
        name = format_key(entry.scope, entry.key)
        counts[name] = counts.get(name, 0) + 1
        numbered = name if counts[name] == 1 else "%s#%d" % (name, counts[name])
        properties.append((numbered, entry.value))
    return properties


def take_property(name: str, value: str, entries: List[Entry], prefixes: Dict[str, str]) -> bool:
    """Add what a named text property holds to entries or prefixes.

    Returns false, taking nothing, for a property that is not one of
    `named_properties`: it belongs to other software.
    """
    if name.startswith(PREFIX_NAME):
        prefixes[name[len(PREFIX_NAME):].strip()] = value
        return True
    base = _NUMBERED.sub("", name)
    if ":" not in base:
        return False
    try:
        scope, key = parse_key(base)
    except MetacrudError:
        return False
    entries.append(Entry(scope, key, value))
    return True


def insert_before_close(xml: bytes, root_local: str, fragment: str) -> bytes:
    """Put an element last in the root element of a package index.

    "<@" in the fragment stands for "<" and the root element's own prefix.
    """
    text = xml.decode("utf-8")
    closing = None
    for closing in re.finditer(r"</((?:[\w.\-]+:)?)%s\s*>" % re.escape(root_local), text):
        pass
    if closing is not None:
        return (text[:closing.start()] + fragment.replace("<@", "<" + closing.group(1))
                + text[closing.start():]).encode("utf-8")
    # A root with nothing in it, closed in its own tag: <Relationships xmlns="..."/>
    empty = re.search(r"<((?:[\w.\-]+:)?)%s\b([^>]*)/>" % re.escape(root_local), text)
    if not empty:
        raise MetacrudError("package index has an unexpected layout")
    prefix = empty.group(1)
    return (text[:empty.start()]
            + "<%s%s%s>%s</%s%s>" % (prefix, root_local, empty.group(2),
                                     fragment.replace("<@", "<" + prefix), prefix, root_local)
            + text[empty.end():]).encode("utf-8")


def rewritten(package: zipfile.ZipFile, replace: Dict[str, bytes],
              add: List[Tuple[str, bytes]]) -> bytes:
    """The package with some parts replaced and others added at its end.

    Every other part keeps its content, place, date and compression.
    """
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as copy:
        for info in package.infolist():
            payload = replace.get(info.filename)
            if payload is None:
                payload = package.read(info.filename)
            new_info = zipfile.ZipInfo(info.filename, info.date_time)
            new_info.compress_type = info.compress_type
            new_info.external_attr = info.external_attr
            new_info.create_system = info.create_system
            copy.writestr(new_info, payload)
        for name, payload in add:
            new_info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            new_info.compress_type = zipfile.ZIP_DEFLATED
            copy.writestr(new_info, payload)
    return out.getvalue()
