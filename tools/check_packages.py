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

"""Check the packages built for an upload before they leave the machine.

A development tool, not part of the application. A package is published
for good, so anything in it that names the machine or the person that
built it stays public. For each wheel and source package named:

- no file an editor, a merge tool or the system left behind;
- the package details give no email address;
- nothing in it names this machine: the login name, the host name or the
  home folder, in a file's name, in its content or in the archive itself;
- in a source package, every file is owned by root, there are no extended
  headers, and the name kept in the compression header is a bare file name.

    python tools/check_packages.py release/*

Prints `check_packages: FILE: PROBLEM` for each problem, on stderr, and
the SHA-256 of each file that has none, on stdout. Exit status 0 when
there is no problem, 1 otherwise.
"""

import fnmatch
import getpass
import gzip
import hashlib
import os
import re
import socket
import sys
import tarfile
import zipfile
from typing import List, Optional, Sequence, Tuple

# What an editor, a merge tool or the system leaves beside a file.
STRAYS = ("__pycache__", "*.pyc", ".*", "*~", "*.bak", "*.orig", "*.rej", "*.sw?")
# Lines of the package details that would publish an address.
ADDRESS_LINES = ("Author-email:", "Maintainer-email:")
# Names a machine may have that say nothing about it, and that ordinary
# text holds anyway.
ORDINARY_NAMES = ("root", "localhost", "user", "admin")
OWNER = ("root", "root", 0, 0)


def machine_words() -> List[str]:
    """What names this machine: its login name, host name and home folder."""
    names = [getpass.getuser(), socket.gethostname().split(".")[0]]
    words = [name for name in names if len(name) > 2 and name.lower() not in ORDINARY_NAMES]
    home = os.path.expanduser("~")
    if len(home) > 3:
        words.append(home)
    return words


def named_in(data: bytes, words: Sequence[str]) -> List[str]:
    """Those of words found in data: a path anywhere, a name as a whole word."""
    found = []
    for word in words:
        wanted = re.escape(word.encode("utf-8"))
        if os.sep not in word:
            wanted = rb"(?<![A-Za-z0-9_])" + wanted + rb"(?![A-Za-z0-9_])"
        if re.search(wanted, data):
            found.append(word)
    return found


def strays_among(names: Sequence[str]) -> List[str]:
    """Those of the member names that no package should hold."""
    return [name for name in names
            if any(fnmatch.fnmatch(part, pattern)
                   for part in name.strip("/").split("/") for pattern in STRAYS)]


def content_problems(members: Sequence[Tuple[str, bytes]], words: Sequence[str]) -> List[str]:
    """What is wrong with the files of a package, whichever kind it is."""
    problems = ["holds %s" % name for name in strays_among([name for name, _ in members])]
    for name, data in members:
        for word in named_in(name.encode("utf-8") + b"\n" + data, words):
            problems.append("%s names %s" % (name, word))
        if name.endswith(("/METADATA", "/PKG-INFO")):
            head = data.decode("utf-8", "replace").split("\n\n")[0]
            problems += ["%s has an %s line" % (name, line.rstrip(":"))
                         for line in ADDRESS_LINES if line in head]
    return problems


def stored_name(path: str) -> str:
    """The file name a gzip file keeps in its header, or "" when it keeps none."""
    with open(path, "rb") as handle:
        head = handle.read(4096)
    if len(head) < 10 or not head[3] & 0x08:
        return ""
    start = 10
    if head[3] & 0x04:
        start += 2 + int.from_bytes(head[10:12], "little")
    return head[start:head.index(b"\0", start)].decode("latin-1")


def sdist_problems(path: str, words: Sequence[str]) -> List[str]:
    """What is wrong with a source package."""
    problems = []
    with tarfile.open(path) as archive:
        entries = archive.getmembers()
        if archive.pax_headers:
            problems.append("has extended headers")
        owners = sorted({(entry.uname, entry.gname, entry.uid, entry.gid) for entry in entries}
                        - {OWNER})
        problems += ["files owned by %s:%s (%d:%d)" % owner for owner in owners]
        members = [(entry.name, archive.extractfile(entry).read() if entry.isfile() else b"")
                   for entry in entries]
    kept = stored_name(path)
    if kept != os.path.basename(kept):
        problems.append("compression header keeps the path %s" % kept)
    with gzip.open(path) as handle:
        problems += ["the archive names %s" % word for word in named_in(handle.read(), words)]
    return problems + content_problems(members, words)


def wheel_problems(path: str, words: Sequence[str]) -> List[str]:
    """What is wrong with a wheel."""
    with zipfile.ZipFile(path) as archive:
        members = [(entry.filename, archive.read(entry)) for entry in archive.infolist()]
        noted = [entry.filename for entry in archive.infolist() if entry.comment]
        problems = ["%s has a comment" % name for name in noted]
        if archive.comment:
            problems.append("has a comment")
    with open(path, "rb") as handle:
        problems += ["the archive names %s" % word for word in named_in(handle.read(), words)]
    return problems + content_problems(members, words)


def problems_of(path: str, words: Optional[Sequence[str]] = None) -> List[str]:
    """What is wrong with the package at path; nothing when it may be published."""
    words = machine_words() if words is None else words
    if path.endswith(".whl"):
        return wheel_problems(path, words)
    if path.endswith(".tar.gz"):
        return sdist_problems(path, words)
    return ["neither a wheel nor a source package"]


def digest(path: str) -> str:
    """The SHA-256 of the file, as the package index shows it."""
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main(arguments: Optional[List[str]] = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    if not arguments:
        print("usage: check_packages.py FILE...", file=sys.stderr)
        return 2
    failed = False
    for path in arguments:
        problems = problems_of(path)
        for problem in problems:
            print("check_packages: %s: %s" % (path, problem), file=sys.stderr)
        if problems:
            failed = True
        else:
            print("%s  %s" % (digest(path), os.path.basename(path)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
