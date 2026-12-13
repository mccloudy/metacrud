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

"""AVI video: the XMP packet lives in a '_PMX' chunk of the RIFF container.

The chunk is added after the others (the headers, the frames and the index),
so nothing the index points at moves.

A long AVI continues in further RIFF containers ('AVIX') after the first,
found through indexes that count from the start of the file.  Growing the
first container would move them, so such a file is not written to.
"""
from __future__ import annotations

from ..model import MetacrudError
from ..registry import register
from .riff import RIFF, XmpChunkHandler


@register
class AviHandler(XmpChunkHandler):
    name = "avi"
    description = "AVI video"
    extensions = (".avi",)
    label = "AVI"
    form = b"AVI "

    def check_rest(self, rest: bytes) -> None:
        if rest.startswith(RIFF):
            raise MetacrudError("AVI in more than one RIFF part cannot be changed")
