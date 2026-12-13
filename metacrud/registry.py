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

Adding a format = one new module in metacrud/handlers/ that subclasses Handler
and is decorated with @register.  See "Adding a format" in
metacrud/handlers/README.md.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Dict, List, Optional, Tuple, Type

from . import xmp
from .model import Entry, Metadata, MetacrudError, STORED_FORMS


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
    # Whether other formats that are not handled begin with the same bytes
    # (camera raw files begin as a TIFF does): such a handler is used only
    # for a file with one of its own extensions.
    shared_signature = False
    # For a format that can keep its metadata in more than one form, which
    # kind those are: "json" or "xmp" (`STORED_FORMS`).  A reader says in
    # `Metadata.form` which a file has; a write is in the one named there.
    form_kind = ""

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

    def write_compact(self, data: bytes, md: Metadata) -> bytes:
        """write_bytes, without what earlier writes left behind.  The same
        thing in a format whose writes leave nothing behind."""
        return self.write_bytes(data, md)

    def compact_bytes(self, data: bytes) -> bytes:
        """Return the content without what earlier writes left behind, its
        metadata as it is."""
        return data

    def objections(self, data: bytes, md: Metadata) -> List[str]:
        """What is wrong with giving the file this metadata, though it can
        be done: taking away what the format says a file must have, or a
        value its metadata standard does not allow that the file does not
        hold already.  A write goes ahead over objections only when it is
        forced."""
        if self.form_kind != "xmp":
            return []
        held = xmp.misfits(self.read(data))
        return [misfit.sentence() for misfit in xmp.misfits(md) if misfit not in held]

    def sheets(self, data: bytes) -> Optional[List[Tuple[str, List[str]]]]:
        """The sheets of a workbook in order, each as its name and the
        headings of its columns; None for a file that is not a workbook."""
        return None

    def taken_in(self, data: bytes, md: Metadata) -> List[Entry]:
        """The entries that a write of md brings with it: what someone else
        stored in the file under a name that will read as a key once md's
        prefixes are declared there.  They are written with md, so that
        nothing of theirs is lost and the file reads back as written."""
        return []

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        """What the user is to be told about a write that turned old into
        new, beyond the metadata asked for.  Never stored."""
        return []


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
    """The formats metacrud can read and write.

    Returns:
        One handler for each format.  A handler has a ``name``, a
        ``description``, the ``extensions`` it takes and ``storage``, a
        sentence on where in such a file the metadata is kept.

    Example:
        >>> formats = metacrud.supported_formats()
        >>> "png" in [handler.name for handler in formats]
        True
        >>> [handler.storage for handler in formats if ".zip" in handler.extensions]
        ['block of lines in the archive comment']
    """
    _load_handlers()
    return list(_HANDLERS)


def handler_for(path: str, data: Optional[bytes] = None) -> Handler:
    r"""Find the handler for a file, by what it holds and then by its name.

    The first bytes decide when they are a format's own (a PNG named
    ``notes.txt`` is a PNG); otherwise the extension or the file's name does.

    Args:
        path: The file.
        data: Its content, when it has been read already; otherwise the
            beginning of the file is read.

    Returns:
        The handler, as in :func:`supported_formats`.

    Raises:
        MetacrudError: The file cannot be read, is of no supported kind,
            or does not hold what its extension says.

    Example:
        >>> metacrud.handler_for("table.csv", b"depth,temp\n").name
        'csv'
        >>> metacrud.handler_for("picture.dat", b"\x89PNG\r\n\x1a\n").name
        'png'
        >>> metacrud.handler_for("notes.xyz", b"some text")
        Traceback (most recent call last):
            ...
        metacrud.model.MetacrudError: unsupported format: notes.xyz (run 'metacrud formats' ...
    """
    _load_handlers()
    if data is None:
        try:
            with open(path, "rb") as fh:
                head = fh.read(4096)
        except OSError as exc:
            raise MetacrudError("cannot read %s: %s" % (path, exc.strerror or exc))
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
            if handler.shared_signature:
                raise _unsupported(path)
            return handler
    if by_ext is not None:
        if getattr(by_ext, "binary", False):
            raise MetacrudError(
                "%s has extension %s but does not look like a %s file"
                % (path, ext, by_ext.name)
            )
        return by_ext
    if head.startswith(b"#!"):
        # A script with no recognized extension: '#' starts a comment in every
        # language that honors a #! line.
        return _BY_EXT[_SCRIPT_EXTENSION]
    raise _unsupported(path)


