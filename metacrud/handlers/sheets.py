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

"""The sheets of a workbook and the headings of each: Excel (.xlsx) and
OpenDocument (.ods).

A sheet's headings are the cells of its first row that has any content, as
the header row of a CSV file is.  Only that much of a sheet is read, and
nothing is ever written: the columns of a sheet are described by entries in
the workbook's metadata, `sheet[Summary].column[depth].qudt:hasUnit`.
"""
from __future__ import annotations

import posixpath
import zipfile
import xml.etree.ElementTree as ET
from typing import IO, Dict, Iterator, List, Optional, Tuple

from ..model import MetacrudError

# A sheet's name and the headings of its columns, in order, each listed once.
Sheet = Tuple[str, List[str]]

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_DOC_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORKBOOK_REL = "/officeDocument"
_WORKSHEET_REL = "/worksheet"
_STRINGS_REL = "/sharedStrings"
_SHARED, _INLINE = "s", "inlineStr"

_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
_ODS_TABLE = "{%s}table" % _TABLE
_ODS_ROW = "{%s}table-row" % _TABLE
_ODS_CELLS = ("{%s}table-cell" % _TABLE, "{%s}covered-table-cell" % _TABLE)
_ODS_NAME = "{%s}name" % _TABLE
_ODS_PARAGRAPH = "{%s}p" % _TEXT
ODS_CONTENT = "content.xml"

_UNREADABLE = "the sheets cannot be read"


def headings(cells: List[str]) -> List[str]:
    """The headings among the cells of a row: without blanks or repeats."""
    return list(dict.fromkeys(cell for cell in cells if cell))


def _elements(stream: IO[bytes], events: Tuple[str, ...]) -> Iterator[Tuple[str, ET.Element]]:
    """The elements of an XML part as they are read.  Raises MetacrudError for damaged XML."""
    try:
        for event, element in ET.iterparse(stream, events=events):
            yield event, element
    except ET.ParseError:
        raise MetacrudError(_UNREADABLE)


def _relationships(package: zipfile.ZipFile, part: str) -> List[Tuple[str, str, str]]:
    """The relationships of a part, each as (id, type, the part it leads to)."""
    folder, name = posixpath.split(part)
    path = posixpath.join(folder, "_rels", name + ".rels")
    if path not in package.namelist():
        return []
    found = []
    with package.open(path) as stream:
        for _, element in _elements(stream, ("end",)):
            if element.tag.endswith("}Relationship"):
                target = element.get("Target", "")
                target = target.lstrip("/") if target.startswith("/") \
                    else posixpath.normpath(posixpath.join(folder, target))
                found.append((element.get("Id", ""), element.get("Type", ""), target))
    return found


def xlsx_sheets(package: zipfile.ZipFile) -> Optional[List[Sheet]]:
    """The sheets of an Excel workbook in the workbook's order, or None for
    a package that is not a workbook.  A sheet that is not a grid of cells
    (a chart) has no headings.  Raises MetacrudError for damaged XML."""
    workbook = [target for _, kind, target in _relationships(package, "")
                if kind.endswith(_WORKBOOK_REL)]
    names = package.namelist()
    if not workbook or workbook[0] not in names:
        return None
    listed = _listed_sheets(package, workbook[0])
    if listed is None:
        return None
    related = _relationships(package, workbook[0])
    worksheets = {found: target for found, kind, target in related
                  if kind.endswith(_WORKSHEET_REL) and target in names}
    strings = [target for _, kind, target in related
               if kind.endswith(_STRINGS_REL) and target in names]
    rows = [(name, _first_row(package, worksheets[found]) if found in worksheets else [])
            for name, found in listed]
    shared = _shared_strings(package, strings[0], rows) if strings else {}
    return [(name, headings([_cell_text(kind, text, shared) for kind, text in cells]))
            for name, cells in rows]


def _listed_sheets(package: zipfile.ZipFile, workbook: str) -> Optional[List[Tuple[str, str]]]:
    """Each sheet the workbook lists, as (name, relationship id); None when
    the part is not a workbook's."""
    listed = []
    is_workbook = False
    with package.open(workbook) as stream:
        for _, element in _elements(stream, ("end",)):
            if element.tag == "{%s}sheet" % _MAIN:
                listed.append((element.get("name", ""), element.get("{%s}id" % _DOC_RELS, "")))
            elif element.tag == "{%s}workbook" % _MAIN:
                is_workbook = True
    return listed if is_workbook else None


