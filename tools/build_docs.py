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

"""Build the documentation site as HTML, to read in a browser.

A development tool, not part of the application. The sources are in
docs/site/; the guide and the worked examples are taken from
metacrud/help/, and the library reference from the docstrings. It needs
Sphinx, the Read the Docs theme and MyST:

    pip install -r docs/site/requirements.txt
    python tools/build_docs.py [FOLDER]

The pages are written to FOLDER, docs/site/_build/html when none is given.
A warning from Sphinx fails the build. Exit status 0 when the site was
built, 1 otherwise.
"""

import importlib.util
import os
import subprocess
import sys
from typing import List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "docs", "site")
DEFAULT_TARGET = os.path.join(SOURCE, "_build", "html")
# The modules the build needs, by the name each is imported under.
REQUIRED_MODULES = ("sphinx", "myst_parser", "sphinx_rtd_theme")


def missing_modules() -> List[str]:
    """The modules the build needs that are not installed."""
    return [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]


def build(target: str = DEFAULT_TARGET) -> subprocess.CompletedProcess:
    """Build the site into target, every page afresh, and return how
    Sphinx ended: its exit status and what it printed.  A warning is an
    error."""
    command = [sys.executable, "-m", "sphinx", "-b", "html", "-E", "-W", "--keep-going", "-q",
               "-d", os.path.join(target, ".doctrees"), SOURCE, target]
    return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, encoding="utf-8")


def main(arguments: Optional[List[str]] = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    if len(arguments) > 1:
        print("usage: build_docs.py [FOLDER]", file=sys.stderr)
        return 1
    missing = missing_modules()
    if missing:
        print("build_docs: not installed: %s" % ", ".join(missing), file=sys.stderr)
        return 1
    target = os.path.abspath(arguments[0]) if arguments else DEFAULT_TARGET
    result = build(target)
    sys.stderr.write(result.stderr)
    if result.returncode:
        return 1
    print(os.path.join(target, "index.html"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
