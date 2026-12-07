"""Build dist/imprint.pyz, the whole tool as one file runnable with
`python imprint.pyz`, and dist/man/, its manual pages for Linux."""
import os
import shutil
import tempfile
import zipapp
from typing import List

from imprint.cli import build_parser
from imprint.manpage import manual_pages

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TARGET = os.path.join(HERE, "dist", "imprint.pyz")
DEFAULT_MANUAL = os.path.join(HERE, "dist", "man")


def build(target: str = DEFAULT_TARGET) -> str:
    """Write the single-file application to target and return its path."""
    stage = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(HERE, "imprint"), os.path.join(stage, "imprint"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(stage, "__main__.py"), "w") as fh:
            fh.write("import sys\nfrom imprint.cli import main\nsys.exit(main())\n")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        zipapp.create_archive(stage, target, interpreter="/usr/bin/env python3", compressed=True)
    finally:
        shutil.rmtree(stage)
    return target


def build_manual(target_dir: str = DEFAULT_MANUAL) -> List[str]:
    """Write the manual pages under target_dir, each in the folder of its
    section (man1/imprint.1, man7/imprint-guide.7), and return their paths."""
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
