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

"""Recreate the OpenDocument samples in tests/fixtures with LibreOffice.

    sample.odt, sample.ods, sample.odp   the Office samples, saved as OpenDocument
    sample_encrypted.odt                 sample.odt saved with the password "secret"

Needs LibreOffice (`soffice` on the path) and its Python bridge (`import uno`,
the python3-uno package on Debian and Ubuntu), so run it with the system's
Python.  LibreOffice writes the time into each file, so they differ on every
run; the generated files are committed and the tests need none of this.
"""
import os
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue
from com.sun.star.connection import NoConnectException

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
CONVERSIONS = (("sample.docx", "odt"), ("sample.xlsx", "ods"), ("sample.pptx", "odp"))
PASSWORD = "secret"
PORT = 2083
ATTEMPTS = 120


def profile_option(folder):
    """The option that makes LibreOffice keep its settings in a folder of our own."""
    return "-env:UserInstallation=" + uno.systemPathToFileUrl(folder)


def convert(profile):
    """Save each Office sample in its OpenDocument counterpart."""
    for name, extension in CONVERSIONS:
        subprocess.run(["soffice", profile_option(profile), "--headless", "--convert-to",
                        extension, "--outdir", FIXTURES, os.path.join(FIXTURES, name)],
                       check=True, stdout=subprocess.DEVNULL)


def value(name, content):
    """One named argument of a LibreOffice call."""
    argument = PropertyValue()
    argument.Name = name
    argument.Value = content
    return argument


def connected():
    """The context of the LibreOffice listening on PORT, once it answers."""
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    address = "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % PORT
    for _ in range(ATTEMPTS):
        try:
            return resolver.resolve(address)
        except NoConnectException:
            time.sleep(0.5)
    sys.exit("make_odf_fixtures: LibreOffice did not start")


def save_with_password(profile):
    """Save sample.odt again as sample_encrypted.odt, protected by PASSWORD."""
    office = subprocess.Popen(["soffice", profile_option(profile), "--headless", "--norestore",
                               "--accept=socket,host=localhost,port=%d;urp;" % PORT])
    context = connected()
    desktop = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", context)
    document = desktop.loadComponentFromURL(
        uno.systemPathToFileUrl(os.path.join(FIXTURES, "sample.odt")), "_blank", 0,
        (value("Hidden", True),))
    document.storeToURL(
        uno.systemPathToFileUrl(os.path.join(FIXTURES, "sample_encrypted.odt")),
        (value("FilterName", "writer8"), value("Password", PASSWORD)))
    document.close(True)
    desktop.terminate()
    office.wait()


def main():
    with tempfile.TemporaryDirectory(prefix="metacrud-fixtures-") as profile:
        convert(profile)
        save_with_password(profile)
    print(sorted(name for name in os.listdir(FIXTURES) if ".od" in name))


if __name__ == "__main__":
    main()
