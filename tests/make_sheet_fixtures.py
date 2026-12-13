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

"""Recreate the workbooks with several sheets.

    sample_sheets.xlsx   written by openpyxl
    sample_sheets.ods    that file, saved as OpenDocument by LibreOffice

Three sheets: "Summary", whose header row is below an empty row; "Readings",
whose header row has a blank cell, a heading given twice and a number; and
"Empty", which has no cells.

Needs openpyxl and LibreOffice (`soffice` on the path).  Run from the
repository root: python tests/make_sheet_fixtures.py

The generated files are committed and the tests need none of this.
"""
import os
import subprocess
import tempfile

import openpyxl

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SHEETS = (
    ("Summary", [[], ["site", "depth", "temp ]"], ["reef", 12.5, 18.1], ["shore", 0.5, 21.4]]),
    ("Readings", [["time", "depth", None, "depth", 2024], ["09:00", 3, "x", 3.5, 1]]),
    ("Empty", []),
)


def main():
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    for name, rows in SHEETS:
        sheet = workbook.create_sheet(name)
        for number, row in enumerate(rows, start=1):
            for column, value in enumerate(row, start=1):
                if value is not None:
                    sheet.cell(row=number, column=column, value=value)
    path = os.path.join(FIXTURES, "sample_sheets.xlsx")
    workbook.save(path)
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(["soffice", "-env:UserInstallation=file://" + profile, "--headless",
                        "--convert-to", "ods", "--outdir", FIXTURES, path],
                       check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