def _first_row(package: zipfile.ZipFile, worksheet: str) -> List[Tuple[str, str]]:
    """The cells of the first row of a worksheet that has content, each as
    (type, text as stored); [] for a sheet with none."""
    with package.open(worksheet) as stream:
        for _, element in _elements(stream, ("end",)):
            if element.tag != "{%s}row" % _MAIN:
                continue
            cells = [(cell.get("t", ""), _stored_text(cell)) for cell in element
                     if cell.tag == "{%s}c" % _MAIN]
            if any(text for _, text in cells):
                return cells
            element.clear()
    return []


def _stored_text(cell: ET.Element) -> str:
    """What a cell holds as it is stored: its value, or its own text for an inline string."""
    if cell.get("t") == _INLINE:
        return _string_text(cell.find("{%s}is" % _MAIN))
    value = cell.find("{%s}v" % _MAIN)
    return (value.text or "") if value is not None else ""


def _string_text(item: Optional[ET.Element]) -> str:
    """The text of a string item: its runs joined, phonetic readings left out."""
    if item is None:
        return ""
    direct = item.find("{%s}t" % _MAIN)
    if direct is not None:
        return direct.text or ""
    return "".join(run.findtext("{%s}t" % _MAIN) or "" for run in item
                   if run.tag == "{%s}r" % _MAIN)


def _shared_strings(package: zipfile.ZipFile, part: str,
                    rows: List[Tuple[str, List[Tuple[str, str]]]]) -> Dict[int, str]:
    """The shared strings the header rows refer to, by their number."""
    wanted = {int(text) for _, cells in rows for kind, text in cells
              if kind == _SHARED and text.isdigit()}
    found: Dict[int, str] = {}
    if not wanted:
        return found
    number = 0
    with package.open(part) as stream:
        for _, element in _elements(stream, ("end",)):
            if element.tag != "{%s}si" % _MAIN:
                continue
            if number in wanted:
                found[number] = _string_text(element)
            if number >= max(wanted):
                break
            number += 1
            element.clear()
    return found


def _cell_text(kind: str, text: str, shared: Dict[int, str]) -> str:
    """A cell's text as a person sees it: a shared string looked up, anything else as stored."""
    if kind == _SHARED:
        return shared.get(int(text), "") if text.isdigit() else ""
    return text


def ods_sheets(package: zipfile.ZipFile) -> List[Sheet]:
    """The sheets of an OpenDocument spreadsheet in the document's order.
    Raises MetacrudError for damaged XML."""
    if ODS_CONTENT not in package.namelist():
        return []
    reader = _OdsReader()
    with package.open(ODS_CONTENT) as stream:
        for event, element in _elements(stream, ("start", "end")):
            reader.read(event, element)
    return reader.sheets


class _OdsReader:
    """Gathers each sheet's name and headings as content.xml is read."""

    def __init__(self) -> None:
        self.sheets: List[Sheet] = []
        # How many tables the reader is inside: a table in a cell is not a sheet.
        self.depth = 0
        self.found = False

    def read(self, event: str, element: ET.Element) -> None:
        if element.tag == _ODS_TABLE:
            self._table(event, element)
        elif event == "end" and element.tag == _ODS_ROW and self.depth == 1:
            if not self.found:
                self._row(element)
            element.clear()

    def _table(self, event: str, element: ET.Element) -> None:
        if event == "end":
            self.depth -= 1
            return
        self.depth += 1
        if self.depth == 1:
            self.sheets.append((element.get(_ODS_NAME, ""), []))
            self.found = False

    def _row(self, row: ET.Element) -> None:
        cells = [_ods_cell_text(cell) for cell in row if cell.tag in _ODS_CELLS]
        if any(cells):
            self.sheets[-1] = (self.sheets[-1][0], headings(cells))
            self.found = True


def _ods_cell_text(cell: ET.Element) -> str:
    """A cell's text: its paragraphs, one to a line."""
    return "\n".join("".join(paragraph.itertext())
                     for paragraph in cell.iter(_ODS_PARAGRAPH))
