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

"""Handler registry: maps a file to the handler for its format.

Adding a format = one new module in imprint/handlers/ that subclasses Handler
and is decorated with @register.  See "Adding a format" in
imprint/handlers/README.md.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Dict, List, Optional, Type

from .model import Metadata, ImprintError


class Handler:
    """Base class for format handlers.

    Subclasses set `name`, `extensions`, optionally `sniff`, and implement
    read_bytes / write_bytes, which are pure functions over file content.
    """

    name = "base"
    description = ""
    extensions: tuple = ()
    filenames: tuple = ()  # exact file names without a useful extension, e.g. "Makefile"
    storage = ""  # human-readable description of where the metadata lives

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        """Return True if the first bytes of the file identify this format."""
        return False

    def read_bytes(self, data: bytes) -> Metadata:
        raise NotImplementedError

    def read(self, data: bytes) -> Metadata:
        """read_bytes plus upgrading of keys written under the tool's former name."""
        return self.read_bytes(data).migrate_legacy()

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        """Return new file content carrying md.  Must not alter the payload."""
        raise NotImplementedError


# A script named by no known extension is handled as this one is: with '#' comments.
_SCRIPT_EXTENSION = ".sh"

_HANDLERS: List[Handler] = []
_BY_EXT: Dict[str, Handler] = {}
_BY_NAME: Dict[str, Handler] = {}


def register_handler(handler: Handler) -> None:
    """Add a handler; the first one registered for an extension or file name keeps it.

    One handler serves every file of its format, so it must keep nothing
    about a file between calls.
    """
    _HANDLERS.append(handler)
    for ext in handler.extensions:
        _BY_EXT.setdefault(ext.lower(), handler)
    for filename in handler.filenames:
        _BY_NAME.setdefault(filename, handler)


def register(cls: Type[Handler]) -> Type[Handler]:
    """Class decorator: register one handler of this class."""
    register_handler(cls())
    return cls


def _load_handlers() -> None:
    from . import handlers  # noqa: F401  (imports register the handlers)


def supported_formats() -> List[Handler]:
    _load_handlers()
    return list(_HANDLERS)


def handler_for(path: str, data: Optional[bytes] = None) -> Handler:
    """Pick a handler by content signature first, then by extension."""
    _load_handlers()
    if data is None:
        try:
            with open(path, "rb") as fh:
                head = fh.read(4096)
        except OSError as exc:
            raise ImprintError("cannot read %s: %s" % (path, exc.strerror or exc))
    else:
        head = data[:4096]
    ext = os.path.splitext(path)[1].lower()
    by_ext = _BY_EXT.get(ext) or _BY_NAME.get(os.path.basename(path))
    # A binary signature wins over the extension (a .txt that is really a PNG).
    for handler in _HANDLERS:
        if handler.sniff(head):
            # ZIP-based formats share a signature; let the extension decide among them.
            if by_ext is not None and by_ext.sniff(head):
                return by_ext
            return handler
    if by_ext is not None:
        if getattr(by_ext, "binary", False):
            raise ImprintError(
                "%s has extension %s but does not look like a %s file"
                % (path, ext, by_ext.name)
            )
        return by_ext
    if head.startswith(b"#!"):
        # A script with no recognized extension: '#' starts a comment in every
        # language that honors a #! line.
        return _BY_EXT[_SCRIPT_EXTENSION]
    raise ImprintError(
        "unsupported format: %s (run 'imprint formats' for the supported list)" % path
    )


def read(path: str) -> Metadata:
    with open(path, "rb") as fh:
        data = fh.read()
    return handler_for(path, data).read(data)


def write(path: str, md: Metadata, backup: bool = False) -> None:
    """Rewrite path with md embedded.  Atomic: the original is replaced only on success."""
    with open(path, "rb") as fh:
        data = fh.read()
    handler = handler_for(path, data)
    new = handler.write_bytes(data, md)
    # Verify before touching the original: what we wrote must read back identically.
    check = handler.read(new)
    if check != md:
        raise ImprintError(
            "internal check failed: metadata did not read back correctly from %s; "
            "file left unchanged" % path
        )
    if new == data:
        return
    directory = os.path.dirname(os.path.abspath(path))
    if backup:
        shutil.copy2(path, path + ".bak")
    fd, tmp = tempfile.mkstemp(prefix=".imprint-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(new)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            shutil.copymode(path, tmp)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
