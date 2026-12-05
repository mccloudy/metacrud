"""Build dist/imprint.pyz: the whole tool as one file runnable with `python imprint.pyz`."""
import os, shutil, tempfile, zipapp

HERE = os.path.dirname(os.path.abspath(__file__))
stage = tempfile.mkdtemp()
try:
    shutil.copytree(os.path.join(HERE, "imprint"), os.path.join(stage, "imprint"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(stage, "__main__.py"), "w") as fh:
        fh.write("import sys\nfrom imprint.cli import main\nsys.exit(main())\n")
    os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
    target = os.path.join(HERE, "dist", "imprint.pyz")
    zipapp.create_archive(stage, target, interpreter="/usr/bin/env python3", compressed=True)
    print("built", target)
finally:
    shutil.rmtree(stage)
