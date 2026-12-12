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

"""Make the HEIC and AVIF samples.

Needs Pillow with AVIF support and ffmpeg with libx265 (on PATH, or the
imageio-ffmpeg package).  Run from the repository root:
python tests/make_heif_fixtures.py

    sample.avif       as Pillow (libavif) writes a picture
    sample_xmp.avif   the same with an XMP packet Pillow put in it
    sample_exif.avif  the same with Exif data, which is an item that refers
                      to the picture as an XMP item does
    sample.heic       one HEVC picture, encoded by x265, in a HEIF file
                      put together here box by box

No program here writes HEIC, so the last is assembled by hand from an MP4
holding one HEVC frame: the decoder's configuration ('hvcC') and the
frame's bytes are taken from it as they are.
"""
import os
import shutil
import struct
import subprocess
import tempfile

from PIL import Image

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
WIDTH, HEIGHT = 64, 48
PACKET = (
    b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>'
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
    b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
    b'<dc:source>By Pillow</dc:source></rdf:Description></rdf:RDF></x:xmpmeta>'
    b'<?xpacket end="w"?>')


def fixture(name):
    return os.path.join(HERE, name)


def ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def picture():
    image = Image.new("RGB", (WIDTH, HEIGHT))
    for x in range(WIDTH):
        for y in range(HEIGHT):
            image.putpixel((x, y), (x * 4 % 256, y * 5 % 256, (x + y) % 256))
    return image


def box(kind, content):
    return struct.pack(">I4s", 8 + len(content), kind) + content


def full(kind, content, version=0, flags=0):
    return box(kind, struct.pack(">I", version << 24 | flags) + content)


def children(data, start, end):
    """(type, content start, content end) of the boxes in a span."""
    pos = start
    while pos < end:
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        yield kind, pos + 8, pos + length
        pos += length


def find(data, path, start=0, end=None, skip=None):
    """The content span of the box reached by a path of types; `skip` gives
    the bytes to step over at the start of a box's content."""
    end = len(data) if end is None else end
    for kind, inner, stop in children(data, start, end):
        if kind == path[0]:
            if len(path) == 1:
                return inner, stop
            return find(data, path[1:], inner + (skip or {}).get(kind, 0), stop, skip)
    raise ValueError("no %r box" % path[0])


def hevc_frame(folder):
    """(the 'hvcC' box, the bytes of the frame) of one picture encoded by x265."""
    source = os.path.join(folder, "picture.png")
    movie = os.path.join(folder, "frame.mp4")
    picture().save(source)
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", source, "-frames:v", "1",
                    "-c:v", "libx265", "-x265-params", "log-level=none", "-pix_fmt",
                    "yuv420p", "-tag:v", "hvc1", "-fflags", "+bitexact", movie], check=True)
    with open(movie, "rb") as fh:
        data = fh.read()
    table = ("moov", "trak", "mdia", "minf", "stbl")
    path = [name.encode() for name in table]
    # A sample description: 8 bytes before the entries, 78 in a picture's entry.
    start, end = find(data, path + [b"stsd", b"hvc1", b"hvcC"],
                      skip={b"stsd": 8, b"hvc1": 78})
    config = data[start - 8:end]
    start, _ = find(data, path + [b"stco"])
    offset = struct.unpack(">I", data[start + 8:start + 12])[0]
    start, _ = find(data, path + [b"stsz"])
    # One size for every sample, or when that is zero a size for each.
    size = (struct.unpack(">I", data[start + 4:start + 8])[0]
            or struct.unpack(">I", data[start + 12:start + 16])[0])
    return config, data[offset:offset + size]


def heic(config, frame):
    """A HEIF file holding one HEVC picture."""
    file_type = box(b"ftyp", b"heic" + struct.pack(">I", 0) + b"mif1heic")
    properties = box(b"iprp", box(b"ipco", config + full(b"ispe", struct.pack(
        ">II", WIDTH, HEIGHT))) + full(b"ipma", struct.pack(">IHBBB", 1, 1, 2, 0x81, 0x02)))
    handler = full(b"hdlr", struct.pack(">I4s12s", 0, b"pict", b"") + b"\x00")
    primary = full(b"pitm", struct.pack(">H", 1))
    infos = full(b"iinf", struct.pack(">H", 1) + full(
        b"infe", struct.pack(">HH4s", 1, 0, b"hvc1") + b"\x00", version=2))
    location = struct.pack(">HHHHHII", 0x4400, 1, 1, 0, 1, 0, len(frame))
    rest = len(file_type) + 12 + len(handler) + len(primary) + len(infos) + len(properties)
    start = rest + len(full(b"iloc", location)) + 8
    location = struct.pack(">HHHHHII", 0x4400, 1, 1, 0, 1, start, len(frame))
    meta = full(b"meta", handler + primary + full(b"iloc", location) + infos + properties)
    return file_type + meta + box(b"mdat", frame)


def main():
    picture().save(fixture("sample.avif"), quality=60)
    picture().save(fixture("sample_xmp.avif"), quality=60, xmp=PACKET)
    exif = Image.Exif()
    exif[0x010E] = "Sample picture"
    picture().save(fixture("sample_exif.avif"), quality=60, exif=exif)
    with tempfile.TemporaryDirectory() as folder:
        config, frame = hevc_frame(folder)
    with open(fixture("sample.heic"), "wb") as fh:
        fh.write(heic(config, frame))


if __name__ == "__main__":
    main()
