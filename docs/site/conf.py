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

"""Sphinx configuration of the documentation site.

Sphinx, the Read the Docs theme and MyST are needed only to build the site
(`python tools/build_docs.py`); metacrud itself needs none of them.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# The library reference is made from the docstrings of this source tree.
sys.path.insert(0, ROOT)

import metacrud  # noqa: E402

project = "metacrud"
author = "John A. McCloud"
copyright = "2026 John A. McCloud"
release = metacrud.__version__
version = release

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
]
source_suffix = {".md": "markdown"}
exclude_patterns = ["_build", "requirements.txt"]

# Headings can be linked to, as on GitHub.
myst_heading_anchors = 3

# Two pages take a section of the README, whose headings are one level
# deeper than a page's own; that is not worth a warning.
suppress_warnings = ["myst.header"]

# The docstrings are in Google style; a class is described by its own
# docstring, and its members in the order the source has them.
napoleon_google_docstring = True
napoleon_numpy_docstring = False
autodoc_member_order = "bysource"
autodoc_typehints = "signature"
add_module_names = False

html_theme = "sphinx_rtd_theme"
html_title = "metacrud %s" % release