def _unsupported(path: str) -> MetacrudError:
    """The error for a file no handler takes."""
    return MetacrudError(
        "unsupported format: %s (run 'metacrud formats' for the supported list)" % path
    )


def _naming(path: str, refusal: MetacrudError) -> MetacrudError:
    """A format's refusal of a file, with the file named first.  A handler
    sees content, not a path, so what it says names no file."""
    message = str(refusal)
    if message.startswith("%s: " % path):
        return refusal
    return MetacrudError("%s: %s" % (path, message))


def read(path: str) -> Metadata:
    r"""Read the metadata a file holds.

    The file is not changed.  What was stored in a former way (see
    :meth:`Metadata.migrate_legacy`) is returned in the current one.

    Args:
        path: The file.

    Returns:
        The file's metadata; empty when it has none.  Its ``notes`` hold
        anything the reader has to say, its ``opaque`` the keys that are
        shown but cannot be edited, and its ``form`` the form a JSON or XMP
        file keeps its entries in.

    Raises:
        MetacrudError: The file is of no supported kind, or is damaged,
            encrypted or not understood.  The message names the file.
        OSError: The file cannot be opened.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "notes.txt")
        >>> with open(path, "w") as notes:
        ...     _ = notes.write("Low water at 06:40.\n")
        >>> metacrud.read(path).is_empty()
        True
        >>> md = metacrud.Metadata()
        >>> md.set("dc:title", ["Tide notes"])
        >>> metacrud.write(path, md)
        []
        >>> metacrud.read(path).get("dc:title")
        ['Tide notes']
    """
    with open(path, "rb") as fh:
        data = fh.read()
    handler = handler_for(path, data)
    try:
        return handler.read(data)
    except MetacrudError as refusal:
        raise _naming(path, refusal) from refusal


def write(path: str, md: Metadata, backup: bool = False, compact: bool = True,
          force: bool = False, json_form: str = "json-ld",
          keep_form: bool = True, xmp_form: str = "plain") -> List[str]:
    r"""Store metadata in a file, in place of what it holds.

    The new content is built in memory and read back; the file is replaced
    only when it reads back as the metadata given, and then in one step.
    Only the place the format keeps metadata in changes.  Storing empty
    metadata removes what was there.

    Args:
        path: The file.
        md: The metadata to store.  It is not changed.
        backup: Keep the file as it was beside it, as ``path + ".bak"``.
        compact: For a PDF, drop the metadata updates earlier writes left
            in the file.  False keeps them, and the file grows.
        force: Write even what the format says a file must not be left
            without (see :func:`objections`).
        json_form: The form for a JSON file or notebook that has no
            metadata yet: ``"json-ld"`` or ``"plain"``.
        keep_form: Leave a file that shows a form in that form.  False
            converts it to ``json_form`` or ``xmp_form``.
        xmp_form: The form for a file that keeps its metadata as XMP and
            has none yet: ``"plain"`` or ``"rdf"``.

    Returns:
        What the user is to be told about the write, as sentences; usually
        nothing.  With ``force``, the objections that were overridden.

    Raises:
        MetacrudError: The file is of no supported kind, is damaged,
            encrypted, signed or not understood, the format cannot hold a
            value, or the write is objected to and not forced.  The file is
            left as it was, and the message names it.
        OSError: The file cannot be opened or replaced.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "table.csv")
        >>> with open(path, "w") as table:
        ...     _ = table.write("depth,temp\n1.5,11.2\n")
        >>> md = metacrud.read(path)
        >>> md.set("dc:title", ["Harbor survey"])
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> metacrud.write(path, md)
        []
        >>> with open(path) as table:
        ...     print(table.read(), end="")
        # ---metacrud 1.0---
        # @prefix dc = http://purl.org/dc/elements/1.1/
        # @prefix qudt = http://qudt.org/schema/qudt/
        # @prefix unit = http://qudt.org/vocab/unit/
        # dc:title = Harbor survey
        # column[depth].qudt:hasUnit = unit:M
        # ---end---
        depth,temp
        1.5,11.2
        >>> metacrud.write(path, metacrud.Metadata())
        []
        >>> with open(path) as table:
        ...     print(table.read(), end="")
        depth,temp
        1.5,11.2
    """
    with open(path, "rb") as fh:
        data = fh.read()
    handler = handler_for(path, data)
    md = md.copy().migrate_legacy()
    try:
        md.entries.extend(handler.taken_in(data, md))
        objections = handler.objections(data, md)
        if objections and not force:
            raise MetacrudError(objections[0])
        wanted = {"json": json_form, "xmp": xmp_form}.get(handler.form_kind)
        md.form = _form_to_write(handler, data, wanted, keep_form)
        if compact:
            new = handler.write_compact(data, md)
        else:
            new = handler.write_bytes(data, md)
    except MetacrudError as refusal:
        raise _naming(path, refusal) from refusal
    _replace(path, data, new, handler, md, backup)
    return objections + handler.write_notes(data, new)


