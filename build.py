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

"""Build dist/metacrud.pyz, the whole tool as one file runnable with
`python metacrud.pyz`, and dist/man/, its manual pages for Linux."""
import os
import shutil
import tempfile
import zipapp
from typing import List

from metacrud.cli import build_parser
from metacrud.manpage import manual_pages

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TARGET = os.path.join(HERE, "dist", "metacrud.pyz")
DEFAULT_MANUAL = os.path.join(HERE, "dist", "man")
# The license and the credit it requires to be passed on, which go wherever the program goes.
LICENSE_FILES = ("LICENSE", "NOTICE")
# What an editor, a merge tool or the system leaves beside the package's
# own files.  Such a file names whoever made it, so none goes into a build.
LEFT_OUT = ("__pycache__", "*.pyc", ".*", "*~", "*.bak", "*.orig", "*.rej", "*.sw?")


def build(target: str = DEFAULT_TARGET, source: str = HERE) -> str:
    """Write the single-file application to target and return its path.
    source is the folder holding the package and the license files."""
    stage = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(source, "metacrud"), os.path.join(stage, "metacrud"),
                        ignore=shutil.ignore_patterns(*LEFT_OUT))
        for name in LICENSE_FILES:
            shutil.copyfile(os.path.join(source, name), os.path.join(stage, name))
        with open(os.path.join(stage, "__main__.py"), "w") as fh:
            fh.write("import sys\nfrom metacrud.cli import main\nsys.exit(main())\n")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        zipapp.create_archive(stage, target, interpreter="/usr/bin/env python3", compressed=True)
    finally:
        shutil.rmtree(stage)
    return target


def build_manual(target_dir: str = DEFAULT_MANUAL) -> List[str]:
    """Write the manual pages under target_dir, each in the folder of its
    section (man1/metacrud.1, man7/metacrud-guide.7), and return their paths."""
    paths = []
    for filename, text in sorted(manual_pages(build_parser()).items()):
        folder = os.path.join(target_dir, "man" + filename.rsplit(".", 1)[1])
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, filename)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        paths.append(path)
    return paths


if __name__ == "__main__":
    print("built", build())
    for page in build_manual():
        print("built", page)
