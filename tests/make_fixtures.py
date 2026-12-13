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

"""Regenerate tests/fixtures.  Needs Pillow, reportlab, pikepdf, python-docx,
python-pptx, openpyxl and nbformat.  The generated files are committed, so the test
suite itself needs none of these."""
import os, sys
from PIL import Image, ImageDraw
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
os.makedirs(HERE, exist_ok=True)
p = lambda n: os.path.join(HERE, n)

img = Image.new("RGB", (64, 48), (30, 90, 160))
d = ImageDraw.Draw(img); d.rectangle((8, 8, 40, 30), fill=(240, 200, 40)); d.line((0, 47, 63, 0), fill=(255, 255, 255))
img.save(p("sample.png"))
img.save(p("sample.jpg"), quality=90)
exif = Image.Exif(); exif[0x010F] = "TestCam"; exif[0x0110] = "Model 1"
img.save(p("sample_exif.jpg"), quality=90, exif=exif)

img.save(p("sample.gif"), comment=b"sample comment")
frames = [img, img.rotate(180), img.transpose(Image.FLIP_LEFT_RIGHT)]
frames[0].save(p("sample_animated.gif"), save_all=True, append_images=frames[1:], duration=120, loop=0)
img.convert("P").save(p("sample_87a.gif"))

img.save(p("sample.webp"), quality=80)
img.convert("RGBA").rotate(30, expand=True).save(p("sample_lossless.webp"), lossless=True)
img.save(p("sample_exif.webp"), quality=80, exif=exif)
frames[0].save(p("sample_animated.webp"), save_all=True, append_images=frames[1:], duration=120, loop=0)

img.save(p("sample.tif"))
img.convert("I;16B").save(p("sample_be.tif"))
img.save(p("sample_pages.tif"), save_all=True, append_images=[img.rotate(180)], compression="tiff_lzw")

from reportlab.pdfgen import canvas
c = canvas.Canvas(p("sample.pdf"), pageCompression=0)
c.setTitle("Original title"); c.setAuthor("Original Author")
c.drawString(72, 720, "Hello from the sample PDF."); c.showPage()
c.drawString(72, 720, "Second page."); c.save()

import pikepdf
with pikepdf.open(p("sample.pdf")) as pdf:
    pdf.save(p("sample_xrefstream.pdf"), object_stream_mode=pikepdf.ObjectStreamMode.generate, compress_streams=True)
with pikepdf.open(p("sample.pdf")) as pdf:
    with pdf.open_metadata() as meta:
        meta["dc:title"] = "XMP title"; meta["dc:creator"] = ["Ann", "Bob"]; meta["xmp:CreatorTool"] = "fixture"
    pdf.save(p("sample_with_xmp.pdf"), object_stream_mode=pikepdf.ObjectStreamMode.generate)
with pikepdf.open(p("sample.pdf")) as pdf:
    pdf.save(p("sample_encrypted.pdf"), encryption=pikepdf.Encryption(owner="o", user=""))

import docx
doc = docx.Document(); doc.add_heading("Sample document", 1); doc.add_paragraph("Body text of the sample Word file.")
doc.save(p("sample.docx"))
from pptx import Presentation
prs = Presentation(); s = prs.slides.add_slide(prs.slide_layouts[0]); s.shapes.title.text = "Sample deck"
prs.save(p("sample.pptx"))
import openpyxl
wb = openpyxl.Workbook(); ws = wb.active; ws.append(["a", "b"]); ws.append([1, 2]); wb.save(p("sample.xlsx"))

import nbformat
from nbformat import v4
nb = v4.new_notebook()
nb.metadata["kernelspec"] = {"display_name": "Python 3 (ipykernel)", "language": "python", "name": "python3"}
nb.metadata["language_info"] = {"name": "python", "version": "3.12.0"}
nb.cells = [v4.new_markdown_cell("# Sample notebook\n\nWith unicode: café ☃", id="intro"),
            v4.new_code_cell("print('metadata = {}')", id="code", execution_count=1,
                             outputs=[v4.new_output("stream", name="stdout", text="metadata = {}\n")])]
nbformat.validate(nb)
nbformat.write(nb, p("sample.ipynb"))

# tar archives in the formats programs write, with fixed times and owners
# so that they come out the same on every run.
import io
import tarfile


def tar_member(name, text):
    info = tarfile.TarInfo(name)
    data = text.encode("utf-8")
    info.size, info.mtime, info.mode = len(data), 1796083200, 0o644
    info.uname, info.gname = "user", "group"
    return info, io.BytesIO(data)


TAR_SAMPLES = {
    "sample.tar": (tarfile.GNU_FORMAT, {}),
    "sample_ustar.tar": (tarfile.USTAR_FORMAT, {}),
    "sample_pax.tar": (tarfile.PAX_FORMAT, {}),
    # As "git archive" writes: a global header holding the commit.
    "sample_git.tar": (tarfile.PAX_FORMAT,
                       {"comment": "0123456789abcdef0123456789abcdef01234567"}),
}
for name, (layout, headers) in TAR_SAMPLES.items():
    with tarfile.open(p(name), "w", format=layout, pax_headers=headers) as archive:
        archive.addfile(*tar_member("notes/caf\u00e9.txt", "First line.\n"))
        archive.addfile(*tar_member("data.csv", "x,y\n1,2\n"))
with tarfile.open(p("sample_empty.tar"), "w"):
    pass
# sample_gnutar.tar is GNU tar's own work and is not made here:
#   tar --format=gnu --mtime='2026-12-01 00:00:00Z' --owner=0 --group=0 \
#       --numeric-owner -cf sample_gnutar.tar a.txt b.csv

# JSON as different programs lay it out; written as bytes so nothing is translated.
JSON_SAMPLES = {
    "sample.json": '{\n  "station": "A7",\n  "place": "caf\u00e9 \u2603",\n'
                   '  "readings": [1.2, 1.4],\n  "nested": {"metacrud": "not ours"}\n}\n',
    "sample_compact.json": '{"station":"A7","readings":[1.2,1.4],"nested":{"a":null}}',
    "sample_crlf.json": '\ufeff{\r\n\t"station": "A7",\r\n\t"readings": [\r\n\t\t1.2,\r\n'
                        '\t\t1.4\r\n\t]\r\n}\r\n',
    "sample_empty.json": "{}\n",
    "sample.jsonld": '{\n  "@context": {"schema": "https://schema.org/"},\n'
                     '  "@id": "https://example.org/dataset/7",\n  "@type": "schema:Dataset",\n'
                     '  "schema:name": "Station A7"\n}\n',
    "sample_vocab.jsonld": '{\n  "@context": {"@vocab": "https://schema.org/"},\n'
                           '  "@type": "Dataset",\n  "name": "Station A7"\n}\n',
}
for name, text in JSON_SAMPLES.items():
    with open(p(name), "wb") as fh:
        fh.write(text.encode("utf-8"))

open(p("sample.csv"), "w", newline="").write("timestamp,air_temp,wind_speed,pressure\r\n2026-12-01T00:00:00Z,-3.2,4.1,1013.6\r\n2026-12-01T01:00:00Z,-3.9,3.7,1013.9\r\n")
open(p("sample.txt"), "w").write("First line of the note.\nSecond line, with unicode: café ☃\n")
print(sorted(os.listdir(HERE)))