def _form_to_write(handler: Handler, data: bytes, wanted: Optional[str],
                   keep: bool) -> Optional[str]:
    """The form a write is to be in: the one the file shows, when it shows
    one and is to keep it, else the form wanted.  None for a format that
    has one form only."""
    if not handler.form_kind:
        return None
    if wanted not in STORED_FORMS[handler.form_kind]:
        raise MetacrudError("unknown %s form %r" % (handler.form_kind.upper(), wanted))
    held = handler.read(data).form if keep else None
    return held or wanted


def objections(path: str, md: Metadata) -> List[str]:
    r"""Say what a format has against storing this metadata in a file.

    Some formats require something of every file: an EPUB must keep its
    title, identifier and language, and XMP has its own forms for dates.
    Metadata that breaks such a rule can still be stored, but
    :func:`write` refuses it unless it is forced.  Nothing is written here.

    Args:
        path: The file.
        md: The metadata that would be stored.

    Returns:
        A sentence for each objection; usually nothing.

    Raises:
        MetacrudError: The file is of no supported kind or cannot be
            understood.
        OSError: The file cannot be opened.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "notes.txt")
        >>> with open(path, "w") as notes:
        ...     _ = notes.write("Low water at 06:40.\n")
        >>> metacrud.objections(path, metacrud.Metadata())
        []
    """
    with open(path, "rb") as fh:
        data = fh.read()
    handler = handler_for(path, data)
    try:
        return handler.objections(data, md)
    except MetacrudError as refusal:
        raise _naming(path, refusal) from refusal


def compact(path: str, backup: bool = False) -> bool:
    r"""Drop the metadata updates that earlier writes left in a file.

    A PDF is changed by adding to its end, so every write made with
    ``compact=False`` stays in the file.  This takes those updates out and
    leaves the metadata as it is.  Other formats keep nothing behind and
    are left alone.

    Args:
        path: The file.
        backup: Keep the file as it was beside it, as ``path + ".bak"``.

    Returns:
        Whether the file changed.

    Raises:
        MetacrudError: The file is of no supported kind or cannot be
            understood.
        OSError: The file cannot be opened or replaced.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "notes.txt")
        >>> with open(path, "w") as notes:
        ...     _ = notes.write("Low water at 06:40.\n")
        >>> metacrud.compact(path)
        False
    """
    with open(path, "rb") as fh:
        data = fh.read()
    handler = handler_for(path, data)
    try:
        new = handler.compact_bytes(data)
        md = handler.read(data)
    except MetacrudError as refusal:
        raise _naming(path, refusal) from refusal
    _replace(path, data, new, handler, md, backup)
    return new != data


def _replace(path: str, data: bytes, new: bytes, handler: Handler, md: Metadata,
             backup: bool) -> None:
    """Put new in place of path's content, data, once it is seen to carry md."""
    # Verify before touching the original: what we wrote must read back identically.
    check = handler.read(new)
    if check != md:
        raise MetacrudError(
            "internal check failed: metadata did not read back correctly from %s; "
            "file left unchanged" % path
        )
    if new == data:
        return
    directory = os.path.dirname(os.path.abspath(path))
    if backup:
        shutil.copy2(path, path + ".bak")
    fd, tmp = tempfile.mkstemp(prefix=".metacrud-", dir=directory)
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
