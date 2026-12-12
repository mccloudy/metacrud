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

"""WAV sound: the XMP packet lives in a '_PMX' chunk of the RIFF container.

The chunk is added after the others, so the sound and every other chunk stay
where they are.  Files over 4 GB (RF64, BW64) are not RIFF files and are not
handled.
"""
from __future__ import annotations

from ..registry import register
from .riff import XmpChunkHandler


@register
class WavHandler(XmpChunkHandler):
    name = "wav"
    description = "WAV sound"
    extensions = (".wav", ".wave")
    label = "WAV"
    form = b"WAVE"
