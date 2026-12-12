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

"""How the text of a file is encoded, for the handlers that edit text."""
from __future__ import annotations

import codecs
import re
from typing import Tuple

_XML_DECLARED = re.compile(br"^<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']")


def bom_encoding(data: bytes) -> Tuple[bytes, str]:
    """Return (bom, encoding).  UTF-8 unless a UTF-16 byte-order mark is present."""
    if data.startswith(codecs.BOM_UTF8):
        return codecs.BOM_UTF8, "utf-8"
    if data.startswith(codecs.BOM_UTF16_LE):
        return codecs.BOM_UTF16_LE, "utf-16-le"
    if data.startswith(codecs.BOM_UTF16_BE):
        return codecs.BOM_UTF16_BE, "utf-16-be"
    return b"", "utf-8"


def xml_encoding(data: bytes) -> Tuple[bytes, str]:
    """The byte-order mark and encoding of an XML file: as its mark says,
    else as its XML declaration says, else UTF-8."""
    bom, encoding = bom_encoding(data)
    declared = None if bom else _XML_DECLARED.match(data)
    return bom, declared.group(1).decode("ascii") if declared else encoding
