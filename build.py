"""Build dist/imprint.pyz: the whole tool as one file runnable with `python imprint.pyz`."""
import os
import shutil
import tempfile
import zipapp

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TARGET = os.path.join(HERE, "dist", "imprint.pyz")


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


if __name__ == "__main__":
    print("built", build())
