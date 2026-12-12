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

"""Recreate the two EPUB samples written by hand: tests/fixtures/sample_epub2.epub
(an EPUB 2 book, its package file laid out on lines, with the attributes and
the <meta name> elements other software writes) and sample_refined.epub (an
EPUB 3 book with refining <meta> elements, a declared prefix and a <link>).

Standard library only.  The files are the same on every run.  sample.epub is
not made here: it is LibreOffice's export of sample.odt
(soffice --headless --convert-to epub sample.odt).
"""
import os
import zipfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
WHEN = (2026, 12, 1, 0, 0, 0)

CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="%s" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

CHAPTER = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>Chapter 1</title></head>
  <body><h1>Chapter 1</h1><p>A sample chapter, with unicode: café ☃</p></body>
</html>
"""

NCX = """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head><meta name="dtb:uid" content="urn:uuid:6f1c5c0a-5d0e-4c53-9a50-0d5a7f1e2b01"/></head>
  <docTitle><text>Sample book</text></docTitle>
  <navMap>
    <navPoint id="chapter1" playOrder="1">
      <navLabel><text>Chapter 1</text></navLabel>
      <content src="chapter1.xhtml"/>
    </navPoint>
  </navMap>
</ncx>
"""

NAV = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
  <head><title>Contents</title></head>
  <body><nav epub:type="toc"><ol><li><a href="chapter1.xhtml">Chapter 1</a></li></ol></nav></body>
</html>
"""

PACKAGE_2 = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="BookId">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <!-- written by hand, in the way of older e-book software -->
    <dc:identifier id="BookId" opf:scheme="UUID">urn:uuid:6f1c5c0a-5d0e-4c53-9a50-0d5a7f1e2b01</dc:identifier>
    <dc:title>Sample book</dc:title>
    <dc:creator opf:role="aut" opf:file-as="Lee, Ann">Ann Lee</dc:creator>
    <dc:language>en</dc:language>
    <dc:date opf:event="publication">2026-12-01</dc:date>
    <meta name="cover" content="cover-image"/>
    <meta name="calibre:series" content="Samples"/>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="chapter1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="chapter1"/>
  </spine>
</package>
"""

PACKAGE_3 = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" prefix="shelf: http://example.org/shelf/">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="pub-id">urn:uuid:0b0e3f0e-7c1c-4f58-8f0a-3d6c2a9b5e02</dc:identifier>
    <dc:title id="t1" xml:lang="en">Sample book</dc:title>
    <meta refines="#t1" property="title-type">main</meta>
    <dc:creator id="c1">Ann Lee</dc:creator>
    <meta refines="#c1" property="role" scheme="marc:relators">aut</meta>
    <dc:creator id="c2">Bo Chen</dc:creator>
    <meta refines="#c2" property="role" scheme="marc:relators">ill</meta>
    <dc:language>en</dc:language>
    <meta property="dcterms:modified">2026-12-01T00:00:00Z</meta>
    <meta property="rendition:layout">reflowable</meta>
    <meta property="shelf:mark">B4</meta>
    <meta property="belongs-to-collection">Samples</meta>
    <link rel="shelf:record" href="record.xml"/>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="chapter1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="chapter1"/>
  </spine>
</package>
"""


def book(name, package_path, parts):
    """Write an EPUB: the mimetype first and stored, then the parts."""
    folder = os.path.dirname(package_path)
    with zipfile.ZipFile(os.path.join(HERE, name), "w") as out:
        out.writestr(zipfile.ZipInfo("mimetype", WHEN), "application/epub+zip")
        parts = [("META-INF/container.xml", CONTAINER % package_path)] + [
            (folder + "/" + part if folder else part, text) for part, text in parts]
        for part, text in parts:
            info = zipfile.ZipInfo(part, WHEN)
            info.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(info, text.encode("utf-8"))


book("sample_epub2.epub", "OEBPS/content.opf",
     [("content.opf", PACKAGE_2), ("toc.ncx", NCX), ("chapter1.xhtml", CHAPTER)])
book("sample_refined.epub", "package.opf",
     [("package.opf", PACKAGE_3), ("nav.xhtml", NAV), ("chapter1.xhtml", CHAPTER)])
