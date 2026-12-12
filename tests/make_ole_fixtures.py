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

"""Recreate the samples in the older Office formats with LibreOffice.

    sample.doc, sample.xls, sample.ppt   the Office samples, saved as
                                         Word 97, Excel 97 and PowerPoint 97

Needs LibreOffice (`soffice` on the path).  Run from the repository root:
python tests/make_ole_fixtures.py

LibreOffice writes these with UTF-8 as the code page of their properties,
and gives a presentation a preview picture of some 600 KB, which is why
sample.ppt is the largest sample there is.  The generated files are
committed and the tests need none of this.
"""
import os
import subprocess
import tempfile

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
CONVERSIONS = (("sample.docx", "doc:MS Word 97"), ("sample.xlsx", "xls:MS Excel 97"),
               ("sample.pptx", "ppt:MS PowerPoint 97"))


def main():
    with tempfile.TemporaryDirectory() as profile:
        for name, target in CONVERSIONS:
            subprocess.run(["soffice", "-env:UserInstallation=file://" + profile, "--headless",
                            "--convert-to", target, "--outdir", FIXTURES,
                            os.path.join(FIXTURES, name)],
                           check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
