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

"""Try compressed tar archives with imprint's header as a first member.

A development tool, not part of the application: imprint does not handle
compressed archives. This tries the way of doing it explored on GitHub
issue 98. The pax global header that holds imprint's block is compressed
as a member of its own and put before the archive's original compressed
stream, which gzip, bzip2 and xz all allow. The tool builds such an
archive in each of the three forms and has each reader named list and
extract it, comparing the files with the originals.

    python tools/try_compressed_tar.py READER...

A reader is a tar program (tar, bsdtar, or a path to one) or 7z. Prints a
line for each reader and archive. Exit status 1 when any of them failed.
"""

import bz2
import gzip
import io
import lzma
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from typing import Callable, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import imprint  # noqa: E402  (found through ROOT, added above)

# The files in the trial archive.
MEMBERS = {
    "data.csv": b"time,depth\n2026-12-13T10:00,4.2\n",
    "notes/readme.txt": b"A trial archive.\n" * 40,
}
COMPRESSORS: Dict[str, Callable[[bytes], bytes]] = {
    ".tar.gz": gzip.compress,
    ".tar.bz2": bz2.compress,
    ".tar.xz": lzma.compress,
}
Files = List[Tuple[str, bytes]]


def plain_archive() -> bytes:
    """The trial files as a tar archive in pax form."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name, content in MEMBERS.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mtime = 1797163200
            archive.addfile(info, io.BytesIO(content))
    return out.getvalue()


def imprint_header(plain: bytes, folder: str) -> bytes:
    """The bytes imprint puts before a plain archive when it is given a title."""
    path = os.path.join(folder, "plain.tar")
    with open(path, "wb") as handle:
        handle.write(plain)
    md = imprint.read(path)
    md.set("dc:title", ["Trial"])
    imprint.write(path, md)
    with open(path, "rb") as handle:
        whole = handle.read()
    if not whole.endswith(plain):
        raise SystemExit("try_compressed_tar: imprint changed the archive itself")
    return whole[:len(whole) - len(plain)]


def build(folder: str) -> List[str]:
    """Write the trial archives into folder and return their paths."""
    plain = plain_archive()
    header = imprint_header(plain, folder)
    paths = []
    for suffix, compress in COMPRESSORS.items():
        path = os.path.join(folder, "trial" + suffix)
        with open(path, "wb") as handle:
            handle.write(compress(header) + compress(plain))
        paths.append(path)
    return paths


def files_in(folder: str) -> Files:
    """Every file under folder, as (name with forward slashes, content)."""
    found = []
    for where, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(where, name)
            with open(path, "rb") as handle:
                found.append((os.path.relpath(path, folder).replace(os.sep, "/"), handle.read()))
    return sorted(found)


def run(argv: List[str]) -> subprocess.CompletedProcess:
    """Run a reader, giving up after two minutes."""
    return subprocess.run(argv, capture_output=True, timeout=120)


def with_tar(program: str, archive: str, out: str) -> List[str]:
    """Have a tar program list and extract the archive; what went wrong."""
    problems = []
    for argv in ([program, "-tvf", archive], [program, "-xf", archive, "-C", out]):
        result = run(argv)
        if result.returncode != 0 or result.stderr:
            problems.append("%s: exit %d: %s" % (argv[1], result.returncode,
                                                 result.stderr.decode("utf-8", "replace").strip()))
    return problems


def with_7z(program: str, archive: str, out: str) -> List[str]:
    """Have 7-Zip test the archive and take it apart in its two steps, the
    compressed file to a tar and the tar to files; what went wrong."""
    middle = out + "-tar"
    problems = []
    tested = run([program, "t", archive])
    if tested.returncode != 0:
        problems.append("t: exit %d" % tested.returncode)
    result = run([program, "x", "-y", "-o" + middle, archive])
    tars = os.listdir(middle) if os.path.isdir(middle) else []
    if result.returncode != 0 or len(tars) != 1:
        return problems + ["x: exit %d, made %s" % (result.returncode, tars)]
    result = run([program, "x", "-y", "-o" + out, os.path.join(middle, tars[0])])
    if result.returncode != 0:
        problems.append("x of the tar: exit %d" % result.returncode)
    return problems


def check(reader: str, archive: str, folder: str) -> List[str]:
    """What went wrong when reader read archive: nothing when every file
    came out whole and nothing else came out."""
    program = shutil.which(reader)
    if program is None:
        return ["not found"]
    out = os.path.join(folder, "%s-%s" % (os.path.basename(reader), os.path.basename(archive)))
    os.mkdir(out)
    is_7z = os.path.basename(program).lower().startswith("7z")
    problems = (with_7z if is_7z else with_tar)(program, archive, out)
    found = files_in(out)
    if found != sorted(MEMBERS.items()):
        problems.append("extracted %s" % [name for name, _ in found])
    return problems


def version(reader: str) -> str:
    """The first line a reader prints about itself."""
    program = shutil.which(reader)
    if program is None:
        return reader + ": not found"
    is_7z = os.path.basename(program).lower().startswith("7z")
    result = run([program] if is_7z else [program, "--version"])
    lines = [line for line in result.stdout.decode("utf-8", "replace").splitlines()
             if line.strip()]
    return "%s: %s" % (reader, lines[0].strip() if lines else "no version")


def main(readers: List[str]) -> int:
    """Build the archives, have each reader read each, print the results."""
    if not readers:
        raise SystemExit("usage: try_compressed_tar.py READER...")
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        archives = build(folder)
        for reader in readers:
            print(version(reader))
            for archive in archives:
                problems = check(reader, archive, folder)
                failed = failed or bool(problems)
                print("  %s: %s" % (os.path.basename(archive), "; ".join(problems) or "ok"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
