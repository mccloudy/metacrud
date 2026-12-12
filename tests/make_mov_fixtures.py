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

"""Make the QuickTime samples that are laid out differently from sample.mov.

Needs ffmpeg (on PATH, or the imageio-ffmpeg package) and exiftool.  Run
from the repository root:  python tests/make_mov_fixtures.py

    sample_faststart.mov   the movie header before the sound and pictures
    sample_padded.mov      the same with a 'free' box after the header
    sample_exiftool.mov    sample.mov given a title by exiftool
    sample_tags.mov        sample.mov given tags of its own by ffmpeg
"""
import os
import shutil
import struct
import subprocess

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
PADDING = 16384
CONTAINERS = (b"moov", b"trak", b"mdia", b"minf", b"stbl")


def fixture(name):
    return os.path.join(HERE, name)


def ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def shifted(box, by):
    """A box with every chunk offset inside it moved on by a number of bytes."""
    kind = box[4:8]
    if kind == b"stco":
        count = struct.unpack(">I", box[12:16])[0]
        offsets = struct.unpack(">%dI" % count, box[16:16 + 4 * count])
        return box[:16] + struct.pack(">%dI" % count, *[offset + by for offset in offsets])
    if kind not in CONTAINERS:
        return box
    inner, pos = b"", 8
    while pos < len(box):
        length = struct.unpack(">I", box[pos:pos + 4])[0]
        inner += shifted(box[pos:pos + length], by)
        pos += length
    return box[:8] + inner


def padded(data):
    """A file whose movie header comes first, with a 'free' box put after
    the header and the chunk offsets moved on to match."""
    pos = 0
    while data[pos + 4:pos + 8] != b"moov":
        pos += struct.unpack(">I", data[pos:pos + 4])[0]
    end = pos + struct.unpack(">I", data[pos:pos + 4])[0]
    free = struct.pack(">I4s", PADDING, b"free") + b"\x00" * (PADDING - 8)
    return data[:pos] + shifted(data[pos:end], PADDING) + free + data[end:]


def main():
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", fixture("sample.mov"),
                    "-c", "copy", "-movflags", "+faststart", "-fflags", "+bitexact",
                    fixture("sample_faststart.mov")], check=True)
    with open(fixture("sample_faststart.mov"), "rb") as fh:
        data = fh.read()
    with open(fixture("sample_padded.mov"), "wb") as fh:
        fh.write(padded(data))
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", fixture("sample.mov"),
                    "-c", "copy", "-fflags", "+bitexact", "-metadata", "title=Tone",
                    "-metadata", "artist=ffmpeg", "-metadata", "comment=A tone",
                    "-metadata", "copyright=(c) 2026", "-metadata", "date=2026",
                    fixture("sample_tags.mov")], check=True)
    shutil.copyfile(fixture("sample.mov"), fixture("sample_exiftool.mov"))
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-XMP-dc:Title=By exiftool",
                    fixture("sample_exiftool.mov")], check=True)


if __name__ == "__main__":
    main()
