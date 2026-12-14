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

"""Test suite.  Standard library only:

    python -m unittest discover -s tests -v

Extra checks with independent parsers (Pillow, pypdf, python-docx, python-pptx,
openpyxl, qpdf) run automatically when those are installed and are skipped
otherwise.
"""
import contextlib
import dataclasses
import datetime
import doctest
import fnmatch
import gzip
import hashlib
import importlib
import importlib.util
import inspect
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
import warnings
import wave
from xml.parsers import expat
import xml.etree.ElementTree as ET
import zipfile
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
EXAMPLES = os.path.join(ROOT, "docs", "examples")

# The suite must not depend on the configuration of the machine it runs on.
os.environ["METACRUD_CONFIG"] = os.devnull
os.environ.pop("METACRUD_TEMPLATES", None)

import metacrud                                    # noqa: E402
from metacrud import Metadata, MetacrudError, format_key, parse_key   # noqa: E402
from metacrud.cli import main as cli               # noqa: E402
from metacrud import export, xmp                   # noqa: E402
from metacrud import gui, load_template, Template, TemplateField   # noqa: E402
from metacrud.cli import build_parser              # noqa: E402
from metacrud.handlers import png as png_mod, jpeg as jpeg_mod  # noqa: E402
from metacrud.handlers import pdf as pdf_mod      # noqa: E402
from metacrud.handlers import odf as odf_mod      # noqa: E402
from metacrud.handlers import cfb as cfb_mod, oleoffice as ole_mod, oleprops    # noqa: E402
from metacrud.handlers import gif as gif_mod      # noqa: E402
from metacrud.handlers import webp as webp_mod    # noqa: E402
from metacrud.handlers import tiff as tiff_mod    # noqa: E402
from metacrud.handlers import notebook as notebook_mod    # noqa: E402
from metacrud.handlers import ziparchive as zip_mod    # noqa: E402
from metacrud.handlers import tar as tar_mod      # noqa: E402
from metacrud.handlers import netcdf as netcdf_mod    # noqa: E402
from metacrud.handlers import nativeattrs    # noqa: E402
from metacrud.handlers import hdf5 as hdf5_mod    # noqa: E402
from metacrud.handlers import parquet as parquet_mod, thriftcompact    # noqa: E402
from metacrud.handlers import jsonfile as json_mod, jsonmember    # noqa: E402
from metacrud.handlers import riff as riff_mod    # noqa: E402
from metacrud.handlers import mp3 as mp3_mod      # noqa: E402
from metacrud.handlers import flac as flac_mod    # noqa: E402
from metacrud.handlers import ogg as ogg_mod      # noqa: E402
from metacrud.handlers import mp4 as mp4_mod      # noqa: E402
from metacrud.handlers import quicktime as quicktime_mod      # noqa: E402
from metacrud.handlers import heif as heif_mod    # noqa: E402
from metacrud.handlers import epub as epub_mod    # noqa: E402
from metacrud.handlers import vorbiscomment      # noqa: E402
from metacrud.model import KNOWN_PREFIXES         # noqa: E402
from metacrud import model                         # noqa: E402
from metacrud import completion, keys, manpage     # noqa: E402
from metacrud import rdfterms, values              # noqa: E402
from metacrud.jsonld import read_jsonld            # noqa: E402
from metacrud.turtle import read_turtle            # noqa: E402
import build                                      # noqa: E402

ALL = ["sample.txt", "sample.csv", "sample.png", "sample.jpg", "sample_exif.jpg",
       "sample.gif", "sample_animated.gif",
       "sample.webp", "sample_lossless.webp", "sample_exif.webp", "sample_animated.webp",
       "sample.tif", "sample_be.tif", "sample_pages.tif",
       "sample.svg", "sample_inkscape.svg",
       "sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf",
       "sample.docx", "sample.pptx", "sample.xlsx",
       "sample.doc", "sample.xls", "sample.ppt",
       "sample.odt", "sample.ods", "sample.odp", "sample.ipynb",
       "sample.json", "sample_compact.json", "sample_crlf.json", "sample_empty.json",
       "sample.jsonld", "sample_vocab.jsonld",
       "sample.zip", "sample_comment.zip",
       "sample.tar", "sample_ustar.tar", "sample_pax.tar", "sample_git.tar",
       "sample_gnutar.tar",
       "sample.wav", "sample_8bit.wav", "sample_info.wav", "sample.avi",
       "sample.mp3", "sample_id3v23.mp3", "sample_id3v24.mp3", "sample_padded.mp3",
       "sample.flac", "sample_bare.flac", "sample.ogg", "sample.opus",
       "sample_fragmented.mp4", "sample.mov", "sample_padded.mov",
       "sample.heic", "sample.avif", "sample_exif.avif",
       "sample.nc", "sample_cdf5.nc", "sample.parquet", "sample_bare.parquet"]

# Signed with a certificate made for the purpose (tests/make_signed_fixtures.py):
# as it was, and after two metadata updates that the signature therefore covers.
SIGNED_PDFS = ("sample_signed.pdf", "sample_signed_after_metadata.pdf")

# One sample per comment style, plus the placement special cases.
TEXT_FAMILY = ["sample.py", "sample.sh", "sample_script", "sample.c", "sample.go", "sample.js",
               "sample.php", "sample.rs", "Sample.java", "sample.rb", "sample.pl", "sample.sql",
               "sample.rkt", "sample.bat", "sample_plain.md", "sample_fragment.html",
               "sample.css", "sample.ml", "sample.tex", "sample.f90", "sample.vb", "sample.ini",
               "Makefile", "sample.yaml", "sample.toml",
               "sample_plain.rst", "sample_plain.mdx", "sample_plain.adoc", "sample_plain.org",
               "sample.xml"]
ALL += TEXT_FAMILY

# The keys some text formats keep in fields of their own, which a renderer shows.
FIELD_KEYS = ("dc:title", "dc:creator", "dc:description", "dc:subject", "dc:date")

TRICKY = [
    ("dc:title", ["Q3 Sales \u2014 caf\u00e9 \u2603 \U0001F4C8"]),
    ("dc:creator", ["Jane Doe", "Bob Roe"]),
    ("dc:subject", ["sales", "finance", "north-west"]),
    ("dc:description", ["Line one\nLine two\n\twith a tab and <xml> & \"quotes\" = signs"]),
    ("xmpRights:Owner", ["Finance"]),
    ("local:project", ["Apollo"]),
    ("local:padded", ["  leading and trailing spaces  "]),
    ("local:empty", [""]),
    ("local:backslash", ["C:\\temp\\new file.txt \\n literal"]),
    ("local:long", ["x" * 5000]),
    ("qudt:hasUnit", ["unit:DEG_C"]),
    ("local:terminators", ["a --> b */ c *) d \\x3e e --\\x3e f"]),
]
SCOPED = [
    (("column", "air_temp"), "qudt:hasUnit", ["unit:DEG_C"]),
    (("column", "air_temp"), "dc:description", ["Air temperature at 2 m"]),
    (("column", "weird ] name = x"), "local:note", ["brackets and equals in the column name"]),
    (("sheet", "Summary"), "local:reviewed", ["yes"]),
]


def have(module):
    try:
        importlib.import_module(module)
        return True
    except Exception:
        return False


def ffmpeg_program():
    """The ffmpeg to check sound and video with: the one on PATH, else the
    one the imageio-ffmpeg package carries, else None."""
    found = shutil.which("ffmpeg")
    if found or not have("imageio_ffmpeg"):
        return found
    return importlib.import_module("imageio_ffmpeg").get_ffmpeg_exe()


def unix_lines(output):
    """A program's output with each Windows line end made a Unix one: a
    program on Windows that writes text ends its lines with CR LF."""
    return output.replace(b"\r\n", b"\n")


def rb(path):
    with open(path, "rb") as fh:
        return fh.read()


def wb(path, data):
    with open(path, "wb") as fh:
        fh.write(data)


def sha(path):
    return hashlib.sha256(rb(path)).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="metacrud-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def refusal(self, path, message):
        """A format's refusal of a file as the API words it: the file first."""
        return "%s: %s" % (path, message)

    def printed(self, path, message):
        """That refusal as the command line prints it."""
        return "metacrud: %s\n" % self.refusal(path, message)

    def copy(self, name, as_name=None):
        dst = os.path.join(self.dir, as_name or name)
        shutil.copyfile(os.path.join(FIXTURES, name), dst)
        return dst

    def fill(self, path, keep=()):
        """Give the file every awkward value; the keys in keep stay as they are."""
        md = metacrud.read(path)
        md.declare_prefix("ex", "http://example.org/ns#")
        for key, values in TRICKY:
            if key not in keep:
                md.set(key, values)
        for scope, key, values in SCOPED:
            md.set(key, values, scope)
        md.set("ex:custom", ["declared prefix"])
        metacrud.write(path, md)
        return md

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli(list(argv))
        return code, out.getvalue(), err.getvalue()


class ModelTests(unittest.TestCase):
    def test_key_parsing(self):
        self.assertEqual(parse_key("title"), (None, "dc:title"))
        self.assertEqual(parse_key("project"), (None, "local:project"))
        self.assertEqual(parse_key("qudt:hasUnit"), (None, "qudt:hasUnit"))
        self.assertEqual(parse_key("column[air_temp].qudt:hasUnit"),
                         (("column", "air_temp"), "qudt:hasUnit"))
        self.assertEqual(parse_key(r"column[a \] b].owner"),
                         (("column", "a ] b"), "xmpRights:Owner"))
        for bad in ("has space", "1abc", "a:b:c", ""):
            with self.assertRaises(MetacrudError):
                parse_key(bad)

    def test_scope_formatting_and_grouping(self):
        self.assertEqual(metacrud.format_scope(("column", "air_temp")), "column[air_temp]")
        self.assertEqual(metacrud.format_scope(("column", "a ] b")), r"column[a \] b]")
        self.assertEqual(format_key(("column", "a ] b"), "dc:title"), r"column[a \] b].dc:title")
        md = Metadata()
        self.assertEqual(md.by_scope(), [])
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "air_temp"))
        md.set("dc:description", ["Totals"], ("sheet", "Summary"))
        md.set("dc:title", ["Weather"])
        md.set("dc:description", ["Air"], ("column", "air_temp"))
        groups = md.by_scope()
        self.assertEqual([scope for scope, _ in groups],
                         [None, ("column", "air_temp"), ("sheet", "Summary")])
        self.assertEqual([entry.key for entry in groups[1][1]],
                         ["qudt:hasUnit", "dc:description"])
        self.assertEqual(sum(len(entries) for _, entries in groups), len(md.entries))
        md.delete("dc:title")
        self.assertEqual(md.by_scope()[0][0], ("column", "air_temp"))

    def test_lines_round_trip(self):
        md = Metadata()
        for key, values in TRICKY:
            md.set(key, values)
        for scope, key, values in SCOPED:
            md.set(key, values, scope)
        again = Metadata.from_lines(md.lines())
        self.assertEqual(md, again)
        self.assertEqual(md.used_prefixes(), again.prefixes)

    def test_unknown_prefix_is_rejected(self):
        md = Metadata()
        with self.assertRaises(MetacrudError):
            md.set("nope:thing", ["x"])
        md.declare_prefix("nope", "http://example.org/nope/")
        md.set("nope:thing", ["x"])

    def test_single_valued_keys(self):
        md = Metadata()
        with self.assertRaises(MetacrudError):
            md.set("dc:title", ["a", "b"])

    def test_turtle_export(self):
        md = Metadata()
        md.set("dc:title", ["Weather"])
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "air_temp"))
        ttl = export.to_turtle(md)
        self.assertIn('<> dc:title "Weather"', ttl)
        self.assertIn('csvw:name "air_temp"', ttl)
        self.assertIn("qudt:hasUnit unit:DEG_C", ttl)
        self.assertIn("@prefix unit: <http://qudt.org/vocab/unit/> .", ttl)


class RdfXmlExportTests(Base):
    """`metacrud export --format rdfxml`: the statements of the Turtle export as RDF/XML."""

    BASE = "http://example.org/file"

    def workbook(self):
        """Metadata with every kind of part: columns, sheets with columns, parts in parts."""
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("dc:creator", ["Jane Doe", "Bob Roe"])
        md.set("dc:source", ["https://example.org/data?a=1&b=2"])
        md.set("qudt:hasUnit", ["unit:FT"], ("column", "height"))
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth", ("sheet", "Summary")))
        md.set("dc:description", ["Depth"], ("column", "depth", ("sheet", "Summary")))
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        md.set("local:note", ["no columns"], ("sheet", "Notes"))
        md.set("local:k", ["v"], ("dataset", "d", ("group", "g")))
        return md

    def graphs(self, md):
        """What an RDF reader makes of the RDF/XML export and of the Turtle export."""
        rdflib = importlib.import_module("rdflib")
        return (rdflib.Graph().parse(data=export.to_rdfxml(md), format="xml",
                                     publicID=self.BASE),
                rdflib.Graph().parse(data=export.to_turtle(md), format="turtle",
                                     publicID=self.BASE))

    def test_document(self):
        md = Metadata()
        md.set("dc:title", ["Wind & <rain>"])
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "air_temp"))
        md.set("local:checked", ["yes"], ("page", "2"))
        rdf = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
        self.assertEqual(export.to_rdfxml(md), "\n".join([
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<rdf:RDF xmlns:rdf="%s"' % rdf,
            '         xmlns:dc="http://purl.org/dc/elements/1.1/"',
            '         xmlns:qudt="http://qudt.org/schema/qudt/"',
            '         xmlns:unit="http://qudt.org/vocab/unit/"',
            '         xmlns:local="urn:metacrud:local/"',
            '         xmlns:csvw="http://www.w3.org/ns/csvw#"',
            '         xmlns:metacrud="urn:metacrud:1.0/">',
            '  <rdf:Description rdf:about="">',
            '    <dc:title>Wind &amp; &lt;rain&gt;</dc:title>',
            '    <csvw:tableSchema rdf:parseType="Resource">',
            '      <csvw:column rdf:parseType="Collection">',
            '        <rdf:Description>',
            '          <csvw:name>air_temp</csvw:name>',
            '          <qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/DEG_C"/>',
            '        </rdf:Description>',
            '      </csvw:column>',
            '    </csvw:tableSchema>',
            '    <metacrud:part rdf:parseType="Resource">',
            '      <metacrud:partType>page</metacrud:partType>',
            '      <metacrud:partName>2</metacrud:partName>',
            '      <local:checked>yes</local:checked>',
            '    </metacrud:part>',
            '  </rdf:Description>',
            '</rdf:RDF>', '']))

    def test_documents_are_well_formed(self):
        for md in (Metadata(), self.workbook()):
            root = ET.fromstring(export.to_rdfxml(md).encode("utf-8"))
            self.assertEqual(root.tag,
                             "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}RDF")
        self.assertEqual(len(ET.fromstring(export.to_rdfxml(Metadata()))), 0)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_an_rdf_reader_gets_the_statements_of_the_turtle_export(self):
        compare = importlib.import_module("rdflib.compare")
        xml, turtle = self.graphs(self.workbook())
        self.assertEqual(len(xml), len(turtle))
        self.assertTrue(compare.isomorphic(xml, turtle))
        for name in ALL:
            with self.subTest(name=name):
                path = self.copy(name)
                self.fill(path)
                xml, turtle = self.graphs(metacrud.read(path))
                self.assertTrue(len(xml))
                self.assertTrue(compare.isomorphic(xml, turtle))

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_text_is_kept_character_for_character(self):
        rdflib = importlib.import_module("rdflib")
        md = Metadata()
        for value in ("  two  spaces  ", "line\nbreak", "carriage\r\nreturn", "tab\there",
                      "caf\u00e9 \u65e5\u672c", "a < b & c > d \"quoted\" 'single'",
                      "not:declared", "]]>"):
            with self.subTest(value=value):
                md.set("dc:title", [value])
                xml, turtle = self.graphs(md)
                self.assertEqual(list(xml.objects()), [rdflib.Literal(value)])
                self.assertEqual(list(turtle.objects()), [rdflib.Literal(value)])

    def test_a_character_xml_cannot_hold_is_refused(self):
        # No command stores such a value; a file written by something else may hold one.
        for scope in (None, ("column", "depth")):
            with self.subTest(scope=scope):
                md = Metadata()
                md.set("dc:title", ["Survey"], scope)
                md.entries.append(metacrud.Entry(scope, "dc:description", "bell\x07"))
                with self.assertRaises(MetacrudError) as caught:
                    export.to_rdfxml(md)
                self.assertEqual(str(caught.exception),
                                 "dc:description: value has a character XML cannot hold")

    def test_command(self):
        path = self.copy("sample.csv")
        md = self.fill(path)
        code, out, err = self.run_cli("export", path, "--format", "rdfxml")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, export.to_rdfxml(metacrud.read(path)))
        self.assertTrue(md.entries)


class SplitValuesTests(unittest.TestCase):
    def test_split_values(self):
        for key, value, separator, expected in [
            ("dc:subject", "sales,finance", ",", ["sales", "finance"]),
            ("dc:subject", " sales , finance ", ",", ["sales", "finance"]),
            ("dc:subject", "sales,,finance,", ",", ["sales", "finance"]),
            ("dc:subject", "sales", ",", ["sales"]),
            ("dc:subject", " , ", ",", []),
            ("dc:creator", "Doe, Jane/Roe, Sam", "/", ["Doe, Jane", "Roe, Sam"]),
            ("dc:creator", "a; b;c", "; ", ["a", "b;c"]),
            ("local:project", "x|y", "|", ["x", "y"]),
            ("dc:title", "Sales, by region", ",", ["Sales, by region"]),
            ("dc:description", "a,b", ",", ["a,b"]),
            ("dc:rights", "a,b", ",", ["a,b"]),
        ]:
            with self.subTest(value=value, separator=separator):
                self.assertEqual(metacrud.split_values(key, value, separator), expected)

    def test_an_empty_separator_is_refused(self):
        with self.assertRaises(MetacrudError):
            metacrud.split_values("dc:subject", "a,b", "")


class ValueTests(Base):
    """The values a key is known to take."""

    def values(self, *args, **kwargs):
        return [choice.value for choice in metacrud.value_choices(*args, **kwargs)]

    def test_keys_with_a_list_of_values(self):
        units = self.values("qudt:hasUnit")
        self.assertEqual(units, [term.key() for term in metacrud.load_vocabulary("unit").terms])
        self.assertIn("quantitykind:Temperature", self.values("qudt:hasQuantityKind"))
        self.assertEqual(self.values("csvw:datatype")[:3], ["string", "integer", "decimal"])
        self.assertEqual(len(self.values("csvw:datatype")),
                         len(set(self.values("csvw:datatype"))))
        for key in ("dc:type", "dcterms:type"):
            self.assertEqual(len(self.values(key)), 12)
            self.assertIn("dcmitype:Dataset", self.values(key))

    def test_keys_that_take_any_text_have_no_list(self):
        for key in ("dc:title", "dc:creator", "local:project", "acme:code", "dc:format"):
            with self.subTest(key=key):
                self.assertEqual(metacrud.value_choices(key), [])

    def test_units_of_the_columns_quantity_kind_come_first(self):
        md = Metadata()
        md.set("qudt:hasQuantityKind", ["quantitykind:Temperature"], ("column", "air_temp"))
        of_kind = [unit.key() for unit in metacrud.load_vocabulary("unit").terms
                   if "Temperature" in unit.quantity_kinds]
        offered = self.values("qudt:hasUnit", ("column", "air_temp"), md)
        self.assertEqual(offered[:len(of_kind)], of_kind)
        choices = metacrud.value_choices("qudt:hasUnit", ("column", "air_temp"), md)
        self.assertEqual([choice.suggested for choice in choices],
                         [True] * len(of_kind) + [False] * (len(offered) - len(of_kind)))
        # A search keeps them first: a kelvin unit before the meter, for "m".
        found = [choice.value for choice in metacrud.matching_values("m", choices)]
        self.assertLess(found.index("unit:MegaK"), found.index("unit:M"))
        self.assertEqual(sorted(offered), sorted(self.values("qudt:hasUnit")))
        # Another column, and the file as a whole, have no kind to go by.
        self.assertEqual(self.values("qudt:hasUnit", ("column", "wind"), md),
                         self.values("qudt:hasUnit"))
        self.assertEqual(self.values("qudt:hasUnit", None, md), self.values("qudt:hasUnit"))

    def test_matching_values_puts_the_closest_first(self):
        units = metacrud.value_choices("qudt:hasUnit")
        for text, first in [("hPa", "unit:HectoPA"), ("m/s", "unit:M-PER-SEC"),
                            ("°C", "unit:DEG_C"), ("DEG_C", "unit:DEG_C"),
                            ("unit:deg_c", "unit:DEG_C"), ("degree celsius", "unit:DEG_C"),
                            ("fahrenheit", "unit:DEG_F")]:
            with self.subTest(text=text):
                self.assertEqual(metacrud.matching_values(text, units)[0].value, first)
        self.assertEqual(metacrud.matching_values("", units), units)
        self.assertEqual(metacrud.matching_values("  ", units), units)
        self.assertEqual(metacrud.matching_values("no-such-unit-anywhere", units), [])
        types = metacrud.value_choices("csvw:datatype")
        self.assertEqual([choice.value for choice in metacrud.matching_values("dec", types)],
                         ["decimal"])

    def test_a_choice_describes_itself(self):
        by_value = {choice.value: choice for choice in metacrud.value_choices("qudt:hasUnit")}
        celsius = by_value["unit:DEG_C"]
        self.assertEqual((celsius.name(), celsius.description()),
                         ("DEG_C", "Degree Celsius  (°C)"))
        dataset = metacrud.value_choices("dc:type")[1]
        self.assertEqual((dataset.name(), dataset.description()),
                         ("Dataset", "Data encoded in a defined structure."))
        # A data type is written without a prefix; its description says what it stands for.
        types = {choice.value: choice.description()
                 for choice in metacrud.value_choices("csvw:datatype")}
        for name, means in [("string", "xsd:string"), ("decimal", "xsd:decimal"),
                            ("dateTime", "xsd:dateTime"), ("datetime", "xsd:dateTime"),
                            ("number", "xsd:double"), ("any", "xsd:anyAtomicType"),
                            ("binary", "xsd:base64Binary"), ("json", "csvw:JSON"),
                            ("html", "rdf:HTML"), ("xml", "rdf:XMLLiteral")]:
            with self.subTest(name=name):
                self.assertEqual(types[name], means)


class CrudTests(Base):
    """Create, read, update and delete on every supported format."""

    def test_crud_every_format(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                before = metacrud.read(path)
                expected = self.fill(path)

                got = metacrud.read(path)                       # read
                self.assertEqual(got, expected)
                for key, values in TRICKY:
                    self.assertEqual(got.get(key), values, key)
                for scope, key, values in SCOPED:
                    self.assertEqual(got.get(key, scope), values)
                self.assertEqual(got.prefixes.get("ex"), "http://example.org/ns#")
                self.assertEqual(got.prefixes.get("unit"), "http://qudt.org/vocab/unit/")

                got.set("dc:title", ["Updated title"])            # update
                got.add("dc:creator", "Third Author")
                metacrud.write(path, got)
                got = metacrud.read(path)
                self.assertEqual(got.get("dc:title"), ["Updated title"])
                self.assertEqual(got.get("dc:creator"), ["Jane Doe", "Bob Roe", "Third Author"])

                self.assertEqual(got.delete("local:project"), 1)     # delete
                got.delete("qudt:hasUnit", ("column", "air_temp"))
                metacrud.write(path, got)
                got = metacrud.read(path)
                self.assertEqual(got.get("local:project"), [])
                self.assertEqual(got.get("qudt:hasUnit", ("column", "air_temp")), [])
                self.assertEqual(got.get("local:long"), ["x" * 5000])

                got.clear()                                      # delete everything
                metacrud.write(path, got)
                self.assertEqual(metacrud.read(path).entries, [])
                del before

    def test_clear_restores_original_bytes(self):
        """For formats where our slot is the only change, clearing gives back the exact original."""
        for name in ["sample.txt", "sample.csv", "sample.png", "sample.jpg",
                     "sample_exif.jpg", "sample.gif", "sample_animated.gif",
                     "sample_exif.webp", "sample_animated.webp",
                     "sample.svg", "sample_inkscape.svg", "sample.ipynb",
                     "sample.zip", "sample_comment.zip",
                     "sample.wav", "sample.avi",
                     "sample.mp3", "sample.flac", "sample_bare.flac",
                     "sample.ogg", "sample.opus", "sample_fragmented.mp4",
                     "sample.mov", "sample_padded.mov",
                     "sample.heic", "sample.avif", "sample_exif.avif",
                     "sample.json", "sample_compact.json", "sample_crlf.json",
                     "sample_empty.json", "sample.jsonld", "sample_vocab.jsonld",
                     "sample.tar", "sample_ustar.tar", "sample_pax.tar", "sample_git.tar",
                     "sample_gnutar.tar", "sample.nc", "sample_cdf5.nc",
                     "sample.parquet", "sample_bare.parquet"] + TEXT_FAMILY:
            with self.subTest(file=name):
                path = self.copy(name)
                original = sha(path)
                self.fill(path)
                self.assertNotEqual(sha(path), original)
                md = metacrud.read(path)
                md.clear()
                metacrud.write(path, md)
                self.assertEqual(sha(path), original)

    def test_write_is_idempotent(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.fill(path)
                first = sha(path)
                metacrud.write(path, metacrud.read(path))
                self.assertEqual(sha(path), first)


class PayloadIntegrityTests(Base):
    """Embedding must not change the content the file exists to carry."""

    def test_text_body_untouched(self):
        for name in ("sample.txt", "sample.csv"):
            path = self.copy(name)
            original = rb(path)
            self.fill(path)
            data = rb(path)
            self.assertTrue(data.endswith(original))
            self.assertTrue(data.startswith(b"# ---metacrud 1.0---"))

    def test_csv_line_endings_and_bom(self):
        path = os.path.join(self.dir, "bom.csv")
        body = b"\xef\xbb\xbfa,b\r\n1,2\r\n"
        wb(path, body)
        self.fill(path)
        data = rb(path)
        self.assertTrue(data.startswith(b"\xef\xbb\xbf# ---metacrud"))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertTrue(data.endswith(body[3:]))

    def test_utf16_text(self):
        path = os.path.join(self.dir, "wide.txt")
        wb(path, "\ufeffhello\r\nworld\r\n".encode("utf-16-le"))
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        text = rb(path).decode("utf-16")
        self.assertTrue(text.endswith("hello\r\nworld\r\n"))
        self.assertIn("# dc:creator = Jane Doe\r\n", text)

    def test_empty_text_file(self):
        path = os.path.join(self.dir, "empty.txt")
        wb(path, b"")
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)

    def test_png_other_chunks_untouched(self):
        path = self.copy("sample.png")
        before, _ = png_mod.parse_chunks(rb(path))
        self.fill(path)
        after, _ = png_mod.parse_chunks(rb(path))
        self.assertEqual(before, [c for c in after if c[0] != b"iTXt"])
        self.assertEqual(after[1][0], b"iTXt")

    def test_jpeg_scan_and_segments_untouched(self):
        for name in ("sample.jpg", "sample_exif.jpg"):
            path = self.copy(name)
            data0 = rb(path)
            segs0, rest0 = jpeg_mod.parse_header(data0)
            self.fill(path)
            data1 = rb(path)
            segs1, rest1 = jpeg_mod.parse_header(data1)
            self.assertEqual(data0[rest0:], data1[rest1:])
            self.assertEqual(segs0, [s for s in segs1 if jpeg_mod._xmp_of(s) is None])

    def test_pdf_original_bytes_untouched(self):
        for name in ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf"):
            path = self.copy(name)
            original = rb(path)
            self.fill(path)
            self.assertTrue(rb(path).startswith(original))

    def test_office_other_parts_untouched(self):
        ours = {"docProps/core.xml", "docProps/custom.xml", "[Content_Types].xml", "_rels/.rels"}
        for name in ("sample.docx", "sample.pptx", "sample.xlsx"):
            path = self.copy(name)
            with zipfile.ZipFile(path) as z:
                before = {n: z.read(n) for n in z.namelist()}
            self.fill(path)
            with zipfile.ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                after = {n: z.read(n) for n in z.namelist()}
            for n, payload in before.items():
                if n not in ours:
                    self.assertEqual(after[n], payload, n)
            self.assertEqual(set(after) - set(before), {"docProps/custom.xml"})

    def test_foreign_xmp_is_preserved(self):
        path = self.copy("sample_with_xmp.pdf")
        self.fill(path)
        md = metacrud.read(path)
        self.assertEqual(md.get("xmp:CreatorTool"), ["fixture"])

    def test_structured_xmp_is_preserved(self):
        packet = (
            '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
            'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:xmpMM="http://ns.adobe.com/xap/1.0/mm/" '
            'xmlns:stEvt="http://ns.adobe.com/xap/1.0/sType/ResourceEvent#" '
            'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreatorTool="Camera 1.0">'
            '<xmpMM:History><rdf:Seq><rdf:li rdf:parseType="Resource">'
            '<stEvt:action>saved</stEvt:action></rdf:li></rdf:Seq></xmpMM:History>'
            '</rdf:Description></rdf:RDF></x:xmpmeta>').encode()
        md = xmp.read_packet(packet)
        self.assertEqual(md.get("xmp:CreatorTool"), ["Camera 1.0"])
        self.assertEqual(md.opaque, ["xmpMM:History"])
        md.set("dc:title", ["Added"])
        out = xmp.update_packet(packet, md)
        self.assertIn(b"<stEvt:action>saved</stEvt:action>", out)
        again = xmp.read_packet(out)
        self.assertEqual(again.get("dc:title"), ["Added"])
        self.assertEqual(again.get("xmp:CreatorTool"), ["Camera 1.0"])
        self.assertEqual(again.opaque, ["xmpMM:History"])

    def test_office_foreign_custom_properties_preserved(self):
        if not have("docx"):
            self.skipTest("python-docx not installed")
        path = self.copy("sample.xlsx")
        if have("openpyxl"):
            import openpyxl
            from openpyxl.packaging.custom import StringProperty, IntProperty
            wb = openpyxl.load_workbook(path)
            wb.custom_doc_props.append(StringProperty(name="Department", value="R&D"))
            wb.custom_doc_props.append(IntProperty(name="Budget", value=42))
            wb.save(path)
            self.fill(path)
            wb = openpyxl.load_workbook(path)
            props = {p.name: p.value for p in wb.custom_doc_props.props}
            self.assertEqual(props["Department"], "R&D")
            self.assertEqual(props["Budget"], 42)
            self.assertEqual(sorted(metacrud.read(path).opaque), ["Budget", "Department"])


class SourceAndMarkdownTests(Base):
    """Comment blocks must leave programs runnable and documents rendering the same."""

    FIRST_LINES = {
        "sample.py": ["#!/usr/bin/env python3", "# -*- coding: utf-8 -*-"],
        "sample.sh": ["#!/bin/sh"],
        "sample_script": ["#!/bin/sh"],
        "sample.js": ["#!/usr/bin/env node"],
        "sample.pl": ["#!/usr/bin/perl"],
        "sample.php": ["<?php"],
        "sample.rkt": ["#lang racket"],
        "sample_drawer.org": [":PROPERTIES:", ":ID:       1f3c9d2e-aaaa-bbbb-cccc-0123456789ab",
                              ":CATEGORY: notes", ":END:"],
        "sample.html": ["<!DOCTYPE html>"],
        "sample_fragment.html": ["<!DOCTYPE html>"],
        "sample.xml": ['<?xml version="1.0" encoding="UTF-8"?>', "<!DOCTYPE catalog>"],
        "sample.xhtml": ['<?xml version="1.0" encoding="UTF-8"?>',
                         '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
                         '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">'],
        "sample.css": ['@charset "UTF-8";'],
    }

    def test_required_first_lines_stay_first(self):
        for name, first in self.FIRST_LINES.items():
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                lines = rb(path).decode("utf-8").splitlines()
                self.assertEqual(lines[:len(first)], first)
                self.assertIn("---metacrud 1.0---", lines[len(first)])

    def test_body_follows_block_unchanged(self):
        for name in TEXT_FAMILY:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                # An Org file takes the title and the like as lines of its own.
                self.fill(path, keep=FIELD_KEYS if name.endswith(".org") else ())
                keep = len(self.FIRST_LINES.get(name, []))
                eol = b"\r\n" if b"\r\n" in original else b"\n"
                head = eol.join(original.split(eol)[:keep]) + (eol if keep else b"")
                data = rb(path)
                self.assertTrue(data.startswith(head))
                self.assertTrue(data.endswith(eol + eol + original[len(head):]))

    def _run(self, argv, cwd):
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=120)

    def test_programs_still_run(self):
        runners = {
            "sample.py": [sys.executable, "sample.py"],
            "sample.sh": ["sh", "sample.sh"],
            "sample_script": ["sh", "sample_script"],
            "sample.js": ["node", "sample.js"],
            "sample.php": ["php", "sample.php"],
            "sample.rb": ["ruby", "sample.rb"],
            "sample.pl": ["perl", "sample.pl"],
            "Makefile": ["make", "-s"],
        }
        # Named in full, and with the ending Windows needs to run a program.
        program = os.path.join(self.dir, "prog.exe")
        compilers = {
            "sample.c": (["gcc", "sample.c", "-o", "prog.exe"], [program]),
            "sample.rs": (["rustc", "sample.rs", "-o", "prog.exe"], [program]),
            "sample.go": (None, ["go", "run", "sample.go"]),
            "Sample.java": (["javac", "Sample.java"], ["java", "-cp", ".", "Sample"]),
        }
        ran = 0
        for name, argv in runners.items():
            if not shutil.which(argv[0]):
                continue
            with self.subTest(file=name):
                path = self.copy(name)
                before = self._run(argv, self.dir)
                self.fill(path)
                after = self._run(argv, self.dir)
                self.assertEqual(before.returncode, 0, before.stderr)
                self.assertEqual((after.returncode, after.stdout), (0, before.stdout), after.stderr)
                ran += 1
        for name, (build, run) in compilers.items():
            if not shutil.which((build or run)[0]):
                continue
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                env_dir = self.dir
                if build:
                    result = self._run(build, env_dir)
                    self.assertEqual(result.returncode, 0, result.stderr)
                result = self._run(run, env_dir)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("hello from", result.stdout)
                ran += 1
        if not ran:
            self.skipTest("no interpreters or compilers available")

    def test_config_files_still_parse(self):
        path = self.copy("sample.toml")
        self.fill(path)
        try:
            import tomllib
        except ImportError:
            tomllib = None
        if tomllib:
            with open(path, "rb") as fh:
                self.assertEqual(tomllib.load(fh), {"name": "demo", "table": {"value": 3}})
        if have("yaml"):
            import yaml
            path = self.copy("sample.yaml")
            self.fill(path)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(yaml.safe_load(fh), {"name": "demo", "items": ["one", "two"]})
            path = self.copy("sample.md")
            self.fill(path)
            text = rb(path).decode("utf-8")
            front = text.split("---\n")[1]
            self.assertEqual(yaml.safe_load(front), {
                "title": TRICKY[0][1][0], "tags": TRICKY[2][1], "author": TRICKY[1][1],
                "description": TRICKY[3][1][0]})

    def test_markdown_renders_the_same(self):
        if not have("markdown_it"):
            self.skipTest("markdown-it-py not installed")
        import re
        from markdown_it import MarkdownIt
        render = MarkdownIt("commonmark").render
        for name in ("sample_plain.md",):
            path = self.copy(name)
            before = render(rb(path).decode("utf-8"))
            self.fill(path)
            after = render(rb(path).decode("utf-8"))
            comments = re.findall(r"<!--.*?-->", after, flags=re.S)
            self.assertEqual(len(comments), 1)
            self.assertEqual(after.replace(comments[0], "").strip(), before.strip())

    def test_restructuredtext_block_is_one_comment(self):
        """A marker line and the indented lines under it, closed by a blank line."""
        path = self.copy("sample.rst")
        self.fill(path, keep=FIELD_KEYS)
        lines = rb(path).decode("utf-8").split("\n")
        end = lines.index("   ---end---")
        self.assertEqual(lines[0], ".. ---metacrud 1.0---")
        self.assertTrue(all(line.startswith("   ") and line.strip() for line in lines[1:end]))
        self.assertEqual(lines[end + 1:end + 3], ["", "Sample document"])
        self.assertEqual(metacrud.handler_for(path).name, "rst")
        self.assertEqual(metacrud.handler_for(self.copy("sample.rst", "other.rest")).name, "rst")

    def test_restructuredtext_block_cut_short_is_refused(self):
        path = self.copy("sample.rst")
        self.fill(path)
        content = rb(path).replace(b"   ---end---\n", b"")
        wb(path, content)
        with self.assertRaises(MetacrudError):
            metacrud.read(path)
        self.assertNotEqual(self.run_cli("set", path, "dc:title=x")[0], 0)
        self.assertEqual(rb(path), content)

    def test_restructuredtext_renders_the_same(self):
        if not have("docutils"):
            self.skipTest("docutils not installed")
        from docutils.core import publish_parts
        strict = {"report_level": 1, "halt_level": 2}
        path = self.copy("sample.rst")
        with warnings.catch_warnings():
            # "writer_name" is the one spelling every docutils release so far takes.
            warnings.simplefilter("ignore", PendingDeprecationWarning)
            before = publish_parts(rb(path).decode("utf-8"), writer_name="html5",
                                   settings_overrides=strict)
            self.fill(path, keep=FIELD_KEYS)
            after = publish_parts(rb(path).decode("utf-8"), writer_name="html5",
                                  settings_overrides=strict)
        self.assertEqual(after["title"], before["title"])
        # docutils passes a comment on as an HTML comment; ours is one more of those.
        comments = re.findall(r"<!--.*?-->\n?", after["html_body"], flags=re.S)
        self.assertEqual(len(comments), 2)
        self.assertIn("metacrud 1.0", comments[0])
        self.assertEqual(after["html_body"].replace(comments[0], ""), before["html_body"])

    def test_asciidoc_renders_the_same(self):
        if not shutil.which("asciidoctor"):
            self.skipTest("asciidoctor not installed")
        path = self.copy("sample.adoc")
        # By its path: on Windows it is a script, and a bare name starts only an .exe.
        asciidoctor = shutil.which("asciidoctor")
        before = self._run([asciidoctor, "-o", "-", path], self.dir)
        self.fill(path, keep=FIELD_KEYS)
        after = self._run([asciidoctor, "-o", "-", path], self.dir)
        self.assertEqual((before.returncode, after.returncode, after.stderr), (0, 0, ""))
        stamp = re.compile(r"Last updated .*")
        self.assertEqual(stamp.sub("", after.stdout), stamp.sub("", before.stdout))
        self.assertIn("<title>Sample document</title>", after.stdout)
        self.assertNotIn("metacrud", after.stdout)

    # Prints the page React makes of an MDX file, with the MDX compiler and
    # React from the folder of Node packages given.
    MDX_PAGE = """\
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [modules, file] = process.argv.slice(2);
const require = createRequire(join(modules, "..", "page.js"));
const { evaluate } = await import(pathToFileURL(require.resolve("@mdx-js/mdx")).href);
const { default: Content } = await evaluate(readFileSync(file, "utf8"), {
  ...require("react/jsx-runtime"), baseUrl: pathToFileURL(file).href });
const { renderToStaticMarkup } = require("react-dom/server");
process.stdout.write(renderToStaticMarkup(require("react").createElement(Content)));
"""

    def node_packages(self, *names):
        """The folder npm installs packages into for everyone, if all the
        packages named are there; otherwise None."""
        npm, node = shutil.which("npm"), shutil.which("node")
        if not npm or not node:
            return None
        result = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, timeout=120)
        folder = result.stdout.strip()
        if result.returncode or not all(os.path.isdir(os.path.join(folder, *name.split("/")))
                                        for name in names):
            return None
        return folder

    def test_mdx_renders_the_same(self):
        """The MDX compiler and React make the same page of the file before
        and after it is filled, but for white space between elements."""
        modules = self.node_packages("@mdx-js/mdx", "react", "react-dom")
        if modules is None:
            self.skipTest("the MDX compiler and React are not installed for Node")
        script = os.path.join(self.dir, "page.mjs")
        wb(script, self.MDX_PAGE.encode("utf-8"))
        path = self.copy("sample.mdx")
        page = [shutil.which("node"), script, modules, path]
        before = self._run(page, self.dir)
        self.fill(path, keep=FIELD_KEYS)
        after = self._run(page, self.dir)
        self.assertEqual((before.returncode, after.returncode, after.stderr), (0, 0, ""))
        between = re.compile(r">\s+<")
        self.assertEqual(between.sub("><", after.stdout), between.sub("><", before.stdout))
        self.assertIn("<h1>Heading</h1>", after.stdout)
        self.assertIn("2027", after.stdout)
        self.assertNotIn("metacrud", after.stdout)

    def test_mdx_block_is_a_comment_in_braces_that_a_value_cannot_close(self):
        path = self.copy("sample.mdx")
        md = metacrud.read(path)
        md.set("local:note", ["a */ b */} c {/* d } e"])
        metacrud.write(path, md)
        lines = rb(path).decode("utf-8").split("\n")
        self.assertEqual(lines[3], "{/* ---metacrud 1.0---")
        end = lines.index("---end--- */}")
        self.assertFalse([line for line in lines[4:end] if "*/" in line])
        self.assertEqual(metacrud.read(path).get("local:note"), ["a */ b */} c {/* d } e"])
        self.assertEqual(metacrud.handler_for(path).name, "mdx")

    def test_asciidoc_and_org_use_their_comment_lines(self):
        for name, marker in (("sample.adoc", "// "), ("sample.org", "# ")):
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                lines = rb(path).decode("utf-8").split("\n")
                end = lines.index(marker + "---end---")
                self.assertEqual(lines[0], marker + "---metacrud 1.0---")
                self.assertTrue(all(line.startswith(marker) for line in lines[1:end]))
                self.assertEqual(lines[end + 1], "")

    def test_org_drawer_under_comments_stays_above_the_block(self):
        """Org allows comment lines, and nothing else, above the drawer of a whole file."""
        drawer = b"# a note\n#\n:properties:\n:ID: abc\n:end:\n"
        path = os.path.join(self.dir, "commented.org")
        wb(path, drawer + b"#+OPTIONS: toc:nil\n")
        self.fill(path)
        self.assertTrue(rb(path).startswith(drawer + b"# ---metacrud 1.0---\n"))
        self.run_cli("clear", path)
        self.assertEqual(rb(path), drawer + b"#+OPTIONS: toc:nil\n")
        for label, content in (("not closed", b":PROPERTIES:\n:ID: abc\n* Heading\n"),
                               ("under a heading", b"* Heading\n:PROPERTIES:\n:ID: abc\n:END:\n"),
                               ("under an empty line", b"\n:PROPERTIES:\n:ID: abc\n:END:\n")):
            with self.subTest(label):
                wb(path, content)
                self.fill(path)
                self.assertTrue(rb(path).startswith(b"# ---metacrud 1.0---\n"))

    ORG_REPORT = """
(require 'org)
(require 'ox-html)
(setq org-export-with-toc nil org-html-postamble nil)
(with-current-buffer (find-file-noselect (car command-line-args-left))
  (princ (format "%S %S %S\n" (org-entry-get (point-min) "ID")
                 (org-entry-get (point-min) "CATEGORY")
                 (org-collect-keywords '("TITLE" "AUTHOR"))))
  (princ (org-export-as 'html nil nil t)))
"""

    def test_org_reads_and_exports_the_same_in_emacs(self):
        if not shutil.which("emacs"):
            self.skipTest("Emacs not installed")
        script = os.path.join(self.dir, "report.el")
        wb(script, self.ORG_REPORT.encode("utf-8"))
        generated = re.compile(r"org[0-9a-f]{7}")
        for name in ("sample.org", "sample_drawer.org"):
            with self.subTest(file=name):
                path = self.copy(name, "note.org")
                before = self._run(["emacs", "--batch", "-Q", "-l", script, path], self.dir)
                self.fill(path, keep=FIELD_KEYS)
                after = self._run(["emacs", "--batch", "-Q", "-l", script, path], self.dir)
                self.assertEqual((before.returncode, after.returncode), (0, 0), after.stderr)
                self.assertEqual(generated.sub("", after.stdout), generated.sub("", before.stdout))
                self.assertNotIn("metacrud", after.stdout)
                self.assertIn("Heading", after.stdout)
        self.assertIn('"1f3c9d2e-aaaa-bbbb-cccc-0123456789ab" "notes"', after.stdout)

    def test_script_without_extension_detected_by_shebang(self):
        path = self.copy("sample_script")
        self.assertEqual(metacrud.handler_for(path).name, "code-hash")
        self.assertEqual(metacrud.handler_for(self.copy("Makefile")).name, "code-hash")

    def test_php_without_opening_tag_is_refused(self):
        path = os.path.join(self.dir, "page.php")
        wb(path, b"<html><?php echo 1; ?></html>\n")
        self.assertEqual(metacrud.read(path).entries, [])
        with self.assertRaises(MetacrudError):
            self.fill(path)
        self.assertEqual(rb(path), b"<html><?php echo 1; ?></html>\n")

    def test_block_found_after_lines_are_added_above_it(self):
        path = self.copy("sample.c")
        expected = self.fill(path)
        wb(path, b"/* license header added later */\n// another line\n" + rb(path))
        self.assertEqual(metacrud.read(path), expected)
        md = metacrud.read(path)
        md.set("dc:title", ["Moved"])
        metacrud.write(path, md)
        data = rb(path)
        self.assertTrue(data.startswith(b"/* license header added later */\n// another line\n// ---metacrud"))
        self.assertEqual(data.count(b"---metacrud 1.0---"), 1)

    def test_batch_block_never_echoes(self):
        path = self.copy("sample.bat")
        self.fill(path)
        block = rb(path).split(b"\r\n\r\n")[0].split(b"\r\n")
        self.assertTrue(all(line.startswith(b"@REM ") for line in block))


class LegacyNameTests(Base):
    """Files tagged before the rename (tool name "filemeta", prefix "fm") must keep working."""

    OLD = ("file" + "meta").encode()
    FILES = ["legacy_sample.csv", "legacy_sample.md", "legacy_sample.py", "legacy_sample.png",
             "legacy_sample.jpg", "legacy_sample.pdf", "legacy_sample.docx"]

    def test_old_files_read_with_new_keys(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertIn(self.OLD, rb(path) if not name.endswith(".docx") else
                              zipfile.ZipFile(path).read("docProps/custom.xml"))
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["Legacy title"])
                self.assertEqual(md.get("local:project"), ["Apollo"])
                self.assertEqual(md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])
                self.assertEqual(md.get("local:note", ("column", "air_temp")),
                                 ["scoped default-namespace key"])
                self.assertFalse([e for e in md.entries if e.key.startswith("fm" + ":")])
                self.assertNotIn("fm", md.prefixes)
                self.assertEqual(md.prefixes["local"], "urn:metacrud:local/")

    def test_old_files_are_upgraded_on_save(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("local:project", ["Artemis"])
                metacrud.write(path, md)
                again = metacrud.read(path)
                self.assertEqual(again, md)
                self.assertEqual(again.get("local:project"), ["Artemis"])
                if name.endswith(".docx"):
                    with zipfile.ZipFile(path) as z:
                        stored = z.read("docProps/custom.xml")
                else:
                    # In a PDF too: the update the old version appended is dropped.
                    stored = rb(path)
                stored = stored.replace(b"written by " + self.OLD, b"")   # a value, not a marker
                self.assertNotIn(self.OLD, stored)
                self.assertIn(b"metacrud", stored)


def stored_text(path):
    """Everything a file holds: its bytes, and for a package those of its members."""
    data = rb(path)
    if path.endswith(".zip") or not zipfile.is_zipfile(path):
        return data
    with zipfile.ZipFile(path) as package:
        return b"".join(package.read(name) for name in package.namelist())


class FormerBareKeyTests(Base):
    """A key typed without a prefix used to be stored in the tool's own
    namespace, under the name the tool had then.  Such files, written by
    an earlier build, must keep working."""

    OLD, NEW = ("im" + "print").encode() + b":project", b"local:project"
    FILES = ["former_sample.csv", "former_sample.md", "former_sample.py", "former_sample.xml",
             "former_sample.png", "former_sample.jpg", "former_sample.pdf", "former_sample.mp3",
             "former_sample.flac", "former_sample.zip", "former_sample.docx",
             "former_sample.odt", "former_sample.ipynb", "former_sample.epub"]
    SCOPED = ["former_sample.csv", "former_sample.png", "former_sample.docx",
              "former_sample.epub"]

    def test_old_files_read_with_the_key_under_local(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertIn(self.OLD, stored_text(path))
                md = metacrud.read(path)
                self.assertEqual(md.get("local:project"), ["Apollo"])
                self.assertEqual(md.prefixes["local"], "urn:metacrud:local/")
                self.assertNotIn("metacrud", md.prefixes)
                self.assertFalse([e.key for e in md.entries if e.key.startswith("metacrud:")])

    def test_old_scoped_keys_read_under_local(self):
        for name in self.SCOPED:
            with self.subTest(file=name):
                md = metacrud.read(self.copy(name))
                self.assertEqual(md.get("local:note", ("column", "air_temp")), ["checked"])

    def test_old_files_are_brought_up_to_date_on_save(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("dc:source", ["the archive"])
                metacrud.write(path, md)
                again = metacrud.read(path)
                self.assertEqual(again, md)
                self.assertEqual(again.get("local:project"), ["Apollo"])
                stored = stored_text(path)
                self.assertNotIn(self.OLD, stored)
                self.assertIn(self.NEW, stored)

    def test_the_old_spelling_of_a_key_means_the_same_key(self):
        path = self.copy("former_sample.csv")
        self.assertEqual(self.run_cli("get", path, "metacrud:project"), (0, "Apollo\n", ""))
        self.assertEqual(self.run_cli("set", path, "metacrud:project=Artemis"), (0, "", ""))
        md = metacrud.read(path)
        self.assertEqual(md.get("local:project"), ["Artemis"])
        self.assertEqual(md.get("metacrud:project"), ["Artemis"])
        self.assertEqual(md.delete("metacrud:project"), 1)
        self.assertEqual(md.get("local:project"), [])

    def test_an_object_holding_the_old_spelling_is_written_in_the_new(self):
        path = self.copy("sample.csv")
        md = Metadata()
        md.entries.append(metacrud.Entry(None, "metacrud:project", "Apollo"))
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path).get("local:project"), ["Apollo"])
        self.assertNotIn(self.OLD, rb(path))

    def test_metacruds_own_terms_stay_where_they_are(self):
        for term in ("scoped", "prefixes", "part", "partType", "partName"):
            with self.subTest(term=term):
                md = Metadata()
                md.set("metacrud:" + term, ["x"])
                self.assertEqual([e.key for e in md.migrate_legacy().entries],
                                 ["metacrud:" + term])
        path = self.copy("sample.png")
        md = metacrud.read(path)
        md.set("local:reviewed", ["yes"], ("page", "2"))
        metacrud.write(path, md)
        self.assertIn(b'xmlns:metacrud="urn:metacrud:1.0/"', rb(path))
        self.assertIn(b"<metacrud:scoped>", rb(path))
        metacrud.write(path, md, xmp_form="rdf", keep_form=False)
        self.assertIn(b"<metacrud:partType>page</metacrud:partType>", rb(path))

    def test_a_file_that_gives_either_prefix_a_namespace_of_its_own_is_left_alone(self):
        for prefix in ("metacrud", "local"):
            with self.subTest(prefix=prefix):
                md = Metadata()
                md.declare_prefix(prefix, "http://example.org/theirs#")
                md.set("metacrud:mark", ["theirs"])
                self.assertEqual([e.key for e in md.migrate_legacy().entries], ["metacrud:mark"])
                self.assertEqual(md.prefixes[prefix], "http://example.org/theirs#")


class FormerToolNameTests(Base):
    """Files written while the tool had its former name hold that name: in
    the marker of a block, in its namespaces, in the names of a member, a
    comment, a record and a property.  Such files, written by the last
    build under that name, are read as they were and are written in the
    current form."""

    FORMER = "im" + "print"
    ENTRIES = [
        (None, "dc:title", "Harbor survey"),
        (None, "local:project", "reef"),
        (None, "ex:station", "K7"),
        (("column", "air_temp"), "qudt:hasUnit", "unit:DEG_C"),
        (("column", "air_temp"), "ex:probe", "P2"),
    ]
    FILES = ["renamed_sample.csv", "renamed_sample.py", "renamed_sample.xml",
             "renamed_sample.json", "renamed_plain.json", "renamed_sample.ipynb",
             "renamed_sample.flac", "renamed_sample.tar", "renamed_sample.zip",
             "renamed_sample.png", "renamed_rdf.png", "renamed_sample.pdf",
             "renamed_sample.epub", "renamed_epub2.epub", "renamed_sample.docx",
             "renamed_sample.odt", "renamed_sample.doc", "renamed_sample.nc",
             "renamed_sample.parquet"]
    # HDF5 keeps the bytes of an attribute that was replaced, so these are
    # looked at through h5py.
    HDF5 = ["renamed_sample.h5", "renamed_nc4.nc"]

    def marks(self):
        """What only a file in the former form holds."""
        name = self.FORMER.encode("ascii")
        return [b"urn:" + name + b":", name + b":prefixes", name + b":scoped",
                name + b":part", b"---" + name + b" ", b"<?" + name + b" ",
                name.upper() + b"=", name.upper() + b".block", b'"' + name + b'": {\n']

    def marked(self, path):
        """The marks of the former form a file holds."""
        stored = stored_text(path)
        return [mark for mark in self.marks() if mark in stored]

    def holds(self, md):
        for scope, key, value in self.ENTRIES:
            with self.subTest(key=metacrud.format_key(scope, key)):
                self.assertEqual(md.get(key, scope), [value])
        prefixes = md.used_prefixes()
        self.assertEqual(prefixes["local"], "urn:metacrud:local/")
        self.assertEqual(prefixes["ex"], "http://example.org/ns#")
        self.assertNotIn(self.FORMER, prefixes)
        self.assertFalse([entry.key for entry in md.entries
                          if entry.key.startswith(self.FORMER + ":")])

    def test_files_in_the_former_form_are_read(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = sha(path)
                self.assertTrue(self.marked(path))
                self.holds(metacrud.read(path))
                self.assertEqual(sha(path), before)

    def test_a_write_leaves_nothing_of_the_former_form(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                metacrud.write(path, md)
                self.assertEqual(self.marked(path), [])
                self.assertEqual(metacrud.read(path), md)
                self.holds(metacrud.read(path))
                written = rb(path)
                metacrud.write(path, metacrud.read(path))
                self.assertEqual(rb(path), written)

    def test_the_command_line_changes_such_a_file(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                # A NetCDF file says on stderr that its data was moved.
                self.assertEqual(self.run_cli("set", path, "project=shoal")[:2], (0, ""))
                self.assertEqual(self.run_cli("get", path, "project"), (0, "shoal\n", ""))
                self.assertEqual(self.marked(path), [])

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_hdf5_files_in_the_former_form(self):
        import h5py
        for name in self.HDF5:
            with self.subTest(file=name):
                path = self.copy(name)
                with h5py.File(path, "r") as file:
                    self.assertIn(self.FORMER + ":prefixes", file.attrs)
                md = metacrud.read(path)
                self.holds(md)
                metacrud.write(path, md)
                with h5py.File(path, "r") as file:
                    names = sorted(file.attrs)
                    listed = file.attrs["metacrud:prefixes"]
                self.assertEqual([name for name in names if self.FORMER in name], [])
                self.assertNotIn(self.FORMER, listed)
                self.assertEqual(metacrud.read(path), md)

    def test_parts_described_in_the_rdf_form_are_read(self):
        path = self.copy("renamed_parts.png")
        self.assertIn(("<%s:partType>layer</%s:partType>" % (self.FORMER, self.FORMER)
                       ).encode("ascii"), rb(path))
        md = metacrud.read(path)
        self.assertEqual(md.form, "rdf")
        self.assertEqual(md.get("ex:note", ("layer", "depth")), ["sounding"])
        self.assertEqual(md.get("local:project", ("layer", "depth")), ["reef"])
        self.assertEqual(md.get("local:project"), ["reef"])
        metacrud.write(path, md)
        self.assertEqual(self.marked(path), [])
        self.assertIn(b"<metacrud:partType>layer</metacrud:partType>", rb(path))
        self.assertEqual(metacrud.read(path), md)

    def test_each_form_is_kept(self):
        for name, form in [("renamed_sample.json", "json-ld"), ("renamed_plain.json", "plain"),
                           ("renamed_sample.png", "plain"), ("renamed_rdf.png", "rdf")]:
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(metacrud.read(path).form, form)
                metacrud.write(path, metacrud.read(path))
                self.assertEqual(metacrud.read(path).form, form)

    def test_a_json_member_is_renamed_where_it_is(self):
        for name in ("renamed_sample.json", "renamed_plain.json"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = list(json.loads(rb(path).decode("utf-8")))
                self.assertIn(self.FORMER, before)
                metacrud.write(path, metacrud.read(path))
                after = list(json.loads(rb(path).decode("utf-8")))
                self.assertEqual(after, ["metacrud" if member == self.FORMER else member
                                         for member in before])
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path), rb(os.path.join(FIXTURES, "sample.json")))

    def test_a_notebook_member_is_renamed(self):
        path = self.copy("renamed_sample.ipynb")
        self.assertIn(self.FORMER, json.loads(rb(path).decode("utf-8"))["metadata"])
        metacrud.write(path, metacrud.read(path))
        metadata = json.loads(rb(path).decode("utf-8"))["metadata"]
        self.assertIn("metacrud", metadata)
        self.assertNotIn(self.FORMER, metadata)

    def test_a_json_file_with_both_members_is_refused(self):
        path = self.copy("renamed_sample.json")
        text = rb(path).decode("utf-8")
        both = text[:text.rindex("}")].rstrip() + ',\n  "metacrud": {"entries": {}, ' \
            '"prefixes": {}}\n}\n'
        wb(path, both.encode("utf-8"))
        for action in (metacrud.read, self.fill):
            with self.assertRaises(MetacrudError) as caught:
                action(path)
            self.assertEqual(str(caught.exception),
                             self.refusal(path, "JSON has more than one metacrud member"))
        self.assertEqual(rb(path), both.encode("utf-8"))

    def test_a_cleared_file_is_the_original(self):
        for name, original in [("renamed_sample.csv", "sample.csv"),
                               ("renamed_sample.py", "sample.py"),
                               ("renamed_sample.xml", "sample.xml"),
                               ("renamed_sample.tar", "sample.tar"),
                               ("renamed_sample.zip", "sample.zip"),
                               ("renamed_sample.png", "sample.png"),
                               ("renamed_sample.flac", "sample.flac")]:
            with self.subTest(file=name):
                path = self.copy(name)
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path), rb(os.path.join(FIXTURES, original)))

    def test_other_readers_find_the_new_names(self):
        path = self.copy("renamed_sample.tar")
        metacrud.write(path, metacrud.read(path))
        with tarfile.open(path, mode="r:") as archive:
            self.assertIn("METACRUD.block", archive.pax_headers)
            self.assertNotIn(self.FORMER.upper() + ".block", archive.pax_headers)
        path = self.copy("renamed_sample.zip")
        metacrud.write(path, metacrud.read(path))
        with zipfile.ZipFile(path) as archive:
            self.assertTrue(archive.comment.startswith(b"---metacrud 1.0---\n"))
            self.assertIsNone(archive.testzip())
        path = self.copy("renamed_sample.xml")
        metacrud.write(path, metacrud.read(path))
        seen = []
        parser = expat.ParserCreate()
        parser.ProcessingInstructionHandler = lambda target, data: seen.append(target)
        parser.Parse(rb(path), True)
        self.assertIn("metacrud", seen)
        self.assertNotIn(self.FORMER, seen)


class SafetyTests(Base):
    def test_encrypted_pdf_refused_and_unchanged(self):
        path = self.copy("sample_encrypted.pdf")
        before = sha(path)
        with self.assertRaises(MetacrudError):
            md = Metadata()
            md.set("dc:title", ["x"])
            metacrud.write(path, md)
        self.assertEqual(sha(path), before)

    def test_wrong_extension_detected_by_content(self):
        path = self.copy("sample.png", "actually_png.txt")
        self.assertEqual(metacrud.handler_for(path).name, "png")
        fake = os.path.join(self.dir, "fake.png")
        wb(fake, b"not an image")
        with self.assertRaises(MetacrudError):
            metacrud.handler_for(fake)

    def test_unsupported_format(self):
        path = os.path.join(self.dir, "thing.xyz")
        wb(path, b"\x00\x01\x02")
        with self.assertRaises(MetacrudError):
            metacrud.read(path)

    def test_truncated_files_refused(self):
        for name in ("sample.png", "sample.jpg", "sample.gif", "sample.webp", "sample.tif",
                     "sample.docx", "sample.odt", "sample.zip", "sample.wav", "sample.avi",
                     "sample.flac", "sample.ogg", "sample.mp4"):
            path = self.copy(name)
            data = rb(path)
            # A JPEG or TIFF cut inside its image data still has an intact header or
            # directory, which is all we touch, so cut those inside that instead.
            wb(path, data[:100] if name.endswith((".jpg", ".tif")) else data[:len(data) // 2])
            with self.assertRaises(MetacrudError):
                self.fill(path)

    def test_jpeg_has_no_size_limit(self):
        path = self.copy("sample.jpg")
        md = Metadata()
        md.set("local:big", ["y" * 70000])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)

    def test_many_pdf_updates_stay_readable(self):
        for name in ("sample.pdf", "sample_xrefstream.pdf"):
            path = self.copy(name)
            for i in range(12):
                md = metacrud.read(path)
                md.set("local:counter", [str(i)])
                md.set("dc:title", ["Revision %d" % i])
                metacrud.write(path, md)
            md = metacrud.read(path)
            self.assertEqual(md.get("local:counter"), ["11"])
            self.assertEqual(md.get("dc:title"), ["Revision 11"])

    def test_backup_option(self):
        path = self.copy("sample.png")
        before = sha(path)
        md = Metadata()
        md.set("dc:title", ["x"])
        metacrud.write(path, md, backup=True)
        self.assertEqual(sha(path + ".bak"), before)


class PdfCompactTests(Base):
    """A PDF is changed by appending an update. A write drops the updates at
    the end of the file that changed nothing but metadata, and leaves every
    other update, and all before it, byte for byte."""

    PDFS = ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf")
    # Each command that writes, as typed after the file to change.
    WRITING = (
        ("set", ["local:n=1"]),
        ("add", ["local:seed=again"]),
        ("delete", ["local:seed"]),
        ("clear", []),
        ("prefix", ["ex=http://example.org/ns#"]),
        ("apply", ["--template", "TEMPLATE", "--no-default"]),
    )

    def edit(self, path, value, compact=True):
        """Give the file one more metadata change."""
        md = metacrud.read(path)
        md.set("local:seed", [value])
        md.set("dc:title", ["Title " + value])
        metacrud.write(path, md, compact=compact)

    def grown(self, name, edits=3):
        """A copy of a sample that was changed several times with nothing dropped."""
        path = self.copy(name)
        for number in range(edits):
            self.edit(path, "%02d" % number, compact=False)
        return path

    @staticmethod
    def updates(path):
        """How many times the file was written: the original, then each update in it."""
        return rb(path).count(b"startxref")

    @staticmethod
    def with_update(data, objects, trailer_extra=b""):
        """data followed by a hand-written update that defines these objects,
        as other software would append one."""
        doc = pdf_mod.Document(data)
        out, offsets = bytearray(data), {}
        for number, body in objects.items():
            offsets[number] = len(out)
            out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
        table = len(out)
        out += b"xref\n"
        for number in sorted(offsets):
            out += b"%d 1\n%010d 00000 n \n" % (number, offsets[number])
        size = max(doc.trailer["Size"], max(offsets) + 1)
        out += b"trailer\n<</Size %d/Root %s" % (size, doc.trailer.raw["Root"])
        for key in ("Info", "ID"):
            if key in doc.trailer.raw and key.encode() not in trailer_extra:
                out += b"/%s %s" % (key.encode(), doc.trailer.raw[key])
        out += b"/Prev %d%s>>\nstartxref\n%d\n%%%%EOF\n" % (doc.startxref, trailer_extra, table)
        return bytes(out)

    @staticmethod
    def metadata_object(data, packet):
        """The file's metadata stream holding another packet: its number and body."""
        _, number, _ = pdf_mod.Document(data).metadata_stream()
        return number, (b"<</Type/Metadata/Subtype/XML/Length %d>>\nstream\n%s\nendstream"
                        % (len(packet), packet))

    def use_config(self, text):
        """Have the commands and the window read a configuration file with this text."""
        named = os.path.join(self.dir, "metacrud.conf")
        with open(named, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        patch = mock.patch.dict(os.environ, {"METACRUD_CONFIG": named})
        patch.start()
        self.addCleanup(patch.stop)
        return named

    def test_a_pdf_does_not_grow_with_edits(self):
        for name in self.PDFS:
            with self.subTest(file=name):
                path = self.copy(name)
                self.edit(path, "00")
                once = os.path.getsize(path)
                for number in range(1, 12):
                    self.edit(path, "%02d" % number)
                self.assertEqual(os.path.getsize(path), once)
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 1)
                self.assertTrue(rb(path).startswith(rb(os.path.join(FIXTURES, name))))
                self.assertEqual(metacrud.read(path).get("local:seed"), ["11"])

    def test_without_compacting_every_edit_stays_in_the_file(self):
        for name in self.PDFS:
            with self.subTest(file=name):
                path = self.grown(name, edits=12)
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 12)
                self.assertIn(b"Title 03", rb(path))
                self.assertEqual(metacrud.read(path).get("local:seed"), ["11"])

    def test_a_deleted_value_is_gone_from_the_file(self):
        for compact, found in ((True, False), (False, True)):
            with self.subTest(compact=compact):
                path = self.copy("sample.pdf")
                md = metacrud.read(path)
                md.set("local:secret", ["XYZZY-4711"])
                metacrud.write(path, md, compact=compact)
                md.delete("local:secret")
                metacrud.write(path, md, compact=compact)
                self.assertEqual(b"XYZZY-4711" in rb(path), found)
                self.assertEqual(metacrud.read(path).get("local:secret"), [])

    def test_compact_shrinks_a_grown_file_and_keeps_its_metadata(self):
        for name in self.PDFS:
            with self.subTest(file=name):
                original = rb(os.path.join(FIXTURES, name))
                path = self.grown(name, edits=12)
                grown, before = os.path.getsize(path), metacrud.read(path)
                self.assertTrue(metacrud.compact(path))
                self.assertEqual(metacrud.read(path), before)
                self.assertTrue(rb(path).startswith(original))
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 1)
                self.assertLess(os.path.getsize(path), grown // 3)
                once = sha(path)
                self.assertFalse(metacrud.compact(path))
                self.assertEqual(sha(path), once)

    def test_compact_gives_the_file_a_compacting_write_gives(self):
        for name in self.PDFS:
            with self.subTest(file=name):
                grown = self.grown(name)
                metacrud.compact(grown)
                written = self.copy(name, "written.pdf")
                self.edit(written, "02")
                self.assertEqual(rb(grown), rb(written))

    def test_compact_leaves_other_files_alone(self):
        for name in ("sample.pdf", "legacy_sample.pdf", "sample.png", "sample.docx", "sample.csv"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = sha(path)
                self.assertFalse(metacrud.compact(path))
                self.assertEqual(sha(path), before)

    def test_clearing_gives_back_a_pdf_that_had_no_metadata(self):
        catalog = b"1 0 obj\n<</Type/Catalog/Pages 2 0 R>>\nendobj\n"
        pages = b"2 0 obj\n<</Type/Pages/Kids[]/Count 0>>\nendobj\n"
        head = b"%PDF-1.4\n"
        original = (head + catalog + pages
                    + b"xref\n0 3\n0000000000 65535 f \n%010d 00000 n \n%010d 00000 n \n"
                    % (len(head), len(head + catalog))
                    + b"trailer\n<</Size 3/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n"
                    % len(head + catalog + pages))
        path = os.path.join(self.dir, "bare.pdf")
        wb(path, original)
        self.assertEqual(metacrud.read(path), Metadata())
        self.edit(path, "00")
        self.edit(path, "01")
        self.assertGreater(os.path.getsize(path), len(original))
        md = metacrud.read(path)
        md.clear()
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)

    def test_an_update_that_changed_more_than_metadata_is_kept(self):
        fixture = rb(os.path.join(FIXTURES, "sample.pdf"))
        doc = pdf_mod.Document(fixture)
        catalog, catalog_number, _ = doc.catalog()
        spare = doc.trailer["Size"] + 5
        cases = {
            "a new object": ({spare: b"<</Type/Annot/Subtype/Text>>"}, b""),
            "a signature": ({spare: b"<</Type/Sig/Filter/Adobe.PPKLite/ByteRange[0 10 20 30]"
                                    b"/Contents<00>>>",
                             catalog_number: pdf_mod._dict_with(
                                 catalog, {"AcroForm": b"<</SigFlags 3/Fields[]>>"})}, b""),
            "a trailer entry": ({}, b"/Extra 1"),
            "another file identifier": ({}, b"/ID[<00><11>]"),
        }
        for label, (objects, trailer_extra) in cases.items():
            with self.subTest(update=label):
                path = self.copy("sample.pdf")
                self.edit(path, "00", compact=False)
                data = rb(path)
                changed = dict(objects)
                if not changed:
                    number, body = self.metadata_object(data, pdf_mod.Document(data).metadata_stream()[0])
                    changed[number] = body
                kept = self.with_update(data, changed, trailer_extra)
                wb(path, kept)
                for value in ("01", "02", "03"):
                    self.edit(path, value)
                self.assertTrue(rb(path).startswith(kept))
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, "sample.pdf")) + 3)
                self.assertEqual(metacrud.read(path).get("local:seed"), ["03"])
                self.assertFalse(metacrud.compact(path))

    def test_an_update_that_frees_an_object_is_kept(self):
        path = self.copy("sample.pdf")
        self.edit(path, "00", compact=False)
        data = rb(path)
        doc = pdf_mod.Document(data)
        table = len(data)
        kept = data + (b"xref\n1 1\n0000000000 00001 f \ntrailer\n<</Size %d/Root %s/Info %s/Prev %d>>\n"
                       b"startxref\n%d\n%%%%EOF\n"
                       % (doc.trailer["Size"], doc.trailer.raw["Root"], doc.trailer.raw["Info"],
                          doc.startxref, table))
        wb(path, kept)
        self.edit(path, "01")
        self.edit(path, "02")
        self.assertTrue(rb(path).startswith(kept))
        self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, "sample.pdf")) + 3)

    def test_other_software_s_metadata_update_is_dropped_and_its_metadata_kept(self):
        fixture = rb(os.path.join(FIXTURES, "sample_with_xmp.pdf"))
        packet = pdf_mod.Document(fixture).metadata_stream()[0]
        theirs = packet.replace(b">fixture<", b">another program<")
        self.assertNotEqual(theirs, packet)
        path = self.copy("sample_with_xmp.pdf")
        number, body = self.metadata_object(fixture, theirs)
        wb(path, self.with_update(fixture, {number: body}))
        before = metacrud.read(path)
        self.edit(path, "00")
        self.assertTrue(rb(path).startswith(fixture))
        self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, "sample_with_xmp.pdf")) + 1)
        stored = pdf_mod.Document(rb(path)).metadata_stream()[0]
        self.assertIn(b">another program<", stored)
        self.assertEqual(metacrud.read(path).get("dc:creator"), before.get("dc:creator"))

    def test_other_software_s_metadata_update_survives_compact_unchanged(self):
        fixture = rb(os.path.join(FIXTURES, "sample_with_xmp.pdf"))
        theirs = pdf_mod.Document(fixture).metadata_stream()[0].replace(b">fixture<", b">another<")
        path = self.copy("sample_with_xmp.pdf")
        number, body = self.metadata_object(fixture, theirs)
        data = self.with_update(fixture, {number: body})
        data = self.with_update(data, {number: body.replace(b">another<", b">a third<")})
        wb(path, data)
        before = metacrud.read(path)
        self.assertTrue(metacrud.compact(path))
        self.assertEqual(metacrud.read(path), before)
        self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, "sample_with_xmp.pdf")) + 1)
        self.assertEqual(pdf_mod.Document(rb(path)).metadata_stream()[0],
                         theirs.replace(b">another<", b">a third<"))
        self.assertNotIn(b">another<", rb(path))

    def test_a_hybrid_update_is_kept(self):
        path = self.copy("sample.pdf")
        self.edit(path, "00", compact=False)
        data = rb(path)
        doc = pdf_mod.Document(data)
        number, body = self.metadata_object(data, doc.metadata_stream()[0])
        out = bytearray(data)
        stream_at = len(out)
        numbers = pdf_mod._ObjectNumbers(doc.trailer["Size"])
        out += pdf_mod._xref_stream({}, b"/Root " + doc.trailer.raw["Root"], stream_at, numbers)
        object_at = len(out)
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
        table = len(out)
        out += (b"xref\n%d 1\n%010d 00000 n \ntrailer\n<</Size %d/Root %s/Info %s/Prev %d"
                b"/XRefStm %d>>\nstartxref\n%d\n%%%%EOF\n"
                % (number, object_at, numbers.size, doc.trailer.raw["Root"],
                   doc.trailer.raw["Info"], doc.startxref, stream_at, table))
        kept = bytes(out)
        wb(path, kept)
        self.assertTrue(pdf_mod.Document(kept).newest.hybrid)
        self.edit(path, "01")
        self.edit(path, "02")
        self.assertTrue(rb(path).startswith(kept))
        self.assertEqual(metacrud.read(path).get("local:seed"), ["02"])

    def test_a_signed_pdf_keeps_every_signed_byte(self):
        for name in SIGNED_PDFS:
            signed = rb(os.path.join(FIXTURES, name))
            with self.subTest(file=name, then="untouched"):
                path = self.copy(name)
                self.assertFalse(metacrud.compact(path))
                self.assertEqual(rb(path), signed)
            with self.subTest(file=name, then="edited"):
                path = self.copy(name)
                for value in ("00", "01", "02"):
                    self.edit(path, value)
                self.assertTrue(rb(path).startswith(signed))
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 1)
                self.assertEqual(metacrud.read(path).get("local:seed"), ["02"])
                self.assertNotIn(b"Title 00", rb(path))
            with self.subTest(file=name, then="edited without compacting, then compacted"):
                path = self.grown(name)
                edited = metacrud.read(path)
                self.assertTrue(metacrud.compact(path))
                self.assertTrue(rb(path).startswith(signed))
                self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 1)
                self.assertEqual(metacrud.read(path), edited)
            with self.subTest(file=name, then="cleared"):
                path = self.copy(name)
                self.edit(path, "00")
                md = metacrud.read(path)
                md.clear()
                metacrud.write(path, md)
                self.assertTrue(rb(path).startswith(signed))
                self.assertEqual(metacrud.read(path), Metadata())

    def test_metadata_written_before_signing_stays_in_the_signed_part(self):
        name = "sample_signed_after_metadata.pdf"
        self.assertEqual(metacrud.read(os.path.join(FIXTURES, name)).get("dc:title"),
                         ["Title before signing 2"])
        path = self.copy(name)
        self.edit(path, "00")
        self.edit(path, "01")
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Title 01"])
        # What the signature covers cannot be taken out, superseded or not.
        self.assertIn(b"Title before signing 1", rb(path))
        self.assertIn(b"Title before signing 2", rb(path))
        self.assertNotIn(b"Title 00", rb(path))

    def test_a_pdf_that_cannot_be_read_is_refused_untouched(self):
        truncated = self.copy("sample.pdf", "truncated.pdf")
        wb(truncated, rb(truncated)[:600])
        for path in (self.copy("sample_encrypted.pdf"), truncated):
            with self.subTest(file=os.path.basename(path)):
                before = sha(path)
                with self.assertRaises(MetacrudError):
                    metacrud.compact(path)
                self.assertEqual(sha(path), before)

    def test_compact_command(self):
        grown, other = self.grown("sample.pdf"), self.grown("sample_xrefstream.pdf")
        text = self.copy("sample.txt")
        before = sha(text)
        code, out, err = self.run_cli("compact", grown, text, other)
        self.assertEqual((code, out, err), (0, "", ""))
        for path, name in ((grown, "sample.pdf"), (other, "sample_xrefstream.pdf")):
            self.assertEqual(self.updates(path), self.updates(os.path.join(FIXTURES, name)) + 1)
            self.assertEqual(metacrud.read(path).get("local:seed"), ["02"])
        self.assertEqual(sha(text), before)
        self.assertFalse(os.path.exists(grown + ".bak"))

    def test_compact_command_keeps_a_backup_when_asked(self):
        grown = self.grown("sample.pdf")
        before = sha(grown)
        self.assertEqual(self.run_cli("compact", "--backup", grown), (0, "", ""))
        self.assertEqual(sha(grown + ".bak"), before)
        self.assertNotEqual(sha(grown), before)

    def test_compact_command_goes_on_past_a_file_it_cannot_do(self):
        grown = self.grown("sample.pdf")
        missing = os.path.join(self.dir, "gone.pdf")
        encrypted = self.copy("sample_encrypted.pdf")
        before = sha(encrypted)
        code, out, err = self.run_cli("compact", missing, encrypted, grown)
        self.assertEqual((code, out), (2, ""))
        lines = err.splitlines()
        self.assertEqual(lines[0], "metacrud: %s: no such file" % missing)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].startswith("metacrud: "))
        self.assertEqual(sha(encrypted), before)
        self.assertEqual(self.updates(grown), self.updates(os.path.join(FIXTURES, "sample.pdf")) + 1)

    def command(self, name, arguments, path, options):
        """Run one writing command on a file grown by two edits; how many updates it then holds."""
        template = os.path.join(self.dir, "suggest.template")
        with open(template, "w", encoding="utf-8", newline="") as handle:
            handle.write("dc:publisher = Acme\n")
        arguments = [template if word == "TEMPLATE" else word for word in arguments]
        code, _, err = self.run_cli(name, path, *(arguments + list(options)))
        self.assertEqual((code, err), (0, ""))
        return self.updates(path)

    def test_every_writing_command_follows_the_option_then_the_configuration(self):
        original = self.updates(os.path.join(FIXTURES, "sample.pdf"))
        cases = (
            ("", [], True),
            ("", ["--no-compact"], False),
            ("", ["--compact"], True),
            ("[pdf]\ncompact = no\n", [], False),
            ("[pdf]\ncompact = no\n", ["--compact"], True),
            ("[pdf]\ncompact = yes\n", [], True),
            ("[pdf]\ncompact = yes\n", ["--no-compact"], False),
        )
        for config, options, compacts in cases:
            self.use_config(config)
            for name, arguments in self.WRITING:
                with self.subTest(command=name, config=config, options=options):
                    path = self.grown("sample.pdf", edits=2)
                    held = self.command(name, arguments, path, options)
                    self.assertEqual(held, original + 1 if compacts else original + 3)

    def test_copy_follows_the_option_then_the_configuration(self):
        original = self.updates(os.path.join(FIXTURES, "sample.pdf"))
        source = self.copy("sample.txt")
        self.fill(source)
        for config, options, compacts in (("", [], True), ("", ["--no-compact"], False),
                                          ("[pdf]\ncompact = no\n", [], False),
                                          ("[pdf]\ncompact = no\n", ["--compact"], True)):
            with self.subTest(config=config, options=options):
                self.use_config(config)
                target = self.grown("sample.pdf", edits=2)
                code, _, err = self.run_cli("copy", source, target, *options)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(self.updates(target), original + 1 if compacts else original + 3)

    def test_every_writing_command_takes_the_options_and_not_both(self):
        parser = build_parser()
        for name in ("set", "add", "delete", "rm", "clear", "column", "prefix", "apply", "copy"):
            with self.subTest(command=name):
                extra = {"column": ["NAME"], "copy": ["TARGET"], "set": ["a=b"], "add": ["a=b"],
                         "delete": ["a"], "rm": ["a"]}.get(name, [])
                words = [name, "FILE"] + extra
                self.assertIsNone(parser.parse_args(words).compact)
                self.assertIs(parser.parse_args(words + ["--compact"]).compact, True)
                self.assertIs(parser.parse_args(words + ["--no-compact"]).compact, False)
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    parser.parse_args(words + ["--compact", "--no-compact"])

    def test_setting_is_read_shown_and_checked(self):
        self.assertTrue(metacrud.load_config().compact)
        named = self.use_config("[pdf]\ncompact = no\n")
        self.assertFalse(metacrud.load_config().compact)
        code, out, _ = self.run_cli("config")
        self.assertIn("  compact PDFs        no\n", out)
        code, out, _ = self.run_cli("config", "--json")
        self.assertIs(json.loads(out)["compact"], False)
        self.use_config("[pdf]\ncompact = sometimes\n")
        path = self.copy("sample.pdf")
        before = sha(path)
        code, out, err = self.run_cli("set", path, "title=New")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "metacrud: %s: compact in [pdf] is 'sometimes'; write yes or no\n" % named)
        self.assertEqual(sha(path), before)

    def test_window_saves_as_the_configuration_says(self):
        original = self.updates(os.path.join(FIXTURES, "sample.pdf"))
        for config, held in (("", original + 1), ("[pdf]\ncompact = no\n", original + 3)):
            with self.subTest(config=config):
                self.use_config(config)
                path = self.grown("sample.pdf", edits=2)
                editor = gui.MetadataEditor()
                editor.load(path)
                editor.add("local:project", "Artemis")
                editor.save()
                self.assertEqual(self.updates(path), held)
                self.assertEqual(metacrud.read(path).get("local:project"), ["Artemis"])

    def test_compact_is_part_of_the_api(self):
        self.assertIn("compact", metacrud.__all__)
        self.assertIs(metacrud.compact, metacrud.registry.compact)


class XmpPrefixTests(unittest.TestCase):
    """A packet rewritten by other software may call a namespace anything;
    the keys read the same and can still be changed."""

    # As pyHanko 0.38 writes the packet back when it signs a PDF.
    REWRITTEN = (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="pyHanko 0.38.2">\n'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        '<rdf:Description xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:ns0="urn:metacrud:1.0/" xmlns:ns1="http://purl.org/dc/terms/" '
        'xmlns:xmp="http://ns.adobe.com/xap/1.0/" ns0:project="Artemis" rdf:about="" '
        'xmp:ModifyDate="2026-12-11T17:46:40-07:00">'
        '<dc:title xmlns:dc="http://purl.org/dc/elements/1.1/"><rdf:Alt>'
        '<rdf:li xml:lang="x-default">A title</rdf:li></rdf:Alt></dc:title>'
        '<ns1:source>the archive</ns1:source>'
        '<ns0:scoped><rdf:Bag><rdf:li>column[depth].qudt:hasUnit = unit:M</rdf:li></rdf:Bag>'
        '</ns0:scoped>'
        '</rdf:Description>\n</rdf:RDF>\n</x:xmpmeta>\n<?xpacket end="r"?>'
    ).encode("utf-8")

    def test_known_namespaces_read_under_their_usual_prefixes(self):
        md = xmp.read_packet(self.REWRITTEN)
        self.assertEqual([entry.key for entry in md.entries if entry.value == "Artemis"],
                         ["metacrud:project"])
        self.assertEqual(md.get("dcterms:source"), ["the archive"])
        self.assertEqual(md.get("dc:title"), ["A title"])
        self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])
        self.assertEqual(md.prefixes["metacrud"], "urn:metacrud:1.0/")
        self.assertFalse([prefix for prefix in md.prefixes if prefix.startswith("ns")])
        self.assertFalse([entry.key for entry in md.entries if entry.key.startswith("ns")])

    def test_such_a_packet_can_be_changed(self):
        md = xmp.read_packet(self.REWRITTEN).migrate_legacy()
        md.set("local:project", ["Apollo"])
        md.add("dcterms:source", "the library")
        md.set("local:reviewed", ["yes"])
        packet = xmp.update_packet(self.REWRITTEN, md)
        again = xmp.read_packet(packet)
        self.assertEqual(again, md)
        self.assertEqual(again.get("local:project"), ["Apollo"])
        self.assertEqual(again.get("dcterms:source"), ["the archive", "the library"])
        self.assertIn(b"<rdf:li>column[depth].qudt:hasUnit = unit:M</rdf:li>", packet)
        self.assertIn(b'xmlns:metacrud="urn:metacrud:1.0/"', packet)
        self.assertNotIn(b"ns0", packet)
        self.assertIn(b'xmlns:local="urn:metacrud:local/"', packet)
        self.assertNotIn(b"metacrud:project", packet)
        self.assertNotIn(b"ns0", packet)
        self.assertNotIn(b"Artemis", packet)

    def test_an_unknown_namespace_keeps_the_packet_s_prefix(self):
        packet = self.REWRITTEN.replace(b"http://purl.org/dc/terms/", b"http://example.org/other#")
        md = xmp.read_packet(packet)
        self.assertEqual(md.get("ns1:source"), ["the archive"])
        self.assertEqual(md.prefixes["ns1"], "http://example.org/other#")

    def test_a_usual_prefix_given_to_another_namespace_stays_with_it(self):
        packet = self.REWRITTEN.replace(b'xmlns:xmp="http://ns.adobe.com/xap/1.0/"',
                                        b'xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
                                        b'xmlns:metacrud="http://example.org/theirs#" '
                                        b'metacrud:mark="theirs"')
        md = xmp.read_packet(packet).migrate_legacy()
        self.assertEqual(md.get("metacrud:mark"), ["theirs"])
        self.assertEqual(md.get("ns0:project"), ["Artemis"])
        self.assertEqual(md.prefixes["metacrud"], "http://example.org/theirs#")
        self.assertEqual(md.prefixes["ns0"], "urn:metacrud:1.0/")


def element_shape(element):
    """An XML element and all inside it, without the white space between elements."""
    return [(el.tag, sorted(el.attrib.items()), (el.text or "").strip()) for el in element.iter()]


class XmpFormTests(Base):
    """XMP keeps what differs between people and machines in one of two
    forms: plain lines, the default, or RDF structures and links."""

    XMP_FILES = [
        "sample.png", "sample.jpg", "sample.gif", "sample.webp", "sample.tif", "sample.svg",
        "sample.pdf", "sample.wav", "sample.avi", "sample.mp3", "sample.mp4", "sample.mov",
        "sample.avif", "sample.heic"]
    UNIT = "http://qudt.org/vocab/unit/"

    def described(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("dc:type", ["dcmitype:Dataset"])
        md.declare_prefix("dcmitype", "http://purl.org/dc/dcmitype/")
        md.declare_prefix("unit", self.UNIT)
        md.declare_prefix("lab", "https://example.org/lab/")
        md.set("dcterms:source", ["https://example.org/archive"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        md.set("dc:subject", ["reef", "lab:Probe"], ("column", "depth"))
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        return md

    def packet(self, path):
        """The XMP packet of a PNG file, as text."""
        found = re.search(rb"<\?xpacket begin=.*<\?xpacket end=.w.\?>", rb(path), re.S)
        return found.group(0).decode("utf-8")

    def test_plain_is_what_a_file_gets_in_every_xmp_format(self):
        for name in self.XMP_FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.described()
                metacrud.write(path, md)
                read = metacrud.read(path)
                self.assertEqual(read, md)
                self.assertEqual(read.form, "plain")
                for prefix in ("unit", "lab", "dcmitype", "qudt"):
                    self.assertEqual(read.prefixes[prefix], md.used_prefixes()[prefix])
                stored = rb(path)
                self.assertIn(b"<rdf:li>column[depth].qudt:hasUnit = unit:M</rdf:li>", stored)
                self.assertIn(b"<rdf:li>dcmitype:Dataset</rdf:li>", stored)
                self.assertNotIn(b"csvw:tableSchema", stored)
                self.assertNotIn(b"rdf:resource", stored)

    def test_the_plain_packet(self):
        md = self.described()
        packet = xmp.update_packet(None, md).decode("utf-8")
        self.assertIn(
            "   <dcterms:source>https://example.org/archive</dcterms:source>\n"
            "   <metacrud:scoped>\n"
            "    <rdf:Bag>\n"
            "     <rdf:li>column[depth].qudt:hasUnit = unit:M</rdf:li>\n"
            "     <rdf:li>column[depth].dc:subject = reef</rdf:li>\n"
            "     <rdf:li>column[depth].dc:subject = lab:Probe</rdf:li>\n"
            "     <rdf:li>sheet[Summary].local:reviewed = yes</rdf:li>\n"
            "    </rdf:Bag>\n"
            "   </metacrud:scoped>\n"
            "   <metacrud:prefixes>\n"
            "    <rdf:Bag>\n"
            "     <rdf:li>dcmitype = http://purl.org/dc/dcmitype/</rdf:li>\n"
            "     <rdf:li>unit = http://qudt.org/vocab/unit/</rdf:li>\n"
            "     <rdf:li>lab = https://example.org/lab/</rdf:li>\n"
            "     <rdf:li>qudt = http://qudt.org/schema/qudt/</rdf:li>\n"
            "     <rdf:li>local = urn:metacrud:local/</rdf:li>\n"
            "    </rdf:Bag>\n"
            "   </metacrud:prefixes>\n", packet)
        # dc and dcterms name elements, so the packet's own declarations do.
        self.assertNotIn("<rdf:li>dc = ", packet)
        self.assertNotIn("<rdf:li>dcterms = ", packet)

    def test_the_rdf_form_links_values_of_the_file_itself_too(self):
        md = self.described()
        md.form = xmp.RDF
        packet = xmp.update_packet(None, md)
        self.assertIn(b'<rdf:li rdf:resource="http://purl.org/dc/dcmitype/Dataset"/>', packet)
        self.assertIn(b'<dcterms:source rdf:resource="https://example.org/archive"/>', packet)
        self.assertIn(b'<qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/M"/>', packet)
        self.assertIn(b"<rdf:li>reef</rdf:li>", packet)
        self.assertIn(b'<rdf:li rdf:resource="https://example.org/lab/Probe"/>', packet)
        self.assertNotIn(b"metacrud:scoped", packet)
        read = xmp.read_packet(packet)
        self.assertEqual(read, md)
        self.assertEqual(read.form, "rdf")
        self.assertEqual(read.get("dc:type"), ["dcmitype:Dataset"])
        # The title is words, never a link.
        self.assertIn(b'<rdf:li xml:lang="x-default">Survey</rdf:li>', packet)

    def test_no_list_of_prefixes_when_every_one_names_an_element(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("local:project", ["Alpha"])
        md.declare_prefix("unit", self.UNIT)           # declared, used by nothing
        packet = xmp.update_packet(None, md)
        self.assertNotIn(b"metacrud:prefixes", packet)
        self.assertNotIn(b"urn:metacrud:1.0/", packet)
        self.assertEqual(xmp.read_packet(packet).prefixes["unit"], self.UNIT)
        self.assertIsNone(xmp.read_packet(packet).form)

    def test_the_list_is_never_shown_as_a_key(self):
        packet = xmp.update_packet(None, self.described())
        read = xmp.read_packet(packet)
        self.assertFalse([e.key for e in read.entries if "prefixes" in e.key])
        self.assertEqual(read.opaque, [])

    def test_prefixes_are_read_from_the_list_when_nothing_declares_them(self):
        """What other software leaves when it saves the file again: the
        values and the list, without the declarations."""
        packet = xmp.update_packet(None, self.described()).decode("utf-8")
        for prefix in ("unit", "lab", "dcmitype", "qudt"):
            packet, found = re.subn(r' xmlns:%s="[^"]*"' % prefix, "", packet)
            self.assertEqual(found, 1)
        read = xmp.read_packet(packet.encode("utf-8"))
        self.assertEqual(read, self.described())
        self.assertEqual(read.prefixes["lab"], "https://example.org/lab/")
        self.assertEqual(read.prefixes["unit"], self.UNIT)
        read.form = xmp.RDF
        linked = xmp.update_packet(packet.encode("utf-8"), read)
        self.assertIn(b'rdf:resource="https://example.org/lab/Probe"', linked)

    def test_a_declaration_wins_over_the_list(self):
        packet = xmp.update_packet(None, self.described()).decode("utf-8")
        packet = packet.replace("<rdf:li>lab = https://example.org/lab/</rdf:li>",
                                "<rdf:li>lab = https://example.org/other/</rdf:li>")
        self.assertEqual(xmp.read_packet(packet.encode("utf-8")).prefixes["lab"],
                         "https://example.org/lab/")

    def test_a_file_keeps_the_form_it_shows(self):
        for form, other in (("plain", "rdf"), ("rdf", "plain")):
            with self.subTest(form=form):
                path = self.copy("sample.png")
                md = self.described()
                metacrud.write(path, md, xmp_form=form)
                md.set("dc:title", ["Changed"])
                metacrud.write(path, md, xmp_form=other)
                self.assertEqual(metacrud.read(path).form, form)
                self.assertEqual(metacrud.read(path), md)

    def test_a_file_that_shows_neither_takes_the_form_named(self):
        path = self.copy("sample.png")
        md = Metadata()
        md.set("dc:title", ["Survey"])
        metacrud.write(path, md, xmp_form="plain")
        self.assertIsNone(metacrud.read(path).form)
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md, xmp_form="rdf")
        self.assertEqual(metacrud.read(path).form, "rdf")

    def test_converting_both_ways_keeps_every_entry(self):
        for name in ("sample.png", "sample.jpg", "sample.pdf", "sample.svg", "sample.mp3"):
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.described()
                metacrud.write(path, md)
                metacrud.write(path, md, xmp_form="rdf", keep_form=False)
                self.assertEqual(metacrud.read(path).form, "rdf")
                self.assertEqual(metacrud.read(path), md)
                self.assertNotIn(b"metacrud:scoped", rb(path))
                metacrud.write(path, md, xmp_form="plain", keep_form=False)
                self.assertEqual(metacrud.read(path).form, "plain")
                self.assertEqual(metacrud.read(path), md)
                self.assertNotIn(b"csvw:tableSchema", rb(path))
                self.assertNotIn(b"rdf:resource", rb(path))
                metacrud.write(path, Metadata())
                self.assertEqual(metacrud.read(path).entries, [])

    def test_the_option_converts_and_the_setting_decides_for_a_new_file(self):
        path = self.copy("sample.png")
        self.assertEqual(self.run_cli("set", path, "column[depth].qudt:hasUnit=unit:M"),
                         (0, "", ""))
        self.assertEqual(metacrud.read(path).form, "plain")
        self.assertEqual(self.run_cli("set", path, "--xmp-form", "rdf", "title=One"),
                         (0, "", ""))
        self.assertEqual(metacrud.read(path).form, "rdf")
        self.assertEqual(self.run_cli("set", path, "title=Two"), (0, "", ""))
        self.assertEqual(metacrud.read(path).form, "rdf")
        self.assertEqual(self.run_cli("set", path, "--xmp-form", "plain", "title=Three"),
                         (0, "", ""))
        self.assertEqual(metacrud.read(path).form, "plain")
        # A form named for another kind of file changes nothing here.
        self.assertEqual(self.run_cli("set", path, "--json-form", "json-ld", "title=Four"),
                         (0, "", ""))
        self.assertEqual(metacrud.read(path).form, "plain")
        conf = os.path.join(self.dir, "metacrud.conf")
        wb(conf, b"[xmp]\nform = rdf\n")
        other = self.copy("sample.jpg")
        with mock.patch.dict(os.environ, {"METACRUD_CONFIG": conf}):
            self.assertEqual(self.run_cli("set", other, "column[depth].qudt:hasUnit=unit:M"),
                             (0, "", ""))
            self.assertEqual(metacrud.read(other).form, "rdf")
            self.assertEqual(self.run_cli("set", path, "title=Five"), (0, "", ""))
            self.assertEqual(metacrud.read(path).form, "plain")

    def test_a_form_that_is_not_one_is_refused(self):
        path = self.copy("sample.png")
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, self.described(), xmp_form="turtle")
        self.assertEqual(str(caught.exception), self.refusal(path, "unknown XMP form 'turtle'"))
        conf = os.path.join(self.dir, "metacrud.conf")
        wb(conf, b"[xmp]\nform = turtle\n")
        with mock.patch.dict(os.environ, {"METACRUD_CONFIG": conf}):
            code, out, err = self.run_cli("set", path, "title=x")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "metacrud: %s: form in [xmp] is 'turtle'; write one of: "
                              "plain, rdf\n" % conf)

    def test_a_file_written_nested_before_there_were_two_forms_is_read_and_kept(self):
        path = self.copy("former_nested.png")
        self.assertIn(b'<qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/M"/>', rb(path))
        self.assertIn(b"<rdf:li>dcmitype:Dataset</rdf:li>", rb(path))
        md = metacrud.read(path)
        self.assertEqual(md.form, "rdf")
        self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])
        self.assertEqual(md.get("dc:subject", ("sheet", "Summary")), ["totals", "means"])
        self.assertEqual(md.get("dc:type"), ["dcmitype:Dataset"])
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(metacrud.read(path).form, "rdf")
        self.assertIn(b'<rdf:li rdf:resource="http://purl.org/dc/dcmitype/Dataset"/>', rb(path))

    def test_a_link_another_program_wrote_is_read_as_the_term(self):
        packet = (
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:type><rdf:Bag><rdf:li rdf:resource="http://purl.org/dc/dcmitype/Dataset"/>'
            '</rdf:Bag></dc:type>'
            '<dc:source rdf:resource="https://example.org/archive"/>'
            '</rdf:Description></rdf:RDF></x:xmpmeta>').encode("utf-8")
        read = xmp.read_packet(packet)
        self.assertEqual(read.get("dc:type"), ["dcmitype:Dataset"])
        self.assertEqual(read.get("dc:source"), ["https://example.org/archive"])
        self.assertEqual(read.prefixes["dcmitype"], "http://purl.org/dc/dcmitype/")
        self.assertEqual(read.form, "rdf")

    def test_a_date_xmp_cannot_read_is_refused(self):
        for name in self.XMP_FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(self.run_cli("set", path, "dc:date=next week"),
                                 (2, "", self.printed(path, "dc:date: 'next week' is not an XMP date")))
                self.assertEqual(rb(path), original)
                md = Metadata()
                md.set("xmp:CreateDate", ["yesterday"])
                self.assertEqual(metacrud.objections(path, md),
                                 ["xmp:CreateDate: 'yesterday' is not an XMP date"])
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.write(path, md)
                self.assertEqual(str(caught.exception),
                                 self.refusal(path, "xmp:CreateDate: 'yesterday' is not an XMP date"))
                self.assertEqual(rb(path), original)

    def test_every_form_of_date_xmp_has_is_taken(self):
        path = self.copy("sample.png")
        for date in ("2026", "2026-03", "2026-03-14", "2026-03-14T09:30", "2026-03-14T09:30Z",
                     "2026-03-14T09:30:00+01:00", "2026-03-14T09:30:00.25-08:00"):
            with self.subTest(date=date):
                self.assertEqual(self.run_cli("set", path, "dc:date=" + date), (0, "", ""))
        for date in ("14 March 2026", "2026-3-14", "2026-03-14 09:30", "20260314", "2026-03-14T09",
                     ""):
            with self.subTest(date=date):
                md = Metadata()
                md.set("dc:date", [date])
                self.assertEqual(metacrud.objections(path, md),
                                 ["dc:date: %r is not an XMP date" % date])

    def test_a_second_value_where_xmp_has_one_is_refused(self):
        path = self.copy("sample.jpg")
        for key in ("dc:identifier", "dc:format", "dc:source", "dc:coverage", "xmp:ModifyDate"):
            with self.subTest(key=key):
                first, second = ("2026", "2027") if key.startswith("xmp:") else ("one", "two")
                self.assertEqual(self.run_cli("set", path, "%s=%s" % (key, first)), (0, "", ""))
                original = rb(path)
                self.assertEqual(self.run_cli("add", path, "%s=%s" % (key, second)),
                                 (2, "", self.printed(path, "%s: XMP holds one value here" % key)))
                self.assertEqual(rb(path), original)
        # Several dates of the file, and anything on a part of it, are XMP's to hold.
        self.assertEqual(self.run_cli("set", path, "dc:date=2026", "dc:date=2027",
                                      "column[a].dc:date=soon", "column[a].dc:source=x",
                                      "column[a].dc:source=y"), (0, "", ""))

    def test_force_stores_it_with_a_warning(self):
        path = self.copy("sample.pdf")
        code, out, err = self.run_cli("set", path, "dc:date=next week", "dc:source=a",
                                      "dc:source=b", "--force")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err, self.printed(path, "dc:date: 'next week' is not an XMP date")
                         + self.printed(path, "dc:source: XMP holds one value here"))
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:date"), ["next week"])
        self.assertEqual(md.get("dc:source"), ["a", "b"])
        self.assertEqual(metacrud.write(path, md, force=True), [])

    def test_what_the_file_already_holds_stops_nothing(self):
        path = self.copy("sample.png")
        self.run_cli("set", path, "dc:date=next week", "dc:source=a", "dc:source=b", "--force")
        self.assertEqual(self.run_cli("set", path, "dc:title=Survey"), (0, "", ""))
        self.assertEqual(self.run_cli("add", path, "dc:source=c"), (0, "", ""))
        self.assertEqual(self.run_cli("add", path, "dc:date=2026"), (0, "", ""))
        self.assertEqual(self.run_cli("add", path, "dc:date=someday"),
                         (2, "", self.printed(path, "dc:date: 'someday' is not an XMP date")))

    def test_other_kinds_of_file_take_any_value(self):
        for name in ("sample.txt", "sample.docx", "sample.json", "sample.flac"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(self.run_cli("set", path, "dc:date=next week", "dc:source=a",
                                              "dc:source=b"), (0, "", ""))
                self.assertEqual(self.run_cli("check", path, "--no-default"), (0, "", ""))

    def test_check_reports_what_xmp_does_not_allow(self):
        path = self.copy("sample.png")
        self.run_cli("set", path, "dc:date=next week", "dc:date=2026", "dc:source=a",
                     "dc:source=b", "--force")
        code, out, err = self.run_cli("check", path, "--no-default")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines(), [
            "%s: dc:date: error: 'next week' is not an XMP date" % path,
            "%s: dc:source: error: XMP holds one value here" % path])
        editor = gui.MetadataEditor()
        editor.load(path)
        self.assertEqual([(finding.key, finding.value) for finding in editor.findings()],
                         [("dc:date", "next week"), ("dc:source", "")])

    def test_exiftool_finds_no_fault_with_what_is_stored_unforced(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool is not installed")
        path = self.copy("sample.jpg")
        self.assertEqual(self.run_cli(
            "set", path, "dc:date=2026-03-14T09:30", "dc:date=2026", "xmp:CreateDate=2026-03",
            "dc:identifier=urn:x:1", "dc:source=https://example.org/archive"), (0, "", ""))
        self.assertIn("Validate                        : OK", self.exiftool("-validate", path))
        # exiftool looks at a date that stands alone.
        self.run_cli("set", path, "dc:date=next week", "--force")
        self.assertIn("Invalid date/time format", self.exiftool("-validate", "-warning", "-a", path))

    def exiftool(self, *args):
        result = subprocess.run(["exiftool"] + list(args), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8")

    def test_exiftool_finds_both_forms_valid_and_a_rewrite_loses_nothing(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for form in ("plain", "rdf"):
            for name in ("sample.png", "sample.jpg", "sample.pdf", "sample.webp"):
                with self.subTest(form=form, file=name):
                    path = self.copy(name)
                    md = self.described()
                    metacrud.write(path, md, xmp_form=form)
                    self.assertIn("Validate                        : OK",
                                  self.exiftool("-validate", "-warning", "-a", path))
                    self.exiftool("-overwrite_original", "-XMP-dc:Creator=Someone Else", path)
                    md.set("dc:creator", ["Someone Else"])
                    read = metacrud.read(path)
                    self.assertEqual(read, md)
                    self.assertEqual(read.form, form)
                    self.assertEqual(read.prefixes["lab"], "https://example.org/lab/")
                    self.assertEqual(read.prefixes["unit"], self.UNIT)

    def test_exiftool_drops_the_declarations_the_list_makes_up_for(self):
        """The reason for the list: without it a rewrite loses what the
        prefix of a value stands for."""
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        path = self.copy("sample.png")
        metacrud.write(path, self.described())
        self.assertIn('xmlns:lab="https://example.org/lab/"', self.packet(path))
        self.exiftool("-overwrite_original", "-XMP-dc:Creator=Someone Else", path)
        rewritten = self.exiftool("-xmp", "-b", path)
        self.assertNotIn("xmlns:lab=", rewritten)
        self.assertIn("lab = https://example.org/lab/", rewritten)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_a_plain_file_made_rdf_says_what_the_export_says(self):
        rdflib = importlib.import_module("rdflib")
        path = self.copy("sample.png")
        md = Metadata()
        md.set("dc:type", ["dcmitype:Dataset"])
        md.declare_prefix("dcmitype", "http://purl.org/dc/dcmitype/")
        md.declare_prefix("unit", self.UNIT)
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md)
        plain = rdflib.Graph().parse(
            data=ET.tostring(xmp.Packet.parse(self.packet(path).encode("utf-8")).rdf),
            format="xml", publicID="http://example.org/file")
        unit = rdflib.URIRef(self.UNIT + "M")
        self.assertNotIn(unit, set(plain.objects()))
        metacrud.write(path, md, xmp_form="rdf", keep_form=False)
        linked = rdflib.Graph().parse(
            data=ET.tostring(xmp.Packet.parse(self.packet(path).encode("utf-8")).rdf),
            format="xml", publicID="http://example.org/file")
        qudt = rdflib.Namespace("http://qudt.org/schema/qudt/")
        self.assertEqual(list(linked.objects(None, qudt.hasUnit)), [unit])
        # dc:type is a bag in XMP: the file's type is the bag, the term its member.
        kind = rdflib.URIRef("http://purl.org/dc/dcmitype/Dataset")
        self.assertIn(kind, set(linked.objects()))
        self.assertNotIn(kind, set(plain.objects()))
        exported = rdflib.Graph().parse(data=export.to_turtle(metacrud.read(path)),
                                        format="turtle")
        self.assertEqual(list(exported.objects(None, qudt.hasUnit)), [unit])


class NestedScopedTests(Base):
    """In the rdf form of XMP a key about a part of the file is a statement
    in that part's own description, not a line of text."""

    XMP_FILES = ["sample.png", "sample.jpg", "sample.gif", "sample.webp", "sample.tif",
                 "sample.svg", "sample.pdf", "sample.wav", "sample.avi", "sample.mp3",
                 "sample.mp4"]
    HEAD = (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:csvw="http://www.w3.org/ns/csvw#" '
        'xmlns:qudt="http://qudt.org/schema/qudt/" xmlns:metacrud="urn:metacrud:1.0/" '
        'xmlns:local="urn:metacrud:local/" xmlns:dc="http://purl.org/dc/elements/1.1/">')
    TAIL = "</rdf:Description></rdf:RDF></x:xmpmeta>"

    def described(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        md.set("dc:subject", ["reef", "unit:M", "https://example.org/b"], ("column", "depth"))
        md.set("local:note", ["a <b> & \"c\""], ("column", "temp ]"))
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        md.set("qudt:hasUnit", ["unit:FT"], ("column", "depth", ("sheet", "Summary")))
        md.set("local:checked", ["yes"], ("page", "2"))
        md.form = xmp.RDF
        return md

    def linked(self):
        """Metadata with nothing in it, to be written in the rdf form."""
        md = Metadata()
        md.form = xmp.RDF
        return md

    def write(self, path, md):
        return metacrud.write(path, md, xmp_form="rdf")

    def packet(self, body):
        return (self.HEAD + body + self.TAIL).encode("utf-8")

    def test_every_xmp_format_stores_the_descriptions(self):
        for name in self.XMP_FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.described()
                self.write(path, md)
                self.assertEqual(metacrud.read(path), md)
                self.assertEqual(metacrud.read(path).form, "rdf")
                stored = rb(path)
                self.assertIn(b"<csvw:name>depth</csvw:name>", stored)
                self.assertIn(b"<rdfs:label>Summary</rdfs:label>", stored)
                self.assertIn(b"<metacrud:partName>2</metacrud:partName>", stored)
                self.assertNotIn(b"metacrud:scoped", stored)

    def test_the_shape_of_the_packet(self):
        packet = xmp.update_packet(None, self.described()).decode("utf-8")
        self.assertIn(
            '   <csvw:tableSchema rdf:parseType="Resource">\n'
            "    <csvw:column>\n"
            "     <rdf:Seq>\n"
            '      <rdf:li rdf:parseType="Resource">\n'
            "       <csvw:name>depth</csvw:name>\n"
            '       <qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/M"/>\n'
            "       <dc:subject>\n"
            "        <rdf:Bag>\n"
            "         <rdf:li>reef</rdf:li>\n"
            '         <rdf:li rdf:resource="http://qudt.org/vocab/unit/M"/>\n'
            '         <rdf:li rdf:resource="https://example.org/b"/>\n'
            "        </rdf:Bag>\n"
            "       </dc:subject>\n"
            "      </rdf:li>\n"
            '      <rdf:li rdf:parseType="Resource">\n'
            "       <csvw:name>temp ]</csvw:name>\n"
            '       <local:note>a &lt;b&gt; &amp; "c"</local:note>\n'
            "      </rdf:li>\n"
            "     </rdf:Seq>\n"
            "    </csvw:column>\n"
            "   </csvw:tableSchema>\n"
            "   <csvw:table>\n"
            "    <rdf:Bag>\n"
            '     <rdf:li rdf:parseType="Resource">\n'
            "      <rdfs:label>Summary</rdfs:label>\n"
            "      <local:reviewed>yes</local:reviewed>\n"
            '      <csvw:tableSchema rdf:parseType="Resource">\n'
            "       <csvw:column>\n"
            "        <rdf:Seq>\n"
            '         <rdf:li rdf:parseType="Resource">\n'
            "          <csvw:name>depth</csvw:name>\n"
            '          <qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/FT"/>\n'
            "         </rdf:li>\n"
            "        </rdf:Seq>\n"
            "       </csvw:column>\n"
            "      </csvw:tableSchema>\n"
            "     </rdf:li>\n"
            "    </rdf:Bag>\n"
            "   </csvw:table>\n"
            "   <metacrud:part>\n"
            "    <rdf:Bag>\n"
            '     <rdf:li rdf:parseType="Resource">\n'
            "      <metacrud:partType>page</metacrud:partType>\n"
            "      <metacrud:partName>2</metacrud:partName>\n"
            "      <local:checked>yes</local:checked>\n"
            "     </rdf:li>\n"
            "    </rdf:Bag>\n"
            "   </metacrud:part>\n", packet)

    def test_a_sheet_is_a_table_with_or_without_columns(self):
        md = self.linked()
        md.set("local:note", ["no columns"], ("sheet", "Notes"))
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth", ("sheet", "Readings")))
        packet = xmp.update_packet(None, md)
        self.assertEqual(packet.count(b"<rdfs:label>"), 2)
        self.assertNotIn(b"metacrud:part", packet)
        self.assertNotIn(b"metacrud:scoped", packet)
        back = xmp.read_packet(packet)
        self.assertEqual((back, back.form), (md, "rdf"))
        self.assertEqual(xmp.update_packet(packet, back), packet)

    def test_a_sheet_stored_as_a_part_is_still_read(self):
        """What was written before a sheet became a table: the sheet as a
        part, its columns as lines."""
        md = self.linked()
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth", ("sheet", "Summary")))
        former = self.packet(
            "   <metacrud:scoped><rdf:Bag>\n"
            "    <rdf:li>sheet[Summary].column[depth].qudt:hasUnit = unit:M</rdf:li>\n"
            "   </rdf:Bag></metacrud:scoped>\n"
            "   <metacrud:part><rdf:Bag>\n"
            '    <rdf:li rdf:parseType="Resource">\n'
            "     <metacrud:partType>sheet</metacrud:partType>\n"
            "     <metacrud:partName>Summary</metacrud:partName>\n"
            "     <local:reviewed>yes</local:reviewed>\n"
            "    </rdf:li>\n"
            "   </rdf:Bag></metacrud:part>\n")
        back = xmp.read_packet(former)
        self.assertEqual((set(back.entries), back.form), (set(md.entries), "rdf"))
        again = xmp.update_packet(former, back)
        self.assertIn(b"<rdfs:label>Summary</rdfs:label>", again)
        self.assertNotIn(b"metacrud:part", again)
        self.assertNotIn(b"metacrud:scoped", again)
        self.assertEqual(set(xmp.read_packet(again).entries), set(md.entries))

    def test_tables_in_another_shape_are_left_alone(self):
        theirs = self.packet(
            '   <csvw:table rdf:parseType="Resource">\n'
            "    <csvw:url>readings.csv</csvw:url>\n"
            "   </csvw:table>\n")
        md = xmp.read_packet(theirs)
        self.assertEqual((md.entries, md.opaque), ([], ["csvw:table"]))
        md.form = xmp.RDF
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        with self.assertRaises(MetacrudError) as caught:
            xmp.update_packet(theirs, md)
        self.assertEqual(str(caught.exception), xmp.NOT_OUR_PARTS)

    def test_values_of_one_key_keep_their_order(self):
        md = xmp.read_packet(xmp.update_packet(None, self.described()))
        self.assertEqual(md.get("dc:subject", ("column", "depth")),
                         ["reef", "unit:M", "https://example.org/b"])

    def test_a_value_is_a_link_only_when_the_link_reads_back_as_the_value(self):
        cases = [
            ("unit:M", b'rdf:resource="http://qudt.org/vocab/unit/M"'),
            ("https://example.org/x", b'rdf:resource="https://example.org/x"'),
            ("plain text", b"<local:v>plain text</local:v>"),
            ("nothing:declared", b"<local:v>nothing:declared</local:v>"),
            # Its link would read back as unit:M.
            ("http://qudt.org/vocab/unit/M", b"<local:v>http://qudt.org/vocab/unit/M</local:v>"),
            ("unit:has space", b"<local:v>unit:has space</local:v>"),
        ]
        for value, written in cases:
            with self.subTest(value=value):
                md = self.linked()
                md.set("qudt:hasUnit", ["unit:FT"], ("column", "a"))
                md.set("local:v", [value], ("column", "a"))
                packet = xmp.update_packet(None, md)
                self.assertIn(written, packet)
                self.assertEqual(xmp.read_packet(packet), md)

    def test_a_link_under_a_namespace_declared_twice_stays_text(self):
        md = self.linked()
        md.declare_prefix("u", "http://qudt.org/vocab/unit/")
        md.set("local:v", ["u:M"], ("column", "a"))
        packet = xmp.update_packet(None, md)
        self.assertIn(b"<local:v>u:M</local:v>", packet)
        self.assertEqual(xmp.read_packet(packet), md)

    def test_a_key_that_names_its_part_stays_a_line(self):
        md = self.linked()
        md.set("csvw:name", ["Depth"], ("column", "depth"))
        md.set("csvw:titles", ["Depth (m)"], ("column", "depth"))
        md.set("metacrud:partName", ["x"], ("page", "2"))
        md.set("rdfs:label", ["Totals"], ("sheet", "Summary"))
        md.set("csvw:tableSchema", ["s"], ("sheet", "Summary"))
        md.set("local:k", ["v"], ("row", "3", ("sheet", "Summary")))
        packet = xmp.update_packet(None, md)
        self.assertIn(b"<rdf:li>column[depth].csvw:name = Depth</rdf:li>", packet)
        self.assertIn(b"<rdf:li>page[2].metacrud:partName = x</rdf:li>", packet)
        self.assertIn(b"<rdf:li>sheet[Summary].rdfs:label = Totals</rdf:li>", packet)
        self.assertIn(b"<rdf:li>sheet[Summary].csvw:tableSchema = s</rdf:li>", packet)
        self.assertIn(b"<rdf:li>sheet[Summary].row[3].local:k = v</rdf:li>", packet)
        self.assertIn(b"<csvw:titles>Depth (m)</csvw:titles>", packet)
        self.assertEqual(xmp.read_packet(packet), md)

    def test_lines_written_by_an_earlier_version_are_read_and_made_descriptions(self):
        path = self.copy("former_sample.png")
        former = ("im" + "print").encode()
        self.assertIn(b"<rdf:li>column[air_temp]." + former + b":note = checked</rdf:li>",
                      rb(path))
        md = metacrud.read(path)
        self.assertEqual(md.get("local:note", ("column", "air_temp")), ["checked"])
        metacrud.write(path, md, xmp_form="rdf", keep_form=False)
        self.assertEqual(metacrud.read(path), md)
        self.assertNotIn(b":scoped", rb(path))
        self.assertNotIn(former, rb(path))
        self.assertIn(b"<local:note>checked</local:note>", rb(path))

    def test_descriptions_and_lines_are_read_together(self):
        md = xmp.read_packet(self.packet(
            '<metacrud:scoped><rdf:Bag><rdf:li>column[a].local:x = 1</rdf:li></rdf:Bag>'
            '</metacrud:scoped>'
            '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
            '<rdf:li rdf:parseType="Resource"><csvw:name>a</csvw:name>'
            '<local:y>2</local:y></rdf:li></rdf:Seq></csvw:column></csvw:tableSchema>'))
        self.assertEqual([(e.scope, e.key, e.value) for e in md.entries],
                         [(("column", "a"), "local:x", "1"), (("column", "a"), "local:y", "2")])

    def test_other_ways_of_writing_the_same_structure_are_read(self):
        """A nested rdf:Description for a structure, attributes for its
        fields, a property repeated instead of an array."""
        md = xmp.read_packet(self.packet(
            '<csvw:tableSchema><rdf:Description><csvw:column><rdf:Seq>'
            '<rdf:li><rdf:Description csvw:name="depth" local:note="deep">'
            '<qudt:hasUnit rdf:resource="http://qudt.org/vocab/unit/M"/>'
            '<dc:subject>reef</dc:subject><dc:subject>sound</dc:subject>'
            '</rdf:Description></rdf:li>'
            '</rdf:Seq></csvw:column></rdf:Description></csvw:tableSchema>'))
        scope = ("column", "depth")
        self.assertEqual(md.get("local:note", scope), ["deep"])
        self.assertEqual(md.get("qudt:hasUnit", scope), ["unit:M"])
        self.assertEqual(md.get("dc:subject", scope), ["reef", "sound"])
        self.assertEqual(md.prefixes["unit"], "http://qudt.org/vocab/unit/")
        self.assertEqual(md.opaque, [])

    def test_a_link_whose_prefix_nothing_declares_reads_as_its_address(self):
        md = xmp.read_packet(self.packet(
            '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
            '<rdf:li rdf:parseType="Resource"><csvw:name>a</csvw:name>'
            '<local:see rdf:resource="http://example.org/terms#one"/></rdf:li>'
            '</rdf:Seq></csvw:column></csvw:tableSchema>'))
        self.assertEqual(md.get("local:see", ("column", "a")), ["http://example.org/terms#one"])

    FOREIGN = [
        # A column with a structure inside it.
        '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
        '<rdf:li rdf:parseType="Resource"><csvw:name>a</csvw:name>'
        '<csvw:datatype rdf:parseType="Resource"><csvw:base>string</csvw:base></csvw:datatype>'
        '</rdf:li></rdf:Seq></csvw:column></csvw:tableSchema>',
        # More in the schema than its columns.
        '<csvw:tableSchema rdf:parseType="Resource"><csvw:primaryKey>a</csvw:primaryKey>'
        '<csvw:column><rdf:Seq><rdf:li rdf:parseType="Resource"><csvw:name>a</csvw:name>'
        '</rdf:li></rdf:Seq></csvw:column></csvw:tableSchema>',
        # A column without a name, and one with two.
        '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
        '<rdf:li rdf:parseType="Resource"><local:x>1</local:x></rdf:li>'
        '</rdf:Seq></csvw:column></csvw:tableSchema>',
        '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
        '<rdf:li rdf:parseType="Resource"><csvw:name><rdf:Bag><rdf:li>a</rdf:li>'
        '<rdf:li>b</rdf:li></rdf:Bag></csvw:name></rdf:li>'
        '</rdf:Seq></csvw:column></csvw:tableSchema>',
        # Columns that are text, not structures.
        '<csvw:tableSchema rdf:parseType="Resource"><csvw:column><rdf:Seq>'
        '<rdf:li>a</rdf:li></rdf:Seq></csvw:column></csvw:tableSchema>',
    ]

    def test_a_schema_in_another_shape_is_kept_and_not_shown(self):
        for body in self.FOREIGN:
            with self.subTest(body=body[:90]):
                packet = self.packet("<dc:source>the archive</dc:source>" + body)
                md = xmp.read_packet(packet)
                self.assertEqual(md.opaque, ["csvw:tableSchema"])
                self.assertEqual([e.key for e in md.entries], ["dc:source"])
                md.set("dc:title", ["Survey"])
                md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
                again = xmp.update_packet(packet, md)
                self.assertEqual(xmp.read_packet(again), md)
                self.assertEqual(xmp.read_packet(again).opaque, ["csvw:tableSchema"])
                kept = xmp.Packet.parse(packet).descriptions()[0][1]
                self.assertEqual(element_shape(xmp.Packet.parse(again).descriptions()[0][0]),
                                 element_shape(kept))

    def test_columns_are_not_described_beside_a_schema_in_another_shape(self):
        packet = self.packet(self.FOREIGN[0])
        md = xmp.read_packet(packet)
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        md.form = xmp.RDF
        with self.assertRaises(MetacrudError) as caught:
            xmp.update_packet(packet, md)
        self.assertEqual(str(caught.exception), xmp.NOT_OUR_PARTS)
        # As a line there is nothing in the way.
        md.form = xmp.PLAIN
        self.assertEqual(xmp.read_packet(xmp.update_packet(packet, md)), md)

    def test_taking_the_scoped_keys_away_leaves_nothing_of_them(self):
        path = self.copy("sample.png")
        md = self.described()
        self.write(path, md)
        for entry in [e for e in md.entries if e.scope is not None]:
            md.delete(entry.key, entry.scope)
        self.write(path, md)
        stored = rb(path)
        for gone in (b"csvw", b"rdf-schema", b"urn:metacrud:1.0/", b"hasUnit", b"partName"):
            self.assertNotIn(gone, stored)
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), rb(os.path.join(FIXTURES, "sample.png")))

    def test_large_descriptions_go_to_extended_xmp_in_a_jpeg(self):
        path = self.copy("sample.jpg")
        md = self.described()
        for number in range(40):
            md.set("dc:description", ["column %d " % number * 400], ("column", "c%d" % number))
        self.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(metacrud.read(path).notes, [])

    def exiftool(self, *args):
        result = subprocess.run(["exiftool"] + list(args), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8")

    def test_exiftool_finds_the_packet_valid_and_reads_the_structure(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in ("sample.png", "sample.jpg", "sample.pdf", "sample.webp"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.write(path, self.described())
                self.assertIn("Validate                        : OK",
                              self.exiftool("-validate", "-warning", "-a", path))
                read = json.loads(self.exiftool("-struct", "-j", "-G1", path))[0]
                columns = read["XMP-csvw:TableSchema"]["Column"]
                self.assertEqual([column["Name"] for column in columns], ["depth", "temp ]"])
                self.assertEqual(columns[0]["HasUnit"], "http://qudt.org/vocab/unit/M")
                self.assertEqual(columns[0]["Subject"],
                                 ["reef", "http://qudt.org/vocab/unit/M", "https://example.org/b"])

    def test_the_entries_survive_a_rewrite_by_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in ("sample.png", "sample.jpg", "sample.pdf"):
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.described()
                self.write(path, md)
                self.exiftool("-overwrite_original", "-XMP-dc:Creator=Someone Else", path)
                md.set("dc:creator", ["Someone Else"])
                self.assertEqual(metacrud.read(path), md)
                md.set("qudt:hasUnit", ["unit:FT"], ("column", "depth"))
                metacrud.write(path, md)
                self.assertEqual(metacrud.read(path), md)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_an_rdf_reader_gets_statements_about_the_parts(self):
        rdflib = importlib.import_module("rdflib")
        packet = xmp.update_packet(None, self.described())
        graph = rdflib.Graph()
        graph.parse(data=ET.tostring(xmp.Packet.parse(packet).rdf), format="xml",
                    publicID="http://example.org/file")
        csvw = rdflib.Namespace("http://www.w3.org/ns/csvw#")
        qudt = rdflib.Namespace("http://qudt.org/schema/qudt/")
        column = next(graph.subjects(csvw["name"], rdflib.Literal("depth")))
        self.assertEqual(list(graph.objects(column, qudt.hasUnit)),
                         [rdflib.URIRef("http://qudt.org/vocab/unit/M")])
        schema = next(graph.objects(rdflib.URIRef("http://example.org/file"), csvw.tableSchema))
        container = next(graph.objects(schema, csvw.column))
        self.assertIn((container, rdflib.RDF.type, rdflib.RDF.Seq), graph)
        self.assertEqual(next(graph.objects(container, rdflib.RDF["_1"])), column)


class JpegExtendedTests(Base):
    """Metadata too large for one JPEG segment is divided as the XMP
    specification lays down (Part 3, "Extended XMP in JPEG")."""

    SIGNATURE = b"http://ns.adobe.com/xmp/extension/\x00"
    NOTE = "Extended XMP does not match the packet; not read"
    REFUSAL = "JPEG has Extended XMP that does not match the packet"
    BIG = "dc:description"

    def large(self, name="sample.jpg"):
        """A copy of a fixture given more metadata than a segment holds."""
        path = self.copy(name)
        md = self.fill(path)
        md.set(self.BIG, ["café ☃ <&> " * 20000])
        for number in range(40):
            md.set("local:k%d" % number, ["value %d " % number * 300])
        metacrud.write(path, md)
        return path, md

    def pieces(self, data):
        """(digest, whole length, offset, piece) of every extended segment,
        taken apart as the specification describes one."""
        out = []
        for marker, raw in jpeg_mod.parse_header(data)[0]:
            body = raw[4:]
            if marker == 0xE1 and body.startswith(self.SIGNATURE):
                rest = body[len(self.SIGNATURE):]
                length, offset = struct.unpack(">II", rest[32:40])
                out.append((rest[:32].decode("ascii"), length, offset, rest[40:]))
        return out

    def standard(self, data):
        """The standard packet's bytes."""
        packets = [jpeg_mod._xmp_of(s) for s in jpeg_mod.parse_header(data)[0]]
        return [p for p in packets if p is not None][0]

    def with_pieces(self, data, pieces):
        """The file with its extended segments replaced by others."""
        segments, rest = jpeg_mod.parse_header(data)
        out = [jpeg_mod.SOI]
        for segment in segments:
            if jpeg_mod._extension_of(segment) is None:
                out.append(segment[1])
            if jpeg_mod._xmp_of(segment) is not None:
                out.extend(self.piece_segment(*piece) for piece in pieces)
        return b"".join(out + [data[rest:]])

    def piece_segment(self, digest, length, offset, piece):
        payload = (self.SIGNATURE + digest.encode("ascii")
                   + struct.pack(">II", length, offset) + piece)
        return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload

    def test_large_metadata_round_trips(self):
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                path, md = self.large(name)
                back = metacrud.read(path)
                self.assertEqual(back, md)
                self.assertEqual(back.prefixes["ex"], "http://example.org/ns#")
                self.assertEqual(back.notes, [])
                self.assertNotIn("HasExtendedXMP", " ".join(e.key for e in back.entries))
                self.assertNotIn("http://ns.adobe.com/xmp/note/", back.prefixes.values())

    def test_image_and_other_segments_untouched(self):
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                before, rest_before = jpeg_mod.parse_header(rb(os.path.join(FIXTURES, name)))
                path, _ = self.large(name)
                data = rb(path)
                after, rest_after = jpeg_mod.parse_header(data)
                ours = [s for s in after if jpeg_mod._xmp_of(s) is not None
                        or jpeg_mod._extension_of(s) is not None]
                self.assertEqual([s for s in after if s not in ours], before)
                self.assertEqual(data[rest_after:],
                                 rb(os.path.join(FIXTURES, name))[rest_before:])

    def test_layout_follows_the_specification(self):
        path, _ = self.large()
        data = rb(path)
        pieces = self.pieces(data)
        self.assertGreater(len(pieces), 1)
        whole = b"".join(piece for _, _, _, piece in pieces)
        digest = hashlib.md5(whole).hexdigest().upper()
        offset = 0
        for named, length, at, piece in pieces:
            self.assertEqual((named, length, at), (digest, len(whole), offset))
            self.assertLessEqual(len(piece), 65458)
            offset += len(piece)
        standard = self.standard(data)
        self.assertLessEqual(len(standard), 65502)
        self.assertIn(b"<xmpNote:HasExtendedXMP>" + digest.encode("ascii"), standard)
        self.assertIn(b'xmlns:xmpNote="http://ns.adobe.com/xmp/note/"', standard)
        self.assertTrue(standard.startswith(b"<?xpacket begin"))
        self.assertTrue(whole.startswith(b"<x:xmpmeta"))
        self.assertNotIn(b"<?xpacket", whole)
        ET.fromstring(whole)

    def test_extended_segments_follow_the_standard_one(self):
        path, _ = self.large("sample_exif.jpg")
        segments = jpeg_mod.parse_header(rb(path))[0]
        kinds = ["standard" if jpeg_mod._xmp_of(s) is not None
                 else "extended" if jpeg_mod._extension_of(s) is not None else "other"
                 for s in segments]
        first = kinds.index("standard")
        count = kinds.count("extended")
        self.assertEqual(kinds[first + 1:first + 1 + count], ["extended"] * count)
        self.assertEqual(segments[first - 1][1][4:10], b"Exif\x00\x00")

    def test_largest_values_move_first(self):
        path, _ = self.large()
        data = rb(path)
        standard = self.standard(data)
        whole = b"".join(piece for _, _, _, piece in self.pieces(data))
        large = b"<dc:description>\n    <rdf:Alt>"      # the file's own, not a column's
        self.assertIn(large, whole)
        self.assertNotIn(large, standard)
        for small in (b"<dc:title>", b"<local:project>", b"<dc:creator>", b"<metacrud:scoped>"):
            self.assertIn(small, standard)
            self.assertNotIn(small, whole)

    def test_under_the_limit_is_one_segment_as_before(self):
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                path = self.copy(name)
                md = self.fill(path)
                data = rb(path)
                self.assertEqual(self.pieces(data), [])
                self.assertEqual(self.standard(data), xmp.update_packet(None, md))
                self.assertNotIn(b"xmpNote", data)

    def test_shrinking_returns_to_one_segment(self):
        small = self.copy("sample.jpg", "small.jpg")
        self.fill(small)
        path, md = self.large()
        md.set(self.BIG, ["Line one\nLine two\n\twith a tab and <xml> & \"quotes\" = signs"])
        for number in range(40):
            md.delete("local:k%d" % number)
        metacrud.write(path, md)
        self.assertEqual(self.pieces(rb(path)), [])
        self.assertNotIn(b"xmpNote", rb(path))
        self.assertEqual(metacrud.read(path), metacrud.read(small))
        self.assertEqual(len(rb(path)), len(rb(small)))

    def test_clearing_restores_the_file(self):
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                path, _ = self.large(name)
                self.assertEqual(self.run_cli("clear", path)[0], 0)
                self.assertEqual(rb(path), rb(os.path.join(FIXTURES, name)))

    def test_pieces_are_read_in_any_order_and_size(self):
        path, md = self.large()
        data = rb(path)
        pieces = self.pieces(data)
        digest, length = pieces[0][0], pieces[0][1]
        whole = b"".join(piece for _, _, _, piece in pieces)
        recut = [(digest, length, at, whole[at:at + 30001])
                 for at in range(0, length, 30001)]
        wb(path, self.with_pieces(data, list(reversed(recut))))
        back = metacrud.read(path)
        self.assertEqual(back, md)
        self.assertEqual(back.notes, [])

    def unsound_files(self):
        """(what is wrong, file content) for files whose extended segments
        do not answer to the standard packet."""
        path, _ = self.large()
        data = rb(path)
        pieces = self.pieces(data)
        digest, length, _, first = pieces[0]
        altered = [(digest, length, 0, first[:-1] + b"?")] + pieces[1:]
        longer = [(d, n + 1, at, piece) for d, n, at, piece in pieces]
        other = [("0" * 32, n, at, piece) for _, n, at, piece in pieces]
        plain = self.copy("sample.jpg", "plain.jpg")
        self.fill(plain)
        return [
            ("a piece altered", self.with_pieces(data, altered)),
            ("a piece missing", self.with_pieces(data, pieces[:-1])),
            ("the first piece missing", self.with_pieces(data, pieces[1:])),
            ("every piece missing", self.with_pieces(data, [])),
            ("a wrong length", self.with_pieces(data, longer)),
            ("another digest", self.with_pieces(data, other)),
            ("segments of another packet as well", self.with_pieces(data, pieces + other)),
            ("segments the packet does not name", self.with_pieces(rb(plain), pieces)),
        ]

    def test_segments_that_do_not_match_are_not_read(self):
        for wrong, content in self.unsound_files():
            with self.subTest(wrong):
                path = os.path.join(self.dir, "unsound.jpg")
                wb(path, content)
                md = metacrud.read(path)
                self.assertEqual(md.notes, [self.NOTE])
                self.assertEqual(md.get("dc:title"), TRICKY[0][1])
                self.assertEqual(md.get("local:project"), ["Apollo"])
                self.assertNotIn("HasExtendedXMP", " ".join(e.key for e in md.entries))
                code, out, err = self.run_cli("list", path)
                self.assertEqual(code, 0)
                self.assertIn("local:project", out)
                self.assertEqual(err, "metacrud: %s: %s\n" % (path, self.NOTE))

    def test_matching_segments_are_read_beside_strays(self):
        wrong, content = self.unsound_files()[6]
        path = os.path.join(self.dir, "unsound.jpg")
        wb(path, content)
        self.assertEqual(metacrud.read(path).get(self.BIG), ["caf\u00e9 \u2603 <&> " * 20000])

    def test_segments_without_a_packet_are_not_read(self):
        path, _ = self.large()
        segments, rest = jpeg_mod.parse_header(rb(path))
        kept = [s[1] for s in segments if jpeg_mod._xmp_of(s) is None]
        wb(path, b"".join([jpeg_mod.SOI] + kept + [rb(path)[rest:]]))
        md = metacrud.read(path)
        self.assertEqual((md.entries, md.notes), ([], [self.NOTE]))
        self.assertEqual(self.run_cli("set", path, "title=New")[2],
                         self.printed(path, self.REFUSAL))

    def test_a_file_with_such_segments_is_not_written_to(self):
        for wrong, content in self.unsound_files():
            for command in (["set", "title=New"], ["delete", "dc:title"], ["clear"]):
                with self.subTest(wrong, command=command[0]):
                    path = os.path.join(self.dir, "unsound.jpg")
                    wb(path, content)
                    code, out, err = self.run_cli(command[0], path, *command[1:])
                    self.assertNotEqual(code, 0)
                    self.assertEqual((out, err), ("", self.printed(path, self.REFUSAL)))
                    self.assertEqual(rb(path), content)
                    self.assertEqual(os.listdir(self.dir).count("unsound.jpg"), 1)
        with self.assertRaises(MetacrudError):
            metacrud.write(path, Metadata())

    def test_reads_extended_xmp_written_by_other_software(self):
        md = metacrud.read(os.path.join(FIXTURES, "sample_extended.jpg"))
        description = " ".join("word%d" % number for number in range(9000))
        self.assertEqual(md.get("dc:title"), ["Written by exiftool"])
        self.assertEqual(md.get("dc:subject"), ["one", "two"])
        self.assertEqual(md.get("dc:description"), [description])
        self.assertEqual(sorted(set(e.key for e in md.entries)),
                         ["dc:description", "dc:subject", "dc:title"])
        self.assertEqual(md.notes, [])

    def test_changes_extended_xmp_written_by_other_software(self):
        path = self.copy("sample_extended.jpg")
        before = metacrud.read(path)
        self.assertEqual(self.run_cli("set", path, "project=Apollo")[0], 0)
        after = metacrud.read(path)
        self.assertEqual(after.get("local:project"), ["Apollo"])
        self.assertEqual(after.get("dc:description"), before.get("dc:description"))
        self.assertGreater(len(self.pieces(rb(path))), 0)
        self.assertEqual(self.run_cli("delete", path, "dc:description")[0], 0)
        self.assertEqual(self.pieces(rb(path)), [])
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["one", "two"])

    def test_structures_of_other_software_survive_the_division(self):
        structure = (b'<xmpMM:History><rdf:Seq><rdf:li rdf:parseType="Resource">'
                     b"<stEvt:action>saved</stEvt:action></rdf:li></rdf:Seq></xmpMM:History>")
        packet = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
                  b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                  b'<rdf:Description rdf:about="" xmlns:xmpMM="http://ns.adobe.com/xap/1.0/mm/" '
                  b'xmlns:stEvt="http://ns.adobe.com/xap/1.0/sType/ResourceEvent#">'
                  + structure + b"</rdf:Description></rdf:RDF></x:xmpmeta>")
        path = self.copy("sample.jpg")
        data = rb(path)
        payload = jpeg_mod.XMP_HEADER + packet
        segment = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
        wb(path, data[:2] + segment + data[2:])
        md = metacrud.read(path)
        self.assertEqual(md.opaque, ["xmpMM:History"])
        md.set(self.BIG, ["z" * 150000])
        metacrud.write(path, md)
        back = metacrud.read(path)
        self.assertEqual(back, md)
        self.assertEqual(back.opaque, ["xmpMM:History"])
        self.assertIn(b"<stEvt:action>saved</stEvt:action>", self.standard(rb(path)))

    def test_a_packet_that_cannot_be_divided_is_refused(self):
        packet = xmp.Packet.parse(
            b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
            b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            b'dc:source="' + b"s" * 70000 + b'"/></rdf:RDF></x:xmpmeta>')
        with self.assertRaises(MetacrudError):
            xmp.partition(packet, jpeg_mod.MAX_PACKET)

    def test_partition_leaves_a_small_packet_whole(self):
        md = Metadata()
        md.set("dc:title", ["Small"])
        packet = xmp.Packet()
        packet.update(md)
        self.assertEqual(xmp.partition(packet, jpeg_mod.MAX_PACKET),
                         (xmp.update_packet(None, md), None))

    def test_notes_are_not_part_of_the_metadata(self):
        one, other = Metadata(), Metadata()
        one.notes.append(self.NOTE)
        self.assertEqual(one, other)
        self.assertEqual(one.copy().notes, [self.NOTE])

    def test_window_status_carries_the_note(self):
        path = os.path.join(self.dir, "unsound.jpg")
        wb(path, self.unsound_files()[0][1])
        editor = gui.MetadataEditor()
        editor.load(path)
        self.assertEqual(editor.load_status(),
                         "Stored as: %s  Note: %s" % (editor.storage, self.NOTE))
        editor.load(self.copy("sample.png"))
        self.assertEqual(editor.load_status(), "Stored as: " + editor.storage)


class GifTests(Base):
    """GIF: the XMP packet in its own application extension, as the XMP specification lays down."""

    SAMPLES = ("sample.gif", "sample_animated.gif")

    def blocks(self, path):
        return gif_mod.parse_blocks(rb(path))

    def test_only_the_xmp_block_is_added(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                head, before, rest = self.blocks(path)
                self.fill(path)
                new_head, after, new_rest = self.blocks(path)
                self.assertEqual((new_head, new_rest), (head, rest))
                added = [block for block in after if block not in before]
                self.assertEqual(len(added), 1)
                self.assertEqual([block for block in after if block in before], before)

    def test_block_is_laid_out_as_the_specification_says(self):
        path = self.copy("sample.gif")
        self.fill(path)
        block = [block for block in self.blocks(path)[1] if block.startswith(b"\x21\xff\x0bXMP DataXMP")]
        self.assertEqual(len(block), 1)
        trailer = block[0][-258:]
        self.assertEqual(trailer, bytes([1] + list(range(255, 0, -1)) + [0, 0]))
        packet = block[0][14:-258]
        self.assertNotIn(b"\x00", packet)
        self.assertTrue(packet.startswith(b"<?xpacket begin="))
        self.assertEqual(packet.decode("utf-8").count("<x:xmpmeta"), 1)

    def test_a_reader_that_does_not_know_xmp_steps_over_the_block(self):
        """Taking the packet's bytes as sub-block lengths ends at the block's terminator."""
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                data = rb(path)
                start = data.index(b"\x21\xff\x0bXMP DataXMP")
                pos = start + 2
                while data[pos]:
                    pos += 1 + data[pos]
                block = [block for block in self.blocks(path)[1] if block.startswith(data[start:start + 14])]
                self.assertEqual(pos + 1, start + len(block[0]))

    def test_block_goes_after_the_loop_count_of_an_animation(self):
        path = self.copy("sample_animated.gif")
        first = self.blocks(path)[1][0]
        self.assertTrue(first.startswith(b"\x21\xff\x0bNETSCAPE2.0"))
        self.fill(path)
        after = self.blocks(path)[1]
        self.assertEqual(after[0], first)
        self.assertTrue(after[1].startswith(b"\x21\xff\x0bXMP DataXMP"))

    def test_block_is_replaced_where_it_is(self):
        path = self.copy("sample_animated.gif")
        head, blocks, rest = self.blocks(path)
        self.fill(path)
        ours = self.blocks(path)[1][1]
        wb(path, head + b"".join(blocks[:-1] + [ours, blocks[-1]]) + rest)
        md = metacrud.read(path)
        md.set("dc:title", ["Moved"])
        metacrud.write(path, md)
        after = self.blocks(path)[1]
        self.assertEqual(len(after), len(blocks) + 1)
        self.assertTrue(after[-2].startswith(b"\x21\xff\x0bXMP DataXMP"))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Moved"])

    def test_bytes_after_the_trailer_are_kept(self):
        path = self.copy("sample.gif")
        wb(path, rb(path) + b"appended by something else")
        original = rb(path)
        self.fill(path)
        self.assertTrue(rb(path).endswith(b"\x3bappended by something else"))
        md = metacrud.read(path)
        md.clear()
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)

    def test_gif_87a_is_marked_as_89a_and_the_user_is_told(self):
        path = self.copy("sample_87a.gif")
        before = rb(path)
        self.assertEqual(before[:6], b"GIF87a")
        self.assertEqual(metacrud.read(path).entries, [])
        self.assertEqual(metacrud.write(path, Metadata()), [])
        self.assertEqual(rb(path), before)
        code, out, err = self.run_cli("set", path, "dc:title=x")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err, "metacrud: %s: GIF 87a file marked as GIF 89a\n" % path)
        self.assertEqual(metacrud.read(path).get("dc:title"), ["x"])
        head, blocks, rest = self.blocks(path)
        old_head, old_blocks, old_rest = gif_mod.parse_blocks(before)
        self.assertEqual(head, b"GIF89a" + old_head[6:])
        self.assertEqual([b for b in blocks if b"XMP DataXMP" not in b], old_blocks)
        self.assertEqual(rest, old_rest)

    def test_a_marked_gif_stays_89a_and_nothing_more_is_said(self):
        path = self.copy("sample_87a.gif")
        md = Metadata()
        md.set("dc:title", ["x"])
        self.assertEqual(metacrud.write(path, md), ["GIF 87a file marked as GIF 89a"])
        md.set("dc:title", ["y"])
        self.assertEqual(metacrud.write(path, md), [])
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        original = rb(os.path.join(FIXTURES, "sample_87a.gif"))
        self.assertEqual(rb(path), b"GIF89a" + original[6:])

    def test_a_write_to_a_gif_89a_says_nothing(self):
        path = self.copy("sample.gif")
        self.assertEqual(self.run_cli("set", path, "dc:title=x"), (0, "", ""))

    def test_the_window_logic_passes_the_note_on(self):
        editor = gui.MetadataEditor()
        editor.load(self.copy("sample_87a.gif"))
        editor.add("dc:title", "x")
        notes = editor.save()
        self.assertEqual(editor.saved_status(notes),
                         "Saved.  Note: GIF 87a file marked as GIF 89a")
        self.assertEqual(editor.saved_status(editor.save()), "Saved.")

    def test_damaged_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample_animated.gif"))
        filled = self.copy("sample.gif")
        self.fill(filled)
        data = rb(filled)
        at = data.index(b"XMP DataXMP") + 11
        end = at + data[at:].index(bytes([1, 255, 254]))
        cases = {"no trailer": whole[:-1], "cut in an image": whole[:len(whole) // 2],
                 "cut in the header": whole[:9],
                 "unknown block": whole[:-1] + b"\x99\x3b",
                 "xmp block without its trailer": data[:end] + b"\x00" + data[end + 258:]}
        for label, content in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "damaged.gif")
                wb(path, content)
                with self.assertRaises(MetacrudError):
                    metacrud.read(path)
                with self.assertRaises(MetacrudError):
                    self.fill(path)
                self.assertEqual(rb(path), content)


class WebpTests(Base):
    """WebP: the XMP packet in an 'XMP ' chunk, announced in the 'VP8X' chunk."""

    SIMPLE = ("sample.webp", "sample_lossless.webp")
    EXTENDED = ("sample_exif.webp", "sample_animated.webp")

    def chunks(self, path):
        return webp_mod.parse_chunks(rb(path))[0]

    def flags(self, path):
        first = self.chunks(path)[0]
        self.assertEqual(first[0], b"VP8X")
        return webp_mod.payload(first)[0]

    def test_only_the_xmp_chunk_is_added_and_announced(self):
        for name in self.EXTENDED:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.chunks(path)
                self.assertEqual(self.flags(path) & 0x04, 0)
                self.fill(path)
                after = self.chunks(path)
                self.assertEqual(after[1:-1], before[1:])
                self.assertEqual(after[-1][0], b"XMP ")
                self.assertEqual(self.flags(path), webp_mod.payload(before[0])[0] | 0x04)
                self.assertEqual(webp_mod.payload(after[0])[1:], webp_mod.payload(before[0])[1:])

    def test_riff_length_and_padding_are_right(self):
        for name in self.SIMPLE + self.EXTENDED:
            for title in ("odd", "even"):
                with self.subTest(file=name, title=title):
                    path = self.copy(name)
                    md = metacrud.read(path)
                    md.set("dc:title", [title])
                    metacrud.write(path, md)
                    data = rb(path)
                    self.assertEqual(struct.unpack("<I", data[4:8])[0], len(data) - 8)
                    self.assertEqual(len(data) % 2, 0)
                    packet = webp_mod.payload(self.chunks(path)[-1])
                    self.assertTrue(packet.startswith(b"<?xpacket begin="))
                    self.assertTrue(packet.rstrip().endswith(b"<?xpacket end=\"w\"?>"))

    def test_simple_file_gets_a_vp8x_chunk_of_its_own_image(self):
        expected = {"sample.webp": (64, 48, 0), "sample_lossless.webp": (80, 74, 0x10)}
        for name in self.SIMPLE:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.chunks(path)
                self.assertEqual(len(before), 1)
                self.fill(path)
                after = self.chunks(path)
                self.assertEqual([code for code, _ in after], [b"VP8X", before[0][0], b"XMP "])
                self.assertEqual(after[1], before[0])
                content = webp_mod.payload(after[0])
                width = int.from_bytes(content[4:7], "little") + 1
                height = int.from_bytes(content[7:10], "little") + 1
                self.assertEqual((width, height, content[0] & ~0x04), expected[name])
                self.assertEqual(content[1:4], b"\x00\x00\x00")

    def test_clearing_gives_back_a_file_that_had_vp8x(self):
        for name in self.EXTENDED:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.fill(path)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(rb(path), original)

    def test_clearing_a_simple_file_leaves_the_vp8x_chunk(self):
        for name in self.SIMPLE:
            with self.subTest(file=name):
                path = self.copy(name)
                image = self.chunks(path)[0]
                self.fill(path)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                after = self.chunks(path)
                self.assertEqual([code for code, _ in after], [b"VP8X", image[0]])
                self.assertEqual(after[1], image)
                self.assertEqual(self.flags(path) & 0x04, 0)
                again = rb(path)
                self.fill(path)
                self.run_cli("clear", path)
                self.assertEqual(rb(path), again)

    def test_chunk_is_replaced_where_it_is(self):
        path = self.copy("sample_exif.webp")
        self.fill(path)
        chunks = self.chunks(path)
        moved = [chunks[0], chunks[1], chunks[3], chunks[2]]
        body = b"WEBP" + b"".join(raw for _, raw in moved)
        wb(path, b"RIFF" + struct.pack("<I", len(body)) + body)
        md = metacrud.read(path)
        md.set("dc:title", ["Moved"])
        metacrud.write(path, md)
        after = self.chunks(path)
        self.assertEqual([code for code, _ in after], [b"VP8X", b"VP8 ", b"XMP ", b"EXIF"])
        self.assertEqual(after[3], chunks[2])
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Moved"])

    def test_bytes_after_the_container_are_kept(self):
        path = self.copy("sample_exif.webp")
        wb(path, rb(path) + b"appended by something else")
        original = rb(path)
        self.fill(path)
        data = rb(path)
        self.assertTrue(data.endswith(b"appended by something else"))
        self.assertEqual(struct.unpack("<I", data[4:8])[0], len(data) - 8 - 26)
        self.run_cli("clear", path)
        self.assertEqual(rb(path), original)

    def test_damaged_and_unknown_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample_exif.webp"))
        simple = rb(os.path.join(FIXTURES, "sample.webp"))
        lossless = rb(os.path.join(FIXTURES, "sample_lossless.webp"))
        cases = {"cut short": whole[:-5],
                 "cut in a chunk header": whole[:4] + struct.pack("<I", 26) + whole[8:34],
                 "no chunks": b"RIFF" + struct.pack("<I", 4) + b"WEBP",
                 "lossy image without its start code": simple[:23] + b"\x00" + simple[24:],
                 "lossless image without its signature": lossless[:20] + b"\x00" + lossless[21:],
                 "unknown first chunk": simple[:12] + b"ABCD" + simple[16:]}
        for label, content in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "damaged.webp")
                wb(path, content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("metacrud: %s: WebP " % path), err)
                self.assertEqual(rb(path), content)

    def test_other_riff_files_are_not_taken_for_webp(self):
        path = os.path.join(self.dir, "sound.webp")
        wb(path, b"RIFF" + struct.pack("<I", 4) + b"WAVE")
        with self.assertRaises(MetacrudError):
            metacrud.read(path)


class TiffTests(Base):
    """TIFF: the XMP packet in tag 700 of the first directory, added at the end of the file."""

    SAMPLES = ("sample.tif", "sample_be.tif", "sample_pages.tif")

    def layout(self, data):
        """The byte order, first directory and packet span of a TIFF."""
        order = tiff_mod.byte_order(data)
        directory = tiff_mod.first_directory(data, order)
        return order, directory, tiff_mod.packet_span(data, order, directory)

    def tags(self, data):
        order, directory, _ = self.layout(data)
        return [struct.unpack(order + "H", entry[:2])[0] for entry in directory.entries]

    def test_nothing_in_the_file_moves(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.fill(path)
                data = rb(path)
                self.assertEqual(data[:4], original[:4])
                self.assertEqual(data[8:len(original)], original[8:])
                order, directory, span = self.layout(data)
                self.assertGreaterEqual(span[0], len(original))
                self.assertEqual(directory.end, len(data))
                self.assertEqual(directory.offset % 2, 0)

    def test_directory_copy_differs_in_tag_700_alone(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                order, before, _ = self.layout(rb(path))
                self.fill(path)
                data = rb(path)
                _, after, span = self.layout(data)
                ours = struct.pack(order + "HHII", 700, 1, span[1] - span[0], span[0])
                self.assertEqual([e for e in after.entries if e != ours], before.entries)
                self.assertEqual(after.following, before.following)
                self.assertEqual(self.tags(data), sorted(self.tags(data)))
                self.assertTrue(data[span[0]:span[1]].startswith(b"<?xpacket begin="))

    def test_file_does_not_grow_with_edits(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                once = rb(path)
                for title in ("one", "two", "three"):
                    md = metacrud.read(path)
                    md.set("dc:title", [title])
                    metacrud.write(path, md)
                self.fill(path)
                self.assertEqual(rb(path), once)

    def test_a_deleted_value_is_gone_from_the_file(self):
        path = self.copy("sample.tif")
        self.assertEqual(self.run_cli("set", path, "dc:title=Confidential draft")[0], 0)
        self.assertIn(b"Confidential draft", rb(path))
        self.assertEqual(self.run_cli("set", path, "dc:title=Public")[0], 0)
        self.assertNotIn(b"Confidential draft", rb(path))

    def test_clearing_leaves_a_directory_without_the_tag(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                order, before, _ = self.layout(original)
                self.fill(path)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                data = rb(path)
                _, after, span = self.layout(data)
                self.assertIsNone(span)
                self.assertEqual(after.entries, before.entries)
                self.assertEqual(data[8:len(original)], original[8:])
                self.assertEqual(len(data), len(original) + len(original) % 2
                                 + before.end - before.offset)
                self.fill(path)
                self.run_cli("clear", path)
                self.assertEqual(rb(path), data)

    def test_a_packet_elsewhere_in_the_file_is_blanked(self):
        """As other software leaves it: the packet before the image, the directory not last."""
        path = self.copy("sample.tif")
        original = rb(path)
        order, directory, _ = self.layout(original)
        packet = b"<?xpacket begin='' id='W5M0MpCehiHzreSzNTczkc9d'?><x:xmpmeta xmlns:x='adobe:ns:meta/'>" \
                 b"<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>" \
                 b"<rdf:Description rdf:about='' xmlns:pdf='http://ns.adobe.com/pdf/1.3/' " \
                 b"pdf:Producer='Other software'/></rdf:RDF></x:xmpmeta><?xpacket end='w'?>"
        at = len(original)
        entry = struct.pack(order + "HHII", 700, 7, len(packet), at + 200)
        table = struct.pack(order + "H", len(directory.entries) + 1) \
            + b"".join(directory.entries + [entry]) + directory.following
        wb(path, original[:4] + struct.pack(order + "I", at) + original[8:] + table
           + b"\x00" * (200 - len(table)) + packet + b"tail")
        foreign = rb(path)
        self.assertEqual(metacrud.read(path).get("pdf:Producer"), ["Other software"])
        self.assertEqual(self.run_cli("set", path, "dc:title=x")[0], 0)
        data = rb(path)
        self.assertEqual(data[8:at + 200], foreign[8:at + 200])
        self.assertEqual(data[at + 200:at + 200 + len(packet)], b"\x00" * len(packet))
        self.assertEqual(data.count(b"Other software"), 1)
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.get("pdf:Producer")), (["x"], ["Other software"]))

    def test_other_pages_are_reached_as_before(self):
        path = self.copy("sample_pages.tif")
        original = rb(path)
        order, before, _ = self.layout(original)
        second = struct.unpack(order + "I", before.following)[0]
        self.assertNotEqual(second, 0)
        self.fill(path)
        data = rb(path)
        _, after, _ = self.layout(data)
        self.assertEqual(struct.unpack(order + "I", after.following)[0], second)
        self.assertEqual(data[second:len(original)], original[second:])

    def test_camera_raw_and_mislabeled_files_are_not_taken_for_tiff(self):
        data = rb(os.path.join(FIXTURES, "sample.tif"))
        for name in ("photo.nef", "photo.dng", "photo.cr2", "photo.txt", "photo"):
            with self.subTest(name):
                path = os.path.join(self.dir, name)
                wb(path, data)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertTrue(err.startswith("metacrud: unsupported format: "), err)
                self.assertEqual(rb(path), data)
        path = os.path.join(self.dir, "upper.TIFF")
        wb(path, data)
        self.assertEqual(self.run_cli("set", path, "dc:title=x"), (0, "", ""))

    def test_bigtiff_damaged_and_unreadable_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.tif"))
        filled = self.copy("sample.tif")
        self.fill(filled)
        data = rb(filled)
        order, directory, span = self.layout(data)
        place = directory.offset + 2 + 12 * self.tags(data).index(700)
        cases = {
            "BigTIFF": (b"II\x2b\x00\x08\x00\x00\x00" + whole[8:], "BigTIFF files are not supported"),
            "directory beyond the end": (whole[:4] + struct.pack("<I", len(whole)) + whole[8:],
                                         "TIFF is truncated or damaged"),
            "directory in the header": (whole[:4] + struct.pack("<I", 4) + whole[8:],
                                        "TIFF is truncated or damaged"),
            "cut in the directory": (whole[:60], "TIFF is truncated or damaged"),
            "no entries": (whole[:8] + b"\x00\x00" + whole[10:], "TIFF is truncated or damaged"),
            "packet beyond the end": (data[:place + 4] + struct.pack("<I", len(data)) + data[place + 8:],
                                      "TIFF holds XMP that cannot be read"),
            "packet of another type": (data[:place + 2] + struct.pack("<H", 3) + data[place + 4:],
                                       "TIFF holds XMP that cannot be read"),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "damaged.tif")
                wb(path, content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual((out, err), ("", self.printed(path, message)))
                self.assertEqual(rb(path), content)


class SvgTests(Base):
    """SVG: the XMP packet in the <metadata> element of the outer <svg>, the drawing untouched."""

    SAMPLES = ("sample.svg", "sample_inkscape.svg")
    PLAIN = ('<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4">'
             '<rect width="4" height="4"/></svg>\n')

    def write(self, name, content):
        path = os.path.join(self.dir, name)
        wb(path, content)
        return path

    def titled(self, path, title="x"):
        md = metacrud.read(path)
        md.set("dc:title", [title])
        metacrud.write(path, md)

    def test_metadata_element_is_added_as_the_first_child(self):
        path = self.copy("sample.svg")
        original = rb(path).decode("utf-8")
        self.fill(path)
        text = rb(path).decode("utf-8")
        at = original.index("viewBox=\"0 0 64 48\">") + len("viewBox=\"0 0 64 48\">")
        self.assertEqual(text[:at], original[:at])
        self.assertTrue(text.endswith(original[at:]))
        added = text[at:len(text) - len(original[at:])]
        self.assertTrue(added.startswith("\n<metadata>\n<?xpacket begin="))
        self.assertTrue(added.endswith("<?xpacket end=\"w\"?>\n</metadata>"))
        root = ET.fromstring(rb(path))
        self.assertEqual(root[0].tag, "{http://www.w3.org/2000/svg}metadata")
        self.assertEqual(root[0][0].tag, "{adobe:ns:meta/}xmpmeta")

    def test_packet_goes_into_the_metadata_element_there_is(self):
        path = self.copy("sample_inkscape.svg")
        original = rb(path).decode("utf-8")
        self.fill(path)
        text = rb(path).decode("utf-8")
        at = original.index("id=\"metadata5\">") + len("id=\"metadata5\">")
        self.assertEqual(text[:at], original[:at])
        self.assertTrue(text.endswith(original[at:]))
        self.assertEqual(text.count("<metadata"), 1)
        work = ET.fromstring(rb(path)).find(
            ".//{http://creativecommons.org/ns#}Work/{http://purl.org/dc/elements/1.1/}title")
        self.assertEqual(work.text, "Title kept by Inkscape")
        self.assertEqual(metacrud.read(path).get("dc:title"), TRICKY[0][1])

    def test_packet_is_replaced_where_it_is(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                once = rb(path)
                self.titled(path, "Another")
                self.assertEqual(rb(path).count(b"<?xpacket begin="), 1)
                self.fill(path)
                self.assertEqual(rb(path), once)

    def test_encoding_mark_and_line_endings_are_kept(self):
        text = rb(os.path.join(FIXTURES, "sample.svg")).decode("utf-8")
        utf16 = text.replace('encoding="UTF-8"', 'encoding="UTF-16"')
        cases = {
            "utf-8 with a mark": (b"\xef\xbb\xbf", "utf-8", text),
            "utf-16 little endian": (b"\xff\xfe", "utf-16-le", utf16),
            "utf-16 big endian": (b"\xfe\xff", "utf-16-be", utf16),
            "crlf": (b"", "utf-8", text.replace("\n", "\r\n")),
            "no declaration": (b"", "utf-8", text.split("\n", 1)[1]),
        }
        for label, (mark, encoding, content) in cases.items():
            with self.subTest(label):
                original = mark + content.encode(encoding)
                path = self.write("kept.svg", original)
                md = self.fill(path)
                data = rb(path)
                self.assertTrue(data.startswith(mark))
                filled = data[len(mark):].decode(encoding)
                self.assertIn("<metadata>", filled)
                self.assertEqual("\r\n" in content, "\r\n" in filled)
                self.assertEqual(filled.count("\n") - filled.count("\r\n"),
                                 0 if "\r\n" in content else filled.count("\n"))
                self.assertEqual(metacrud.read(path), md)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(rb(path), original)

    def test_an_encoding_that_cannot_hold_the_packet_is_refused(self):
        content = ('<?xml version="1.0" encoding="ISO-8859-1"?>\n' + self.PLAIN).encode("latin-1")
        path = self.write("latin.svg", content)
        self.assertEqual(metacrud.read(path).entries, [])
        code, out, err = self.run_cli("set", path, "dc:title=x")
        self.assertNotEqual(code, 0)
        self.assertEqual((out, err), ("", self.printed(
            path, "SVG's encoding (ISO-8859-1) cannot hold this metadata")))
        self.assertEqual(rb(path), content)

    def test_prefixed_outer_element_gets_a_prefixed_metadata_element(self):
        content = ('<s:svg xmlns:s="http://www.w3.org/2000/svg" width="4" height="4">'
                   '<s:rect width="4" height="4"/></s:svg>').encode("utf-8")
        path = self.write("prefixed.svg", content)
        self.titled(path)
        self.assertIn(b'height="4">\n<s:metadata>\n<?xpacket', rb(path))
        self.assertEqual(ET.fromstring(rb(path))[0].tag, "{http://www.w3.org/2000/svg}metadata")
        self.run_cli("clear", path)
        self.assertEqual(rb(path), content)

    def test_empty_metadata_element_is_opened(self):
        content = self.PLAIN.replace("<rect", '<metadata id="m" /><rect').encode("utf-8")
        path = self.write("empty.svg", content)
        self.titled(path)
        text = rb(path).decode("utf-8")
        self.assertIn('<metadata id="m"><?xpacket begin=', text)
        self.assertIn('<?xpacket end="w"?></metadata><rect', text)
        self.assertEqual(metacrud.read(path).get("dc:title"), ["x"])
        self.run_cli("clear", path)
        self.assertEqual(rb(path), content.replace(b'<metadata id="m" />',
                                                   b'<metadata id="m"></metadata>'))

    def test_a_packet_without_its_wrapper_is_read_and_replaced(self):
        bare = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
                'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description '
                'rdf:about="" xmlns:pdf="http://ns.adobe.com/pdf/1.3/" pdf:Producer="Other"/>'
                '</rdf:RDF></x:xmpmeta>')
        content = self.PLAIN.replace("<rect", "<metadata> %s <!-- kept --></metadata><rect" % bare)
        path = self.write("bare.svg", content.encode("utf-8"))
        self.assertEqual(metacrud.read(path).get("pdf:Producer"), ["Other"])
        self.titled(path)
        text = rb(path).decode("utf-8")
        self.assertEqual(text.count("xmpmeta xmlns"), 1)
        self.assertIn("<metadata> <?xpacket begin=", text)
        self.assertIn('<?xpacket end="w"?> <!-- kept --></metadata><rect', text)
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.get("pdf:Producer")), (["x"], ["Other"]))

    def test_a_file_inkscape_saved_is_read_and_changed(self):
        """Inkscape moves the packet's namespace declarations up to the <svg> element."""
        path = self.copy("sample_inkscape_saved.svg")
        original = rb(path).decode("utf-8")
        start, end = original.index("<?xpacket begin"), original.index("<?xpacket end")
        self.assertNotIn("xmlns:", original[start:end])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["Saved by Inkscape \u2014 caf\u00e9"])
        self.assertEqual(md.get("dc:creator"), ["Jane Doe", "Bob Roe"])
        self.assertEqual(md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])
        md.set("dc:subject", ["added"])
        metacrud.write(path, md)
        text = rb(path).decode("utf-8")
        self.assertEqual(text[:start], original[:start])
        self.assertTrue(text.endswith(original[original.index("?>", end) + 2:]))
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(ET.fromstring(rb(path)).tag, "{http://www.w3.org/2000/svg}svg")

    def test_declarations_around_a_packet_do_not_displace_its_own(self):
        packet = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description rdf:about="" '
                  'xmlns:p="http://example.org/inner#" p:kept="inner"/></rdf:RDF></x:xmpmeta>')
        content = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://example.org/other" '
                   "xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>"
                   '<metadata xmlns:p="http://example.org/outer#">%s</metadata></svg>' % packet)
        path = self.write("declared.svg", content.encode("utf-8"))
        md = metacrud.read(path)
        self.assertEqual(md.get("p:kept"), ["inner"])
        self.assertEqual(md.prefixes["p"], "http://example.org/inner#")

    def test_the_nearer_of_two_declarations_around_a_packet_is_used(self):
        packet = ('<x:xmpmeta><rdf:RDF><rdf:Description rdf:about="" p:kept="near"/>'
                  '</rdf:RDF></x:xmpmeta>')
        content = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="adobe:ns:meta/" '
                   'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
                   'xmlns:p="http://example.org/far#" xmlns:unused="http://example.org/unused#">'
                   '<metadata xmlns:p="http://example.org/near#">%s</metadata></svg>' % packet)
        path = self.write("nearer.svg", content.encode("utf-8"))
        md = metacrud.read(path)
        self.assertEqual(md.get("p:kept"), ["near"])
        self.assertEqual(md.prefixes["p"], "http://example.org/near#")
        self.titled(path)
        self.assertNotIn(b"unused", rb(path)[rb(path).index(b"<?xpacket"):])

    def test_only_the_outer_elements_own_metadata_is_used(self):
        inner = '<g><metadata>not ours</metadata><svg><metadata>nor this</metadata></svg></g>'
        tricky = ('<?xml version="1.0"?>\n<!DOCTYPE svg [ <!ENTITY gt2 "a > b"> ]>\n'
                  '<!-- <svg> --><?pi <svg>?>\n'
                  '<svg xmlns="http://www.w3.org/2000/svg" data-a="x > y" data-b=\'/>\'>'
                  '<![CDATA[<metadata>]]>%s<rect width="4" height="4"/></svg>\n' % inner)
        path = self.write("tricky.svg", tricky.encode("utf-8"))
        self.assertEqual(metacrud.read(path).entries, [])
        self.titled(path)
        text = rb(path).decode("utf-8")
        self.assertIn("data-b='/>'>\n<metadata>\n<?xpacket begin=", text)
        self.assertIn(inner, text)
        self.run_cli("clear", path)
        self.assertEqual(rb(path), tricky.encode("utf-8"))

    def test_title_and_desc_are_left_alone(self):
        path = self.copy("sample.svg")
        self.titled(path, "From metacrud")
        root = ET.fromstring(rb(path))
        self.assertEqual(root.find("{http://www.w3.org/2000/svg}title").text, "Sample drawing")
        self.assertEqual(metacrud.read(path).get("dc:description"), [])

    def test_files_that_are_not_svg_or_not_well_formed_are_refused(self):
        import gzip
        whole = rb(os.path.join(FIXTURES, "sample.svg"))
        begun = self.PLAIN.replace("<rect", '<metadata><?xpacket begin="" id="x"?></metadata><rect')
        cases = {
            "not well formed": (whole.replace(b"</svg>", b""), "SVG is not well-formed XML"),
            "another document": (b"<html xmlns='http://www.w3.org/1999/xhtml'/>", "not an SVG file"),
            "svg in no namespace": (b"<svg><rect/></svg>", "not an SVG file"),
            "empty": (b'<svg xmlns="http://www.w3.org/2000/svg"/>', "SVG is empty"),
            "compressed": (gzip.compress(whole), "SVG is not well-formed XML"),
            "not in its encoding": (b'<?xml version="1.0" encoding="no-such"?>' + whole[39:],
                                    "SVG is not well-formed XML"),
            "packet begun and not ended": (begun.encode("utf-8"), "SVG holds XMP that cannot be read"),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = self.write("refused.svg", content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("metacrud: %s: %s" % (path, message)), err)
                self.assertEqual(rb(path), content)


class NotebookTests(Base):
    """Jupyter notebooks: title and authors in the notebook's own fields, the rest in one member."""

    def notebook(self, path):
        return json.loads(rb(path).decode("utf-8-sig"))

    def variant(self, change, name="variant.ipynb", **layout):
        """The sample with its parsed form changed by a function and written out again."""
        notebook = self.notebook(os.path.join(FIXTURES, "sample.ipynb"))
        change(notebook)
        path = os.path.join(self.dir, name)
        wb(path, json.dumps(notebook, ensure_ascii=False, **layout).encode("utf-8"))
        return path

    def outside_metadata(self, path):
        text = rb(path).decode("utf-8")
        start, end = notebook_mod.metadata_span(text)
        return text[:start], text[end:]

    def test_title_and_authors_are_the_notebooks_own(self):
        path = self.copy("sample.ipynb")
        self.fill(path)
        metadata = self.notebook(path)["metadata"]
        self.assertEqual(metadata["title"], TRICKY[0][1][0])
        self.assertEqual(metadata["authors"], [{"name": "Jane Doe"}, {"name": "Bob Roe"}])
        ours = metadata["metacrud"]
        self.assertNotIn("dc:title", ours)
        self.assertNotIn("dc:creator", ours)
        self.assertEqual(ours["dc:subject"], ["sales", "finance", "north-west"])
        columns = ours["csvw:tableSchema"]["csvw:column"]["@list"]
        self.assertEqual(columns[0]["csvw:name"], "air_temp")
        self.assertEqual(columns[0]["qudt:hasUnit"], {"@id": "unit:DEG_C"})
        self.assertEqual(ours["@context"]["ex"], "http://example.org/ns#")
        self.assertEqual(ours["@context"]["@vocab"], "urn:metacrud:local/")

    def test_the_plain_form_holds_every_full_key(self):
        path = self.copy("sample.ipynb")
        md = self.fill(path)
        metacrud.write(path, md, json_form="plain", keep_form=False)
        self.assertEqual(metacrud.read(path), md)
        metadata = self.notebook(path)["metadata"]
        self.assertEqual(metadata["title"], TRICKY[0][1][0])
        entries = metadata["metacrud"]["entries"]
        self.assertNotIn("dc:title", entries)
        self.assertNotIn("dc:creator", entries)
        self.assertEqual(entries["dc:subject"], ["sales", "finance", "north-west"])
        self.assertEqual(entries["column[air_temp].qudt:hasUnit"], ["unit:DEG_C"])
        self.assertEqual(metadata["metacrud"]["prefixes"]["ex"], "http://example.org/ns#")
        self.assertEqual(sorted(metadata["metacrud"]), ["entries", "prefixes"])

    def test_a_notebook_keeps_the_form_it_has(self):
        path = self.copy("former_sample.ipynb")
        self.assertEqual(sorted(self.notebook(path)["metadata"]["im" + "print"]),
                         ["entries", "prefixes"])
        self.assertEqual(self.run_cli("set", path, "dc:subject=x"), (0, "", ""))
        ours = self.notebook(path)["metadata"]["metacrud"]
        self.assertEqual(ours["entries"], {"local:project": ["Apollo"], "dc:subject": ["x"]})
        self.assertEqual(self.run_cli("set", path, "--json-form", "json-ld", "dc:subject=y"),
                         (0, "", ""))
        ours = self.notebook(path)["metadata"]["metacrud"]
        self.assertEqual((ours["project"], ours["dc:subject"]), ("Apollo", "y"))
        self.assertEqual(self.run_cli("set", path, "--json-form", "plain", "dc:subject=z"),
                         (0, "", ""))
        self.assertEqual(self.notebook(path)["metadata"]["metacrud"]["entries"],
                         {"local:project": ["Apollo"], "dc:subject": ["z"]})

    def test_only_the_metadata_object_changes(self):
        path = self.copy("sample.ipynb")
        before = self.outside_metadata(path)
        kept = {key: value for key, value in self.notebook(path)["metadata"].items()}
        self.fill(path)
        self.assertEqual(self.outside_metadata(path), before)
        metadata = self.notebook(path)["metadata"]
        self.assertEqual({key: metadata[key] for key in kept}, kept)
        self.assertEqual(list(metadata), sorted(metadata))

    def test_a_title_alone_needs_no_member_of_ours(self):
        path = self.copy("sample.ipynb")
        self.assertEqual(self.run_cli("set", path, "dc:title=Only a title", "dc:creator=Jane"),
                         (0, "", ""))
        metadata = self.notebook(path)["metadata"]
        self.assertNotIn("metacrud", metadata)
        self.assertEqual(metadata["title"], "Only a title")
        self.assertEqual(self.run_cli("set", path, "dc:subject=x"), (0, "", ""))
        self.assertEqual(self.notebook(path)["metadata"]["metacrud"],
                         {"@context": {"@vocab": "urn:metacrud:local/",
                                       "dc": "http://purl.org/dc/elements/1.1/"},
                          "@id": "", "dc:subject": "x"})
        self.assertEqual(self.run_cli("delete", path, "dc:subject"), (0, "", ""))
        self.assertNotIn("metacrud", self.notebook(path)["metadata"])

    def given_authors(self, notebook):
        notebook["metadata"]["title"] = "Already titled"
        notebook["metadata"]["authors"] = [
            {"name": "Jane Doe", "orcid": "0000-0001-2345-6789"}, {"name": "Bob Roe"}]

    def test_title_and_authors_other_software_wrote_are_read(self):
        path = self.variant(self.given_authors, indent=1, sort_keys=True)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["Already titled"])
        self.assertEqual(md.get("dc:creator"), ["Jane Doe", "Bob Roe"])
        before = rb(path)
        metacrud.write(path, md)
        self.assertEqual(rb(path), before)

    def test_an_author_with_more_than_a_name_is_kept_as_it_is(self):
        path = self.variant(self.given_authors, indent=1, sort_keys=True)
        md = metacrud.read(path)
        md.set("dc:creator", ["Ann New", "Jane Doe"])
        metacrud.write(path, md)
        self.assertEqual(self.notebook(path)["metadata"]["authors"],
                         [{"name": "Ann New"},
                          {"name": "Jane Doe", "orcid": "0000-0001-2345-6789"}])
        self.assertEqual(self.run_cli("delete", path, "dc:creator"), (0, "", ""))
        self.assertNotIn("authors", self.notebook(path)["metadata"])

    def test_the_files_own_layout_is_kept(self):
        layouts = {
            "one space": ({"indent": 1, "sort_keys": True}, b"\n", b""),
            "two spaces": ({"indent": 2, "sort_keys": True}, b"\n", b""),
            "tabs": ({"indent": "\t", "sort_keys": True}, b"\n", b""),
            "one line": ({"sort_keys": True}, b"\n", b""),
            "crlf": ({"indent": 1, "sort_keys": True}, b"\r\n", b""),
            "byte-order mark": ({"indent": 1, "sort_keys": True}, b"\n", b"\xef\xbb\xbf"),
            "members not in order": ({"indent": 1}, b"\n", b""),
        }
        for label, (layout, newline, mark) in layouts.items():
            with self.subTest(label):
                path = self.variant(self.given_authors, **layout)
                original = mark + rb(path).replace(b"\n", newline)
                wb(path, original)
                md = metacrud.read(path)
                md.set("dc:subject", ["a", "b"])
                md.set("dc:title", ["Changed"])
                metacrud.write(path, md)
                data = rb(path)
                self.assertTrue(data.startswith(mark))
                self.assertEqual(data.count(b"\n"), data.count(newline))
                self.assertEqual(self.notebook(path)["metadata"]["metacrud"]["dc:subject"],
                                 ["a", "b"])
                md.delete("dc:subject")
                md.set("dc:title", ["Already titled"])
                metacrud.write(path, md)
                self.assertEqual(rb(path), original)

    def reversed_members(self, notebook):
        notebook["metadata"] = dict(reversed(list(notebook["metadata"].items())))

    def test_members_not_in_order_stay_in_theirs(self):
        path = self.variant(self.reversed_members, indent=1)
        before = list(self.notebook(path)["metadata"])
        self.assertNotEqual(before, sorted(before))
        self.fill(path)
        self.assertEqual(list(self.notebook(path)["metadata"]),
                         before + ["title", "authors", "metacrud"])

    def test_notebooks_not_understood_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.ipynb")).decode("utf-8")
        cases = {
            "not JSON": (whole[:-3], "notebook is not valid JSON"),
            "not UTF-8": (whole.replace("café", "caf\udcff"), "notebook is not valid JSON"),
            "a list": ("[1, 2]", "notebook has no metadata object"),
            "no metadata": (whole.replace('"metadata": {\n  "kernelspec"', '"other": {\n  "kernelspec"'),
                            "notebook has no metadata object"),
            "format 3": (whole.replace('"nbformat": 4', '"nbformat": 3'),
                         "notebooks before format 4 are not supported"),
            "no format": (whole.replace('"nbformat": 4', '"format": 4'), "not a Jupyter notebook"),
            "two metadata objects": (whole.replace('"nbformat": 4', '"metadata": {},\n "nbformat": 4'),
                                     "notebook has more than one metadata object"),
            "authors as text": (whole.replace('"kernelspec"', '"authors": ["Jane"],\n  "kernelspec"'),
                                "notebook's authors are not understood"),
            "title not text": (whole.replace('"kernelspec"', '"title": 5,\n  "kernelspec"'),
                               "notebook's title is not understood"),
            "member of ours damaged": (whole.replace('"kernelspec"',
                                                     '"metacrud": {"entries": {"dc:x": "y"}, '
                                                     '"prefixes": {}},\n  "kernelspec"'),
                                       "notebook's metacrud metadata cannot be read"),
        }
        for label, (text, message) in cases.items():
            with self.subTest(label):
                content = text.encode("utf-8", "surrogateescape")
                path = os.path.join(self.dir, "refused.ipynb")
                wb(path, content)
                code, out, err = self.run_cli("set", path, "dc:subject=x")
                self.assertNotEqual(code, 0)
                self.assertEqual((out, err), ("", self.printed(path, message)))
                self.assertEqual(rb(path), content)


class HtmlFieldsTests(Base):
    """An HTML or XHTML page keeps the title, creators, description and
    subjects in its own title and 'meta' elements, not in the block."""

    PAGE = [("dc:title", "Reef & shore"), ("dc:creator", "Ann Lee"),
            ("dc:subject", "reef"), ("dc:subject", "shore")]

    def pairs(self, path):
        return [(entry.key, entry.value) for entry in metacrud.read(path).entries]

    def text(self, path):
        return rb(path).decode("utf-8")

    def parsed(self, path):
        """The head's title and the (name, content) of each 'meta' element,
        as html.parser sees them."""
        from html.parser import HTMLParser
        seen = {"title": [], "meta": [], "open": False, "body": False}
        parser = HTMLParser()

        def start(tag, attrs):
            seen["body"] = seen["body"] or tag == "body"
            seen["open"] = tag == "title" and not seen["body"]
            names = dict(attrs)
            if tag == "meta" and "name" in names:
                seen["meta"].append((names["name"].lower(), names.get("content")))

        def data(text):
            if seen["open"]:
                seen["title"].append(text)

        def end(tag):
            seen["open"] = False

        parser.handle_starttag = start
        parser.handle_startendtag = start
        parser.handle_data = data
        parser.handle_endtag = end
        parser.feed(self.text(path))
        return seen["title"][:1], seen["meta"]

    def test_the_page_s_own_elements_are_read(self):
        path = self.copy("sample_page.html")
        original = rb(path)
        self.assertEqual(self.pairs(path), self.PAGE)
        self.assertEqual(metacrud.write(path, metacrud.read(path)), [])
        self.assertEqual(rb(path), original)
        self.assertEqual(self.pairs(self.copy("sample.html")), [("dc:title", "t")])
        self.assertEqual(self.pairs(self.copy("sample.xhtml")), [("dc:title", "Sample page")])
        self.assertEqual(self.pairs(self.copy("sample_fragment.html")), [])

    def test_a_value_is_changed_where_it_is_and_the_element_stays_as_written(self):
        path = self.copy("sample_page.html")
        original = self.text(path)
        self.assertEqual(self.run_cli("set", path, "dc:title=Shore <2>", "dc:creator=Bo \"B\" Chen",
                                      "dc:subject=tide"), (0, "", ""))
        self.assertEqual(self.text(path), original
                         .replace("<title>Reef &amp; shore</title>", "<title>Shore &lt;2&gt;</title>")
                         .replace("content='Ann Lee'", "content='Bo &quot;B&quot; Chen'")
                         .replace('CONTENT="reef, shore"', 'CONTENT="tide"'))
        self.assertEqual(self.pairs(path), [("dc:title", "Shore <2>"),
                                            ("dc:creator", 'Bo "B" Chen'), ("dc:subject", "tide")])
        self.assertEqual(self.parsed(path), (["Shore <2>"], [("author", 'Bo "B" Chen'),
                                                             ("keywords", "tide")]))

    def test_new_elements_go_after_those_of_the_keys_before_and_come_out_again(self):
        path = self.copy("sample_page.html")
        original = self.text(path)
        self.assertEqual(self.run_cli("add", path, "dc:creator=Bo Chen"), (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:description=A page about the shore"),
                         (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            """  <meta name="Author" content='Ann Lee'>\n""",
            """  <meta name="author" content="Ann Lee">\n"""
            """  <meta name="author" content="Bo Chen">\n"""
            """  <meta name="description" content="A page about the shore">\n"""))
        self.assertNotIn("metacrud 1.0", self.text(path))
        self.assertEqual(self.parsed(path)[1], [
            ("author", "Ann Lee"), ("author", "Bo Chen"),
            ("description", "A page about the shore"), ("keywords", "reef, shore")])
        self.assertEqual(self.run_cli("delete", path, "dc:description"), (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:creator=Ann Lee"), (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            """<meta name="Author" content='Ann Lee'>""", """<meta name="author" content="Ann Lee">"""))

    def test_a_page_with_a_head_and_nothing_in_it(self):
        path = os.path.join(self.dir, "bare.html")
        wb(path, b"<!DOCTYPE html>\r\n<html>\r\n  <head>\r\n  </head>\r\n<body></body></html>\r\n")
        original = rb(path)
        self.assertEqual(self.run_cli("set", path, "dc:title=Shore", "dc:creator=Ann Lee",
                                      "dc:subject=reef", "dc:subject=tide"), (0, "", ""))
        self.assertEqual(rb(path), original.replace(
            b"  <head>\r\n", b"  <head>\r\n  <title>Shore</title>\r\n"
            b'  <meta name="author" content="Ann Lee">\r\n'
            b'  <meta name="keywords" content="reef, tide">\r\n'))
        self.assertEqual(self.run_cli("clear", path, "--force"), (0, "", self.printed(
            path, "an HTML page must keep dc:title")))
        self.assertEqual(rb(path), original)

    def test_what_an_element_cannot_hold_stays_in_the_block(self):
        path = self.copy("sample_page.html")
        self.assertEqual(self.run_cli(
            "set", path, "dc:description=Line one\nLine two", "dc:subject=reef, coral",
            "dc:subject=shore", "dc:date=2026", "column[depth].dc:title=Depth"), (0, "", ""))
        text = self.text(path)
        block = text[text.index("<!-- ---metacrud 1.0---"):text.index("---end--- -->")]
        self.assertIn("dc:description = Line one\\nLine two", block)
        self.assertIn("dc:subject = reef, coral\ndc:subject = shore", block)
        self.assertIn("dc:date = 2026", block)
        self.assertIn("column[depth].dc:title = Depth", block)
        self.assertNotIn("dc:creator", block)
        self.assertEqual(self.parsed(path), (["Reef & shore"], [("author", "Ann Lee")]))
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["reef, coral", "shore"])
        # Once it fits again, the key goes back to its element.
        self.assertEqual(self.run_cli("set", path, "dc:subject=reef", "dc:subject=shore"),
                         (0, "", ""))
        self.assertNotIn("dc:subject", self.text(path))
        self.assertIn(("keywords", "reef, shore"), self.parsed(path)[1])

    def test_the_title_is_not_removed_unless_forced(self):
        for name, what in (("sample.html", "delete"), ("sample.xhtml", "clear"),
                           ("sample_page.html", "clear")):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                command = ("delete", path, "dc:title") if what == "delete" else ("clear", path)
                self.assertEqual(self.run_cli(*command), (2, "", self.printed(
                    path, "an HTML page must keep dc:title")))
                self.assertEqual(rb(path), original)
                self.assertEqual(metacrud.objections(path, Metadata()),
                                 ["an HTML page must keep dc:title"])
                self.assertEqual(self.run_cli(*command, "--force")[0], 0)
                self.assertEqual(metacrud.read(path).get("dc:title"), [])
                self.assertEqual(self.parsed(path)[0], [])
                self.assertEqual(metacrud.objections(path, Metadata()), [])

    def test_a_key_in_the_block_of_an_earlier_version_moves_to_its_element(self):
        path = self.copy("sample_page.html")
        text = self.text(path)
        block = ("<!-- ---metacrud 1.0---\ndc:title = From the block\ndc:creator = Ann Lee\n"
                 "dc:creator = Bo Chen\ndc:description = A page\n---end--- -->\n\n")
        wb(path, text.replace("<html", block + "<html", 1).encode("utf-8"))
        self.assertEqual(self.pairs(path), self.PAGE[1:] + [
            ("dc:title", "From the block"), ("dc:creator", "Bo Chen"),
            ("dc:description", "A page")])
        self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
        after = self.text(path)
        self.assertNotIn("dc:", after[after.index("metacrud 1.0"):after.index("---end---")])
        self.assertEqual(self.parsed(path), (["From the block"], [
            ("author", "Ann Lee"), ("author", "Bo Chen"), ("description", "A page"),
            ("keywords", "reef, shore")]))

    def test_an_xhtml_page_gets_closed_elements_and_stays_well_formed(self):
        path = self.copy("sample.xhtml")
        self.assertEqual(self.run_cli("set", path, "dc:title=Caf\u00e9 & bar", "dc:creator=Ann Lee",
                                      "dc:description=A <page>"), (0, "", ""))
        self.assertIn('<head><title>Caf\u00e9 &amp; bar</title>\n'
                      '<meta name="author" content="Ann Lee" />\n'
                      '<meta name="description" content="A &lt;page&gt;" /></head>',
                      self.text(path))
        head = ET.fromstring(rb(path)).find("{http://www.w3.org/1999/xhtml}head")
        self.assertEqual([(child.tag.split("}")[1], child.text, child.get("content"))
                          for child in head],
                         [("title", "Caf\u00e9 & bar", None), ("meta", None, "Ann Lee"),
                          ("meta", None, "A <page>")])

    def test_other_xml_and_pages_without_a_head_keep_everything_in_the_block(self):
        for name, content in (
                ("catalog.xml", b'<?xml version="1.0"?>\n<catalog><head><title>x</title></head>'
                                b"</catalog>\n"),
                ("part.vue", b"<template>\n  <p>hello</p>\n</template>\n"),
                ("loose.html", b"<!DOCTYPE html>\n<title>Loose</title>\n<p>hello</p>\n")):
            with self.subTest(file=name):
                path = os.path.join(self.dir, name)
                wb(path, content)
                self.assertEqual(self.pairs(path), [])
                self.assertEqual(self.run_cli("set", path, "dc:title=In the block"), (0, "", ""))
                self.assertIn(b"dc:title = In the block", rb(path))
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(rb(path), content)

    def test_elements_not_understood_are_not_shown_and_stay(self):
        path = os.path.join(self.dir, "odd.html")
        content = (b"<html><head><title>One <b>bold</b></title>"
                   b'<meta name="description" content="a"><meta name="description" content="b">'
                   b'<meta name="keywords" content="x"><meta name="keywords" content="y">'
                   b"</head><body></body></html>\n")
        wb(path, content)
        self.assertEqual(self.pairs(path), [])
        self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
        self.assertIn(content, rb(path))
        self.assertEqual(self.run_cli("set", path, "dc:title=Plain", "dc:description=One"),
                         (0, "", ""))
        self.assertIn(b"<title>Plain</title>", rb(path))
        self.assertEqual(rb(path).count(b'name="description"'), 1)
        self.assertEqual(rb(path).count(b'name="keywords"'), 2)

    def test_the_window_logic_asks_before_taking_the_title_away(self):
        editor = gui.MetadataEditor()
        path = self.copy("sample.html")
        editor.load(path)
        self.assertEqual(editor.objections(), [])
        editor.md.delete("dc:title")
        self.assertEqual(editor.objections(), ["an HTML page must keep dc:title"])


class LineFieldsTests(Base):
    """Org, AsciiDoc and reStructuredText keep some keys on lines of their own."""

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        wb(path, text.encode("utf-8"))
        return path

    def text(self, path):
        return rb(path).decode("utf-8")

    def pairs(self, path):
        return [(entry.key, entry.value) for entry in metacrud.read(path).entries]

    def test_lines_already_there_are_read_and_reading_changes_nothing(self):
        held = [("dc:title", "Sample document"), ("dc:creator", "Jane Doe")]
        for name, expected in (("sample.org", held), ("sample.adoc", held), ("sample.rst", held),
                               ("sample_drawer.org", [("dc:title", "Roam note"), held[1]]),
                               ("sample_plain.org", []), ("sample_plain.adoc", []),
                               ("sample_plain.rst", [])):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(self.pairs(path), expected)
                metacrud.write(path, metacrud.read(path))
                self.assertEqual(rb(path), original)

    def test_org_keywords(self):
        path = self.copy("sample.org")
        original = self.text(path)
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=Reef survey", "dc:description=About the reef",
            "dc:subject=reef", "dc:subject=tide", "dc:date=<2026-03-14 Sat>"), (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            "#+TITLE: Sample document\n#+AUTHOR: Jane Doe\n",
            "#+TITLE: Reef survey\n#+AUTHOR: Jane Doe\n#+DESCRIPTION: About the reef\n"
            "#+KEYWORDS: reef, tide\n#+DATE: <2026-03-14 Sat>\n"))
        self.assertEqual(self.pairs(path), [
            ("dc:title", "Reef survey"), ("dc:creator", "Jane Doe"),
            ("dc:description", "About the reef"), ("dc:subject", "reef"), ("dc:subject", "tide"),
            ("dc:date", "<2026-03-14 Sat>")])
        self.assertEqual(self.run_cli("delete", path, "dc:description", "dc:subject", "dc:date"),
                         (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:title=Sample document"), (0, "", ""))
        self.assertEqual(self.text(path), original)
        # Two creators, or a subject with a comma, are more than a line holds.
        self.assertEqual(self.run_cli("add", path, "dc:creator=Bo Chen"), (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:subject=reef, coral"), (0, "", ""))
        text = self.text(path)
        self.assertNotIn("#+AUTHOR", text)
        self.assertNotIn("#+KEYWORDS", text)
        self.assertIn("# dc:creator = Jane Doe\n# dc:creator = Bo Chen\n", text)
        self.assertIn("# dc:subject = reef, coral\n", text)
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            "#+TITLE: Sample document\n#+AUTHOR: Jane Doe\n", ""))

    def test_org_adds_lines_below_the_block_and_the_drawer(self):
        for name, above in (("sample_plain.org", ""),
                            ("sample_drawer.org", None)):
            with self.subTest(file=name):
                path = self.copy(name)
                original = self.text(path)
                self.assertEqual(self.run_cli("set", path, "dc:date=2026", "local:x=1"),
                                 (0, "", ""))
                block = "# ---metacrud 1.0---\n# @prefix local = urn:metacrud:local/\n" \
                        "# local:x = 1\n# ---end---\n\n"
                if above is None:
                    drawer, rest = original.split(":END:\n")
                    self.assertEqual(self.text(path), drawer + ":END:\n" + block + rest.replace(
                        "#+AUTHOR: Jane Doe\n", "#+AUTHOR: Jane Doe\n#+DATE: 2026\n"))
                else:
                    self.assertEqual(self.text(path), block + "#+DATE: 2026\n" + original)
                self.assertEqual(self.run_cli("delete", path, "dc:date", "local:x"), (0, "", ""))
        path = self.write("twice.org", "#+title: One\n#+TITLE: Two\n#+author:   Ann Lee  \n* H\n"
                                       "#+DATE: under a heading\n")
        self.assertEqual(self.pairs(path), [("dc:creator", "Ann Lee")])
        self.assertEqual(self.run_cli("set", path, "dc:title=Ours", "dc:creator=Bo Chen"),
                         (0, "", ""))
        text = self.text(path)
        self.assertIn("#+title: One\n#+TITLE: Two\n#+author: Bo Chen\n* H\n", text)
        self.assertIn("# dc:title = Ours\n", text)

    def test_asciidoc_header(self):
        path = self.copy("sample.adoc")
        original = self.text(path)
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=Reef survey", "dc:creator=Jane Doe", "dc:creator=Bo Chen",
            "dc:description=About the reef", "dc:subject=reef", "dc:subject=tide",
            "dc:date=2026-03-14"), (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            "= Sample document\nJane Doe <jane@example.org>\n:toc:\n",
            "= Reef survey\nJane Doe <jane@example.org>; Bo Chen\n:toc:\n"
            ":description: About the reef\n:keywords: reef, tide\n:revdate: 2026-03-14\n"))
        self.assertEqual(self.pairs(path), [
            ("dc:title", "Reef survey"), ("dc:creator", "Jane Doe"), ("dc:creator", "Bo Chen"),
            ("dc:description", "About the reef"), ("dc:subject", "reef"), ("dc:subject", "tide"),
            ("dc:date", "2026-03-14")])
        self.assertEqual(self.run_cli("delete", path, "dc:description", "dc:subject", "dc:date"),
                         (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:title=Sample document",
                                      "dc:creator=Jane Doe"), (0, "", ""))
        self.assertEqual(self.text(path), original)
        # A name of more than three words is no author line to AsciiDoc.
        self.assertEqual(self.run_cli("set", path, "dc:creator=Ann van der Lee"), (0, "", ""))
        self.assertEqual(self.text(path).count("Jane Doe"), 0)
        self.assertIn("// dc:creator = Ann van der Lee\n", self.text(path))
        self.assertIn("= Sample document\n:toc:\n", self.text(path))

    def test_asciidoc_without_a_title_has_no_header(self):
        path = self.copy("sample_plain.adoc")
        original = rb(path)
        self.assertEqual(self.run_cli("set", path, "dc:title=In the block", "dc:date=2026"),
                         (0, "", ""))
        self.assertIn(b"// dc:title = In the block\n// dc:date = 2026\n", rb(path))
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)
        path = self.write("bare.adoc", "= Only a title\n\nText.\n")
        self.assertEqual(self.run_cli("set", path, "dc:creator=Ann Lee", "dc:date=2026"),
                         (0, "", ""))
        self.assertEqual(self.text(path), "= Only a title\nAnn Lee\n:revdate: 2026\n\nText.\n")

    def test_restructuredtext_title_and_fields(self):
        path = self.copy("sample.rst")
        original = self.text(path)
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=A much longer title", "dc:creator=Ann Lee",
            "dc:creator=Bo Chen", "dc:date=2026-03-14", "dc:description=About it",
            "dc:subject=reef"), (0, "", ""))
        text = self.text(path)
        self.assertIn("A much longer title\n===================\n\n"
                      ":Authors: Ann Lee; Bo Chen\n:Date: 2026-03-14\n\nSome *text*", text)
        self.assertIn("   dc:description = About it\n   dc:subject = reef\n", text)
        self.assertEqual(self.run_cli("delete", path, "dc:date", "dc:description", "dc:subject"),
                         (0, "", ""))
        self.assertEqual(self.run_cli("set", path, "dc:title=Sample document",
                                      "dc:creator=Jane Doe"), (0, "", ""))
        self.assertEqual(self.text(path), original)

    def test_restructuredtext_adds_nothing_where_there_is_no_field_list(self):
        path = self.write("plain.rst", "=====\nTitle\n=====\n\nText.\n")
        self.assertEqual(self.pairs(path), [("dc:title", "Title")])
        self.assertEqual(self.run_cli("set", path, "dc:title=Longer title", "dc:creator=Ann Lee",
                                      "dc:date=2026"), (0, "", ""))
        text = self.text(path)
        self.assertTrue(text.endswith("\n============\nLonger title\n============\n\nText.\n"))
        self.assertIn("   dc:creator = Ann Lee\n   dc:date = 2026\n", text)
        path = self.copy("sample_plain.rst")
        original = rb(path)
        self.assertEqual(self.run_cli("set", path, "dc:title=In the block"), (0, "", ""))
        self.assertIn(b"   dc:title = In the block\n", rb(path))
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)

    def test_a_title_is_not_removed_unless_forced(self):
        for name, what in (("sample.adoc", "an AsciiDoc document"),
                           ("sample.rst", "a reStructuredText document")):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(self.run_cli("clear", path), (2, "", self.printed(
                    path, "%s must keep dc:title" % what)))
                self.assertEqual(rb(path), original)
                self.assertEqual(self.run_cli("delete", path, "dc:creator"), (0, "", ""))
                self.assertEqual(self.run_cli("clear", path, "--force")[0], 0)
                self.assertEqual(self.pairs(path), [])
                self.assertNotIn(b"Sample document", rb(path))

    def test_docutils_sees_the_title_and_fields(self):
        if not have("docutils"):
            self.skipTest("docutils not installed")
        from docutils.core import publish_parts
        path = self.copy("sample.rst")
        self.run_cli("set", path, "dc:title=Reef — survey", "dc:creator=Ann Lee",
                     "dc:creator=Bo Chen", "dc:date=2026-03-14")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", PendingDeprecationWarning)
            parts = publish_parts(self.text(path), writer_name="html5",
                                  settings_overrides={"report_level": 1, "halt_level": 2})
        self.assertEqual(parts["title"], "Reef — survey")
        for shown in ("Ann Lee", "Bo Chen", "2026-03-14"):
            self.assertIn(shown, parts["docinfo"])

    def test_asciidoctor_sees_the_header(self):
        if not shutil.which("asciidoctor"):
            self.skipTest("asciidoctor not installed")
        path = self.copy("sample.adoc")
        self.run_cli("set", path, "dc:title=Reef survey", "dc:creator=Jane Doe",
                     "dc:creator=Bo Chen", "dc:description=About the reef", "dc:subject=reef",
                     "dc:subject=tide", "dc:date=2026-03-14", "local:x=1")
        # By its path: on Windows it is a script, and a bare name starts only an .exe.
        page = subprocess.run([shutil.which("asciidoctor"), "-o", "-", path],
                              capture_output=True, text=True)
        self.assertEqual((page.returncode, page.stderr), (0, ""))
        for shown in ("<title>Reef survey</title>", '<meta name="description" content="About the reef">',
                      '<meta name="keywords" content="reef, tide">',
                      '<meta name="author" content="Jane Doe, Bo Chen">', "2026-03-14"):
            self.assertIn(shown, page.stdout)
        self.assertNotIn("metacrud", page.stdout)

    def test_emacs_sees_the_keywords(self):
        if not shutil.which("emacs"):
            self.skipTest("Emacs not installed")
        path = self.copy("sample_drawer.org", "note.org")
        self.run_cli("set", path, "dc:title=Reef survey", "dc:subject=reef", "dc:subject=tide",
                     "dc:date=2026-03-14", "local:x=1")
        script = os.path.join(self.dir, "report.el")
        wb(script, b"""(require 'org)
(with-current-buffer (find-file-noselect (car command-line-args-left))
  (princ (format "%S %S" (org-entry-get (point-min) "ID")
                 (org-collect-keywords '("TITLE" "AUTHOR" "KEYWORDS" "DATE")))))
""")
        seen = subprocess.run(["emacs", "--batch", "-Q", "-l", script, path],
                              capture_output=True, text=True)
        self.assertEqual(seen.returncode, 0, seen.stderr)
        for shown in ('"1f3c9d2e-aaaa-bbbb-cccc-0123456789ab"', '("TITLE" "Reef survey")',
                      '("AUTHOR" "Jane Doe")', '("KEYWORDS" "reef, tide")',
                      '("DATE" "2026-03-14")'):
            self.assertIn(shown, seen.stdout)


class FrontMatterFieldsTests(Base):
    """A Markdown or MDX file that begins with front matter keeps the title,
    creators, description, subjects and date there, not in the block."""

    POST = ("---\nlayout: post\ntitle: \"Old: title\"\nauthor: Ann Lee\ntags:\n  - reef\n"
            "  - shore\ndate: 2026-03-14\nparams:\n  nested: true\n---\n# Heading\n")
    HUGO = ('+++\ntitle = "Old"\ndate = 2026-03-14\ntags = ["a", "b"]\n\n[params]\n'
            'title = "Not this"\n+++\n# Heading\n')

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        wb(path, text.encode("utf-8"))
        return path

    def text(self, path):
        return rb(path).decode("utf-8")

    def pairs(self, path):
        return [(entry.key, entry.value) for entry in metacrud.read(path).entries]

    def test_front_matter_is_read_and_reading_changes_nothing(self):
        for name, expected in (
                ("sample.md", [("dc:title", "Front matter title"), ("dc:subject", "a"),
                               ("dc:subject", "b")]),
                ("sample.mdx", [("dc:title", "Front matter title")]),
                ("sample_plain.md", [])):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(self.pairs(path), expected)
                metacrud.write(path, metacrud.read(path))
                self.assertEqual(rb(path), original)
        path = self.write("post.md", self.POST)
        self.assertEqual(self.pairs(path), [
            ("dc:title", "Old: title"), ("dc:creator", "Ann Lee"), ("dc:subject", "reef"),
            ("dc:subject", "shore"), ("dc:date", "2026-03-14")])

    def test_the_block_goes_below_the_front_matter_and_the_body_stays(self):
        for name, marker in (("sample.md", "<!-- "), ("sample.mdx", "{/* ")):
            with self.subTest(file=name):
                path = self.copy(name)
                original = self.text(path)
                front, body = original.split("---\n", 2)[1:]
                self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
                self.assertEqual(self.text(path), "---\n" + front + "---\n" + marker
                                 + "---metacrud 1.0---\n@prefix local = urn:metacrud:local/\n"
                                 "local:station = R-17\n---end---" + marker.strip()[::-1]
                                 .replace("<", ">").replace("{", "}").replace("--!", " --")
                                 .replace("*/", " */") + "\n\n" + body)
                self.assertEqual(self.run_cli("delete", path, "local:station"), (0, "", ""))

    def test_a_value_is_changed_as_it_was_written(self):
        path = self.write("post.md", self.POST)
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=New title", "dc:creator=Bo Chen", "dc:subject=tide",
            "dc:subject=reef: north", "dc:date=2027-01-02"), (0, "", ""))
        self.assertEqual(self.text(path), self.POST
                         .replace('title: "Old: title"', 'title: "New title"')
                         .replace("author: Ann Lee", "author: Bo Chen")
                         .replace("  - reef\n  - shore\n", '  - tide\n  - "reef: north"\n')
                         .replace("date: 2026-03-14", "date: 2027-01-02"))
        self.assertEqual(self.run_cli("add", path, "dc:creator=Ann Lee"), (0, "", ""))
        self.assertIn("author: [Bo Chen, Ann Lee]\n", self.text(path))
        # What is no date as YAML writes one, or would read as something else, is quoted.
        self.assertEqual(self.run_cli("set", path, "dc:date=next week", "dc:creator=true"),
                         (0, "", ""))
        self.assertIn('date: "next week"\n', self.text(path))
        self.assertIn('author: ["true"]\n', self.text(path))
        self.assertNotIn("metacrud 1.0", self.text(path))

    def test_a_new_key_goes_at_the_end_and_comes_out_again(self):
        path = self.copy("sample.md")
        original = self.text(path)
        self.assertEqual(self.run_cli(
            "set", path, "dc:creator=Ann Lee", "dc:description=It's here: a \"post\"\nin two lines",
            "dc:date=2026-03-14"), (0, "", ""))
        self.assertEqual(self.text(path), original.replace(
            "tags: [a, b]\n", "tags: [a, b]\nauthor: Ann Lee\n"
            'description: "It\'s here: a \\"post\\"\\nin two lines"\ndate: 2026-03-14\n'))
        self.assertEqual(self.run_cli("delete", path, "dc:creator", "dc:description", "dc:date"),
                         (0, "", ""))
        self.assertEqual(self.text(path), original)
        self.assertEqual(self.run_cli("set", path, "dc:subject=reef"), (0, "", ""))
        self.assertIn("tags: [reef]\n", self.text(path))
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(self.text(path), "---\n---\n# Heading\n\nBody paragraph.\n")

    def test_front_matter_is_never_created(self):
        path = self.copy("sample_plain.md")
        original = rb(path)
        self.assertEqual(self.run_cli("set", path, "dc:title=In the block"), (0, "", ""))
        self.assertTrue(rb(path).startswith(b"<!-- ---metacrud 1.0---\n"))
        self.assertIn(b"dc:title = In the block", rb(path))
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)

    def test_a_value_in_another_shape_is_left_alone_and_the_key_stays_in_the_block(self):
        front = ("---\ntitle: |\n  Two\n  lines\nauthor:\n  name: Ann Lee\ndescription: &d Shared\n"
                 "tags: [a, [b, c]]\ndate: 2026-03-14 # a comment\n---\n")
        path = self.write("odd.md", front + "# Heading\n")
        self.assertEqual(self.pairs(path), [])
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=Ours", "dc:creator=Bo Chen", "dc:description=Ours too",
            "dc:subject=reef", "dc:date=2027"), (0, "", ""))
        text = self.text(path)
        self.assertTrue(text.startswith(front + "<!-- ---metacrud 1.0---\n"))
        for line in ("dc:title = Ours", "dc:creator = Bo Chen", "dc:description = Ours too",
                     "dc:subject = reef", "dc:date = 2027"):
            self.assertIn(line + "\n", text)
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(self.text(path), front + "# Heading\n")

    def test_a_key_that_holds_one_value_goes_to_the_block_with_two(self):
        path = self.write("post.md", self.POST)
        self.assertEqual(self.run_cli("add", path, "dc:date=2027-01-02"), (0, "", ""))
        text = self.text(path)
        self.assertNotIn("\ndate:", text)
        self.assertIn("dc:date = 2026-03-14\ndc:date = 2027-01-02\n", text)
        self.assertEqual(metacrud.read(path).get("dc:date"), ["2026-03-14", "2027-01-02"])
        self.assertEqual(self.run_cli("set", path, "dc:date=2027-01-02"), (0, "", ""))
        self.assertNotIn("dc:date", self.text(path))
        self.assertIn("\ndate: 2027-01-02\n---\n", self.text(path))

    def test_toml_front_matter(self):
        path = self.write("hugo.md", self.HUGO)
        self.assertEqual(self.pairs(path), [("dc:title", "Old"), ("dc:subject", "a"),
                                            ("dc:subject", "b"), ("dc:date", "2026-03-14")])
        self.assertEqual(self.run_cli(
            "set", path, 'dc:title=Say "hi"', "dc:creator=Ann Lee", "dc:creator=Bo Chen",
            "dc:subject=reef", "dc:date=2027-01-02", "dc:description=Café"), (0, "", ""))
        self.assertEqual(self.text(path), self.HUGO
                         .replace('title = "Old"', 'title = "Say \\"hi\\""')
                         .replace("date = 2026-03-14", "date = 2027-01-02")
                         .replace('tags = ["a", "b"]\n', 'tags = ["reef"]\n'
                                  'author = ["Ann Lee", "Bo Chen"]\ndescription = "Café"\n'))
        try:
            import tomllib
        except ImportError:
            return
        front = tomllib.loads(self.text(path).split("+++\n")[1])
        self.assertEqual((front["title"], front["author"], front["tags"], str(front["date"]),
                          front["description"], front["params"]),
                         ('Say "hi"', ["Ann Lee", "Bo Chen"], ["reef"], "2027-01-02", "Café",
                          {"title": "Not this"}))
        self.assertEqual(self.run_cli("set", path, "dc:date=someday"), (0, "", ""))
        self.assertEqual(tomllib.loads(self.text(path).split("+++\n")[1])["date"], "someday")

    def test_yaml_reads_what_is_written(self):
        if not have("yaml"):
            self.skipTest("PyYAML not installed")
        import yaml
        values = {"dc:title": ["Q3: sales — café #1 \U0001F4C8"],
                  "dc:creator": ["O'Neil, Ann", "null", "12", "- dash", "[x]"],
                  "dc:description": ["  padded  \tand\nbroken \\ \"quoted\""],
                  "dc:subject": ["north-west", "a, b", "yes", "{c}"],
                  "dc:date": ["2026-03-14T09:30:00Z"]}
        for name in ("sample.md", "sample_plain.md"):
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                for key, wanted in values.items():
                    md.set(key, wanted)
                metacrud.write(path, md)
                self.assertEqual(metacrud.read(path), md)
        front = yaml.safe_load(self.text(self.copy("sample.md")).split("---\n")[1])
        self.assertEqual(front, {"title": "Front matter title", "tags": ["a", "b"]})
        path = self.copy("sample.md")
        md = metacrud.read(path)
        for key, wanted in values.items():
            md.set(key, wanted)
        metacrud.write(path, md)
        front = yaml.safe_load(self.text(path).split("---\n")[1])
        self.assertEqual(front["title"], values["dc:title"][0])
        self.assertEqual(front["author"], values["dc:creator"])
        self.assertEqual(front["description"], values["dc:description"][0])
        self.assertEqual(front["tags"], values["dc:subject"])
        self.assertEqual(front["date"].isoformat(), "2026-03-14T09:30:00+00:00")

    def test_a_key_in_the_block_of_an_earlier_version_reads_as_it_did_and_moves(self):
        path = self.copy("legacy_sample.md")
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Legacy title"])
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["a", "b"])
        md = metacrud.read(path)
        metacrud.write(path, md)
        text = self.text(path)
        self.assertTrue(text.startswith("---\ntitle: Legacy title\ntags: [a, b]\n---\n"))
        self.assertNotIn("dc:title", text)
        self.assertEqual(metacrud.read(path), md)


class XmlTests(Base):
    """XML and XHTML: the block is a processing instruction, and the file stays well-formed."""

    SAMPLES = ("sample.xml", "sample.xhtml")
    OLD_FORM = (b"<!-- ---metacrud 1.0---\n@prefix dc = http://purl.org/dc/elements/1.1/\n"
                b"dc:title = Written the old way --\\x3e here\n---end--- -->\n\n")

    def write(self, name, content):
        path = os.path.join(self.dir, name)
        wb(path, content)
        return path

    def well_formed(self, data):
        from xml.parsers import expat
        try:
            expat.ParserCreate().Parse(data, True)
        except expat.ExpatError:
            return False
        return True

    def test_block_is_a_processing_instruction_and_the_file_is_well_formed(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.below_the_head(rb(path))
                self.fill(path)
                lines = rb(path).decode("utf-8").split("\n")
                self.assertEqual(lines[2], "<?metacrud ---metacrud 1.0---")
                self.assertEqual(lines[lines.index("---end--- ?>") + 1], "")
                self.assertTrue(self.well_formed(rb(path)))
                self.assertEqual(self.below_the_head(rb(path)), before)
                self.assertEqual(metacrud.handler_for(path).name, "xml")

    def below_the_head(self, data):
        """The document without the head of an XHTML page, whose title and
        'meta' elements hold some of the keys."""
        root = ET.fromstring(data)
        for head in root.findall("{http://www.w3.org/1999/xhtml}head"):
            root.remove(head)
        return ET.tostring(root)

    def test_no_value_can_end_the_instruction(self):
        """Not for an XML parser ("?>") and not for an HTML one, which stops at the first ">"."""
        from html.parser import HTMLParser
        path = self.copy("sample.xhtml")
        md = metacrud.read(path)
        values = ["a ?> b", "c > d", "e \\x3e f", "g \\> h \\\\x3e i", "<p>visible?</p>"]
        md.set("dc:subject", values)
        md.set("dc:title", ["x"], ("column", "a > b"))
        metacrud.write(path, md)
        text = rb(path).decode("utf-8")
        block = text[text.index("<?metacrud"):text.index("---end--- ?>")]
        self.assertNotIn(">", block)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(metacrud.read(path).get("dc:subject"), values)
        self.assertTrue(self.well_formed(rb(path)))
        seen = []
        parser = HTMLParser()
        parser.handle_pi = seen.append
        parser.handle_data = seen.append
        parser.feed(text)
        self.assertEqual(len([item for item in seen if "metacrud 1.0" in item]), 1)
        self.assertFalse([item for item in seen if "visible?" in item and "metacrud" not in item])

    def test_block_in_the_old_comment_form_is_read_and_replaced(self):
        original = rb(os.path.join(FIXTURES, "sample.xhtml")).replace(
            b"<title>Sample page</title>", b"")
        at = original.index(b"<html")
        path = self.write("old.xhtml", original[:at] + self.OLD_FORM + original[at:])
        self.assertFalse(self.well_formed(rb(path)))
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["Written the old way --> here"])
        md.set("local:station", ["added"])
        metacrud.write(path, md)
        data = rb(path)
        self.assertNotIn(b"<!-- ---metacrud", data)
        self.assertEqual(data.count(b"<?metacrud ---metacrud 1.0---"), 1)
        # The title has a place of its own in such a page and moves there.
        self.assertIn(b"<head>\n<title>Written the old way --&gt; here</title></head>", data)
        self.assertNotIn(b"dc:title", data)
        self.assertTrue(self.well_formed(data))
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.run_cli("clear", path, "--force"), (0, "", self.printed(
            path, "an HTML page must keep dc:title")))
        self.assertEqual(rb(path), original)

    def test_html_files_keep_the_comment_form(self):
        path = self.copy("sample.html")
        self.fill(path)
        self.assertIn(b"<!-- ---metacrud 1.0---", rb(path))
        self.assertNotIn(b"<?metacrud", rb(path))

    def test_declared_encoding_is_kept(self):
        content = ('<?xml version="1.0" encoding="ISO-8859-1"?>\n<doc>caf\u00e9</doc>\n'
                   ).encode("latin-1")
        path = self.write("latin.xml", content)
        self.assertEqual(self.run_cli("set", path, "dc:title=Entr\u00e9e"), (0, "", ""))
        data = rb(path)
        self.assertIn("dc:title = Entr\u00e9e".encode("latin-1"), data)
        self.assertTrue(self.well_formed(data))
        self.assertEqual(ET.fromstring(data).text, "caf\u00e9")
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Entr\u00e9e"])
        code, out, err = self.run_cli("set", path, "dc:title=\u2603")
        self.assertNotEqual(code, 0)
        self.assertEqual(err, self.printed(
            path, "the file's encoding (ISO-8859-1) cannot hold this metadata"))
        self.assertEqual(rb(path), data)
        self.run_cli("clear", path)
        self.assertEqual(rb(path), content)

    def test_utf16_with_a_mark_works_and_other_encodings_are_refused(self):
        text = '<?xml version="1.0" encoding="UTF-16"?>\n<doc>caf\u00e9</doc>\n'
        marked = b"\xff\xfe" + text.encode("utf-16-le")
        path = self.write("marked.xml", marked)
        md = self.fill(path)
        self.assertTrue(rb(path).startswith(b"\xff\xfe"))
        self.assertTrue(self.well_formed(rb(path)))
        self.assertEqual(metacrud.read(path), md)
        self.run_cli("clear", path)
        self.assertEqual(rb(path), marked)
        for label, content in (("no mark", text.encode("utf-16-le")),
                               ("unknown", text.replace("UTF-16", "no-such").encode("utf-8")),
                               ("not like ASCII", text.replace("UTF-16", "cp037").encode("cp037"))):
            with self.subTest(label):
                path = self.write("refused.xml", content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual(rb(path), content)

    def test_layouts_of_the_first_lines_stay_well_formed(self):
        cases = {
            "nothing before the outer element": "<doc>text</doc>\n",
            "all on one line": '<?xml version="1.0"?><doc>text</doc>\n',
            "DOCTYPE over several lines": ('<?xml version="1.0"?>\n<!DOCTYPE doc [\n'
                                           '  <!ENTITY who "World">\n]>\n<doc>&who;</doc>\n'),
            "DOCTYPE with a subset begun on its line": (
                '<?xml version="1.0"?>\n<!DOCTYPE doc [ <!ENTITY who "World">\n'
                '  <!ENTITY more "x">\n]>\n<doc>&who;</doc>\n'),
            "an entity of a DTD that is not read": (
                '<?xml version="1.0"?>\n<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
                '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">\n'
                '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>a&nbsp;b</p></body></html>\n'),
            "crlf": '<?xml version="1.0"?>\r\n<doc>text</doc>\r\n',
        }
        for label, text in cases.items():
            with self.subTest(label):
                path = self.write("layout.xml", text.encode("utf-8"))
                md = self.fill(path)
                self.assertTrue(self.well_formed(rb(path)))
                self.assertEqual(metacrud.read(path), md)
                self.run_cli("clear", path)
                self.assertEqual(rb(path), text.encode("utf-8"))

    def test_files_that_are_not_well_formed_are_refused(self):
        for label, content in (("not closed", b'<?xml version="1.0"?>\n<doc><a></doc>\n'),
                               ("two outer elements", b"<a/>\n<b/>\n"),
                               ("not XML", b"just some text\n")):
            with self.subTest(label):
                path = self.write("broken.xml", content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("metacrud: %s: XML is not well-formed" % path), err)
                self.assertEqual(rb(path), content)


class OdfTests(Base):
    """OpenDocument files: meta.xml alone is changed, in the fields LibreOffice shows."""

    SAMPLES = ("sample.odt", "sample.ods", "sample.odp")
    MANIFEST = "META-INF/manifest.xml"
    SIGNATURES = "META-INF/documentsignatures.xml"

    def parts(self, path):
        """The name and content of each part of a package, in the package's order."""
        with zipfile.ZipFile(path) as package:
            self.assertIsNone(package.testzip())
            return [(info.filename, package.read(info.filename)) for info in package.infolist()]

    def repacked(self, name, replace=(), add=(), drop=()):
        """A copy of a sample with parts replaced, added or left out."""
        path = self.copy(name)
        replace = dict(replace)
        with zipfile.ZipFile(path) as package:
            kept = [(info, replace.get(info.filename, package.read(info.filename)))
                    for info in package.infolist() if info.filename not in drop]
        with zipfile.ZipFile(path, "w") as package:
            for info, payload in kept:
                package.writestr(info, payload)
            for part, payload in add:
                package.writestr(part, payload, zipfile.ZIP_DEFLATED)
        return path

    def with_fields(self, name, fields):
        """A copy of a sample whose meta.xml holds these elements, given as XML text, and no others."""
        path = self.copy(name)
        meta = dict(self.parts(path))["meta.xml"].decode("utf-8")
        held = re.search(r"<office:meta>.*</office:meta>", meta, re.DOTALL)
        self.assertIsNotNone(held)
        self.assertIn("xmlns:dc=", meta)
        meta = meta.replace(held.group(0), "<office:meta>%s</office:meta>" % fields)
        return self.repacked(name, replace={"meta.xml": meta.encode("utf-8")})

    def fields(self, path):
        """The office:meta element of a package."""
        root = ET.fromstring(dict(self.parts(path))["meta.xml"])
        return root.find("{%s}meta" % odf_mod.OFFICE)

    def texts(self, path, namespace, local):
        return [element.text for element in self.fields(path).findall("{%s}%s" % (namespace, local))]

    def user_defined(self, path):
        """The name and text of each user-defined property."""
        return {element.get("{%s}name" % odf_mod.META): element.text or ""
                for element in self.fields(path).findall("{%s}user-defined" % odf_mod.META)}

    def test_only_meta_xml_changes(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.parts(path)
                self.fill(path)
                after = self.parts(path)
                self.assertEqual([part for part, _ in after], [part for part, _ in before])
                for (part, payload), (_, was) in zip(after, before):
                    if part != "meta.xml":
                        self.assertEqual(payload, was, part)
                self.assertNotEqual(dict(after)["meta.xml"], dict(before)["meta.xml"])

    def test_mimetype_stays_first_and_stored(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                with zipfile.ZipFile(path) as package:
                    first = package.infolist()[0]
                self.assertEqual(first.filename, "mimetype")
                self.assertEqual(first.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(first.extra, b"")
                self.assertEqual(rb(path)[30:38], b"mimetype")

    def test_standard_keys_go_to_the_fields_of_the_format(self):
        path = self.copy("sample.odt")
        already = set(self.user_defined(path))
        md = metacrud.read(path)
        md.set("dc:title", ["A title"])
        md.set("dc:creator", ["Jane Doe"])
        md.set("dc:description", ["Two\nlines"])
        md.set("dc:subject", ["sales; retail", "finance"])
        md.set("dc:language", ["en-GB"])
        md.set("dcterms:created", ["2026-01-02T03:04:05"])
        md.set("dcterms:modified", ["2026-02-03T04:05:06.123456789"])
        md.set("cp:lastModifiedBy", ["Bob Roe"])
        metacrud.write(path, md)
        dc, meta = odf_mod.DC, odf_mod.META
        self.assertEqual(self.texts(path, dc, "title"), ["A title"])
        self.assertEqual(self.texts(path, meta, "initial-creator"), ["Jane Doe"])
        self.assertEqual(self.texts(path, dc, "description"), ["Two\nlines"])
        self.assertEqual(self.texts(path, meta, "keyword"), ["sales; retail", "finance"])
        self.assertEqual(self.texts(path, dc, "language"), ["en-GB"])
        self.assertEqual(self.texts(path, meta, "creation-date"), ["2026-01-02T03:04:05"])
        self.assertEqual(self.texts(path, dc, "date"), ["2026-02-03T04:05:06.123456789"])
        self.assertEqual(self.texts(path, dc, "creator"), ["Bob Roe"])
        self.assertEqual(self.texts(path, dc, "subject"), [])
        added = set(self.user_defined(path)) - already
        self.assertEqual([name for name in added if not name.startswith("@prefix ")], [])
        self.assertEqual(metacrud.read(path), md)

    def test_several_authors_share_the_author_field(self):
        path = self.copy("sample.odt")
        md = metacrud.read(path)
        md.set("dc:creator", ["Jane Doe", "Bob Roe"])
        metacrud.write(path, md)
        self.assertEqual(self.texts(path, odf_mod.META, "initial-creator"), ["Jane Doe; Bob Roe"])
        self.assertEqual(metacrud.read(path).get("dc:creator"), ["Jane Doe", "Bob Roe"])

    def test_a_value_a_field_cannot_hold_is_a_user_defined_property(self):
        cases = [("dc:title", ["  padded  "], odf_mod.DC, "title"),
                 ("dc:language", ["en", "fr"], odf_mod.DC, "language"),
                 ("dc:creator", ["Doe; Jane"], odf_mod.META, "initial-creator"),
                 ("dcterms:created", ["2026"], odf_mod.META, "creation-date"),
                 ("dcterms:modified", ["last week"], odf_mod.DC, "date")]
        for key, values, namespace, local in cases:
            with self.subTest(key=key, values=values):
                path = self.copy("sample.odt")
                md = metacrud.read(path)
                md.set(key, values)
                metacrud.write(path, md)
                self.assertEqual(self.texts(path, namespace, local), [])
                named = self.user_defined(path)
                self.assertEqual(named[key], values[0])
                if len(values) > 1:
                    self.assertEqual(named[key + "#2"], values[1])
                self.assertEqual(metacrud.read(path).get(key), values)

    def test_other_keys_are_user_defined_properties_named_by_the_key(self):
        path = self.copy("sample.ods")
        self.fill(path)
        named = self.user_defined(path)
        self.assertEqual(named["local:project"], "Apollo")
        self.assertEqual(named["local:empty"], "")
        self.assertEqual(named["column[air_temp].qudt:hasUnit"], "unit:DEG_C")
        self.assertEqual(named["@prefix ex"], "http://example.org/ns#")
        kinds = {element.get("{%s}name" % odf_mod.META): element.get("{%s}value-type" % odf_mod.META)
                 for element in self.fields(path).findall("{%s}user-defined" % odf_mod.META)}
        self.assertEqual((kinds["local:project"], kinds["@prefix ex"]), ("string", "string"))

    FOREIGN = ('<meta:initial-creator>Ann Author</meta:initial-creator>'
               '<dc:creator>Ed Editor</dc:creator>'
               '<dc:subject>The Subject field</dc:subject>'
               '<meta:keyword>first</meta:keyword><meta:keyword>second</meta:keyword>'
               '<meta:editing-cycles>7</meta:editing-cycles>'
               '<meta:document-statistic meta:page-count="3" meta:word-count="40"/>'
               '<meta:user-defined meta:name="Budget" meta:value-type="float">12.5'
               '</meta:user-defined>'
               '<meta:user-defined meta:name="Reviewed by">Sam</meta:user-defined>')

    def test_reads_the_fields_as_the_application_means_them(self):
        path = self.with_fields("sample.odt", self.FOREIGN)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:creator"), ["Ann Author"])
        self.assertEqual(md.get("cp:lastModifiedBy"), ["Ed Editor"])
        self.assertEqual(md.get("dc:subject"), ["first", "second"])
        self.assertEqual(sorted(md.opaque), ["Budget", "Reviewed by"])
        self.assertNotIn("The Subject field", [entry.value for entry in md.entries])

    def test_what_other_software_keeps_there_survives(self):
        path = self.with_fields("sample.odt", self.FOREIGN)
        self.fill(path)
        md = metacrud.read(path)
        md.clear()
        metacrud.write(path, md)
        self.assertEqual(self.texts(path, odf_mod.DC, "subject"), ["The Subject field"])
        self.assertEqual(self.texts(path, odf_mod.META, "editing-cycles"), ["7"])
        statistic = self.fields(path).find("{%s}document-statistic" % odf_mod.META)
        self.assertEqual(statistic.get("{%s}word-count" % odf_mod.META), "40")
        budget = [element for element in self.fields(path).findall("{%s}user-defined" % odf_mod.META)
                  if element.get("{%s}name" % odf_mod.META) == "Budget"]
        self.assertEqual([(element.text, element.get("{%s}value-type" % odf_mod.META))
                          for element in budget], [("12.5", "float")])
        self.assertEqual(self.user_defined(path), {"Budget": "12.5", "Reviewed by": "Sam"})
        root = ET.fromstring(dict(self.parts(path))["meta.xml"])
        self.assertTrue(root.get("{%s}version" % odf_mod.OFFICE))

    def test_signed_document_is_read_but_not_written(self):
        path = self.with_fields("sample.odt", "<dc:title>Signed title</dc:title>")
        with zipfile.ZipFile(path, "a") as package:
            package.writestr(self.SIGNATURES, "<document-signatures/>")
        before = rb(path)
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Signed title"])
        for argv in (["set", path, "dc:title=Changed"], ["delete", path, "dc:title"],
                     ["clear", path]):
            with self.subTest(command=argv[0]):
                code, out, err = self.run_cli(*argv)
                self.assertNotEqual(code, 0)
                self.assertEqual(err, self.printed(path, "OpenDocument file is signed"))
                self.assertEqual(out, "")
                self.assertEqual(rb(path), before)

    def test_document_saved_with_a_password_is_refused(self):
        path = self.copy("sample_encrypted.odt")
        before = rb(path)
        with self.assertRaises(MetacrudError) as caught:
            metacrud.read(path)
        self.assertEqual(str(caught.exception),
                         self.refusal(path, "OpenDocument file is encrypted"))
        code, out, err = self.run_cli("set", path, "dc:title=x")
        self.assertNotEqual(code, 0)
        self.assertEqual((out, err), ("", self.printed(path, "OpenDocument file is encrypted")))
        self.assertEqual(rb(path), before)

    def test_document_with_encrypted_parts_is_refused(self):
        path = self.copy("sample.odt")
        manifest = dict(self.parts(path))[self.MANIFEST].decode("utf-8")
        entry = re.search(r"<manifest:file-entry\b[^>]*full-path=\"content.xml\"[^>]*/>", manifest)
        self.assertIsNotNone(entry)
        encrypted = (entry.group(0)[:-2] + '><manifest:encryption-data '
                     'manifest:checksum-type="SHA1/1K" manifest:checksum="x"/>'
                     '</manifest:file-entry>')
        path = self.repacked("sample.odt", replace={
            self.MANIFEST: manifest.replace(entry.group(0), encrypted).encode("utf-8")})
        before = rb(path)
        with self.assertRaises(MetacrudError) as caught:
            metacrud.read(path)
        self.assertEqual(str(caught.exception),
                         self.refusal(path, "OpenDocument file is encrypted"))
        code, _, err = self.run_cli("set", path, "dc:title=x")
        self.assertNotEqual(code, 0)
        self.assertEqual(err, self.printed(path, "OpenDocument file is encrypted"))
        self.assertEqual(rb(path), before)

    def test_other_packages_and_damaged_parts_are_refused(self):
        word_as_odt = self.copy("sample.docx", "word.odt")
        odt_as_word = self.copy("sample.odt", "text.docx")
        no_manifest = self.repacked("sample.ods", drop=(self.MANIFEST,))
        other_type = self.repacked("sample.odp", replace={"mimetype": b"application/epub+zip"})
        bad_meta = self.repacked("sample.odt", replace={"meta.xml": b"<office:document-meta"})
        for path in (word_as_odt, odt_as_word, no_manifest, other_type, bad_meta):
            with self.subTest(file=os.path.basename(path)):
                before = rb(path)
                with self.assertRaises(MetacrudError):
                    metacrud.read(path)
                with self.assertRaises(MetacrudError):
                    metacrud.write(path, Metadata())
                self.assertEqual(rb(path), before)

    def test_package_put_together_again_by_a_zip_tool_is_accepted(self):
        path = self.copy("sample.odt")
        parts = self.parts(path)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
            for part, payload in reversed(parts):
                package.writestr(part, payload)
        expected = self.fill(path)
        self.assertEqual(metacrud.read(path), expected)
        self.assertEqual([part for part, _ in self.parts(path)],
                         [part for part, _ in reversed(parts)])

    def test_package_without_meta_xml_gets_one_listed_in_the_manifest(self):
        path = self.copy("sample.odt")
        manifest = dict(self.parts(path))[self.MANIFEST].decode("utf-8")
        entry = re.search(r"\s*<manifest:file-entry\b[^>]*full-path=\"meta.xml\"[^>]*/>", manifest)
        self.assertIsNotNone(entry)
        bare = manifest.replace(entry.group(0), "").encode("utf-8")
        path = self.repacked("sample.odt", replace={self.MANIFEST: bare}, drop=("meta.xml",))
        before = self.parts(path)
        self.assertEqual(metacrud.read(path).entries, [])
        metacrud.write(path, metacrud.read(path))
        self.assertEqual(self.parts(path), before)

        expected = self.fill(path)
        self.assertEqual(metacrud.read(path), expected)
        after = self.parts(path)
        self.assertEqual([part for part, _ in after], [part for part, _ in before] + ["meta.xml"])
        for part, payload in before:
            if part != self.MANIFEST:
                self.assertEqual(dict(after)[part], payload, part)
        listed = [element.get("{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}full-path")
                  for element in ET.fromstring(dict(after)[self.MANIFEST])]
        self.assertEqual(listed.count("meta.xml"), 1)
        self.assertEqual(len(listed), len(ET.fromstring(bare)) + 1)
        root = ET.fromstring(dict(after)["meta.xml"])
        self.assertEqual(root.tag, "{%s}document-meta" % odf_mod.OFFICE)
        self.assertTrue(root.get("{%s}version" % odf_mod.OFFICE))

    def test_python_api_and_formats(self):
        handler = metacrud.handler_for(self.copy("sample.odp"))
        self.assertEqual(handler.name, "odf")
        self.assertIn(handler, metacrud.supported_formats())
        for extension in (".odt", ".ods", ".odp", ".odg", ".ott", ".ots", ".otp", ".otg"):
            self.assertIn(extension, handler.extensions)


class RiffMediaTests(Base):
    """WAV and AVI: the XMP packet in a '_PMX' chunk after the others, and
    the file's own tags in a list of type 'INFO'."""

    WAV = ("sample.wav", "sample_8bit.wav", "sample_info.wav")
    FORMS = {"sample.wav": b"WAVE", "sample_8bit.wav": b"WAVE", "sample_info.wav": b"WAVE",
             "sample.avi": b"AVI "}

    def chunks(self, path, name):
        return riff_mod.parse_chunks(rb(path), self.FORMS[name], "RIFF", unpadded_end=True)[0]

    def frames(self, path):
        with contextlib.closing(wave.open(path, "rb")) as sound:
            return sound.getparams(), sound.readframes(sound.getnframes())

    def tags(self, path, name):
        """The file's own tags, list by list: [(name, content), ...] for each."""
        return [[(code, riff_mod.payload((code, raw))) for code, raw in riff_mod._tags(chunk)]
                for chunk in self.chunks(path, name) if riff_mod._is_info(chunk)]

    def test_a_list_of_tags_and_the_xmp_chunk_are_added_last(self):
        for name in self.FORMS:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.chunks(path, name)
                self.fill(path)
                after = self.chunks(path, name)
                self.assertEqual(len(after), len(before) + 2)
                for was, now in zip(before, after):
                    if now[0] == b"JUNK" and was[0] != b"JUNK":
                        self.assertEqual((was[0], len(now[1])), (b"LIST", len(was[1])))
                        self.assertEqual(now[1][8:], bytes(len(was[1]) - 8))
                    else:
                        self.assertEqual(now[1][:len(was[1])], was[1])
                self.assertEqual([code for code, _ in after[-2:]], [b"LIST", b"_PMX"])
                packet = riff_mod.payload(after[-1])
                self.assertTrue(packet.startswith(b"<?xpacket begin="))
                data = rb(path)
                self.assertEqual(struct.unpack("<I", data[4:8])[0], len(data) - 8)
                self.assertEqual(len(data) % 2, 0)

    def test_tags_already_there_are_shown_and_reading_changes_nothing(self):
        path = self.copy("sample_info.wav")
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries],
                         [("dc:title", "Tone"), ("dc:creator", "ffmpeg")])
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)
        # A key of another kind leaves the tags, and the packet does not repeat them.
        self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
        self.assertEqual(self.chunks(path, "sample_info.wav")[:-1],
                         self.chunks(self.copy("sample_info.wav", "same.wav"), "sample_info.wav"))
        self.assertNotIn(b"Tone", self.chunks(path, "sample_info.wav")[-1][1])
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Tone"])
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)

    def test_the_five_tags_are_kept_in_step(self):
        for name in ("sample.wav", "sample.avi"):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                kept = self.tags(path, name)
                self.assertEqual(self.run_cli(
                    "set", path, "dc:title=Reef survey", "dc:creator=Ann Lee",
                    "dc:description=Line one", "dc:rights=(c) 2026", "dc:date=2026-03-14",
                    "dc:subject=reef"), (0, "", ""))
                self.assertEqual(self.tags(path, name), kept + [[
                    (b"INAM", b"Reef survey\x00"),
                    (b"IART", b"Ann Lee\x00"), (b"ICMT", b"Line one\x00"),
                    (b"ICOP", b"(c) 2026\x00"), (b"ICRD", b"2026-03-14\x00")]])
                self.assertEqual(self.run_cli("set", path, "dc:title=Changed"), (0, "", ""))
                self.assertEqual(self.tags(path, name)[-1][0], (b"INAM", b"Changed\x00"))
                # A key with several values has no tag, nor has text beyond ASCII.
                self.assertEqual(self.run_cli("add", path, "dc:creator=Bo Chen"), (0, "", ""))
                self.assertEqual([code for code, _ in self.tags(path, name)[-1]],
                                 [b"INAM", b"ICMT", b"ICOP", b"ICRD"])
                self.assertEqual(self.run_cli("set", path, "dc:rights=\u00a9 2026"), (0, "", ""))
                self.assertEqual([code for code, _ in self.tags(path, name)[-1]],
                                 [b"INAM", b"ICMT", b"ICRD"])
                self.assertEqual(metacrud.read(path).get("dc:rights"), ["\u00a9 2026"])
                self.assertEqual(metacrud.read(path).get("dc:creator"), ["Ann Lee", "Bo Chen"])
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(rb(path), original)

    def test_a_list_before_the_sound_is_blanked_when_its_tag_changes(self):
        path = self.copy("sample_info.wav")
        before = self.chunks(path, "sample_info.wav")
        at = [index for index, chunk in enumerate(before) if riff_mod._is_info(chunk)][0]
        self.assertLess(at, len(before) - 1)
        self.assertEqual(self.run_cli("set", path, "dc:title=Changed"), (0, "", ""))
        after = self.chunks(path, "sample_info.wav")
        self.assertEqual(after[at][0], b"JUNK")
        self.assertEqual(len(after[at][1]), len(before[at][1]))
        self.assertEqual(after[:at] + after[at + 1:-2], before[:at] + before[at + 1:])
        self.assertEqual(self.tags(path, "sample_info.wav"), [[
            (b"IART", b"ffmpeg\x00"), (b"INAM", b"Changed\x00"),
            (b"ISFT", dict(self.tags(self.copy("sample_info.wav", "o.wav"),
                                     "sample_info.wav")[0])[b"ISFT"])]])
        # Now the list is the last of the file's own chunks and is changed where it is.
        self.assertEqual(self.run_cli("delete", path, "dc:creator"), (0, "", ""))
        self.assertEqual([code for code, _ in self.chunks(path, "sample_info.wav")],
                         [code for code, _ in after])
        self.assertEqual([code for code, _ in self.tags(path, "sample_info.wav")[0]],
                         [b"INAM", b"ISFT"])

    def test_the_packet_wins_over_a_tag_and_the_next_write_puts_the_tag_right(self):
        path = self.copy("sample.wav")
        self.run_cli("set", path, "dc:title=Ours")
        data = rb(path)
        wb(path, data.replace(b"INAM\x05\x00\x00\x00Ours\x00", b"INAM\x05\x00\x00\x00Thei\x00"))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Ours"])
        self.run_cli("set", path, "local:station=R-17")
        self.assertEqual(self.tags(path, "sample.wav"), [[(b"INAM", b"Ours\x00")]])

    def test_text_that_is_not_utf8_is_read_as_latin1(self):
        path = self.copy("sample.wav")
        chunks = self.chunks(path, "sample.wav")
        tags = riff_mod.build_chunk(b"LIST", b"INFO" + riff_mod.build_chunk(b"INAM", b"caf\xe9\x00")[1])
        wb(path, riff_mod.assemble(b"WAVE", chunks + [tags], b""))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["caf\u00e9"])

    def test_a_damaged_list_of_tags_is_left_alone(self):
        path = self.copy("sample.wav")
        chunks = self.chunks(path, "sample.wav")
        odd = riff_mod.build_chunk(b"LIST", b"INFO" + b"INAM\xff\x00\x00\x00Tone")
        wb(path, riff_mod.assemble(b"WAVE", chunks + [odd], b""))
        self.assertEqual(metacrud.read(path).entries, [])
        self.assertEqual(self.run_cli("set", path, "dc:title=Ours"), (0, "", ""))
        after = self.chunks(path, "sample.wav")
        self.assertEqual(after[:-1], chunks + [odd])
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Ours"])

    def test_exiftool_and_ffmpeg_see_the_tags(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool is not installed")
        for name in ("sample.wav", "sample_info.wav", "sample.avi"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.run_cli("set", path, "dc:title=Reef survey", "dc:creator=Ann Lee",
                             "dc:date=2026")
                shown = subprocess.run(["exiftool", "-s", "-a", "-G1", "-RIFF:all", path],
                                       capture_output=True).stdout.decode("utf-8")
                pairs = dict(line.split(None, 1)[1].split(": ", 1)
                             for line in shown.splitlines() if ": " in line)
                pairs = {key.strip(): value for key, value in pairs.items()}
                self.assertEqual((pairs["Title"], pairs["Artist"], pairs["DateCreated"]),
                                 ("Reef survey", "Ann Lee", "2026"))
                if ffmpeg_program():
                    probed = subprocess.run([ffmpeg_program(), "-i", path],
                                            capture_output=True).stderr.decode("utf-8")
                    self.assertRegex(probed, r"title\s*: Reef survey")
                    self.assertRegex(probed, r"artist\s*: Ann Lee")

    def test_the_sound_is_the_same(self):
        for name in self.WAV:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.frames(path)
                self.fill(path)
                self.assertEqual(self.frames(path), before)

    def test_a_missing_padding_byte_is_added_and_stays(self):
        path = self.copy("sample_8bit.wav")
        original = rb(path)
        self.assertEqual(len(original) % 2, 1)
        self.fill(path)
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        cleared = rb(path)
        self.assertEqual(cleared[:4] + cleared[8:], original[:4] + original[8:] + b"\x00")
        self.assertEqual(struct.unpack("<I", cleared[4:8])[0], len(cleared) - 8)
        self.fill(path)
        self.run_cli("clear", path)
        self.assertEqual(rb(path), cleared)

    def test_chunk_is_replaced_where_it_is(self):
        for name in ("sample_info.wav", "sample.avi"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                chunks = self.chunks(path, name)
                moved = [chunks[0], chunks[-1]] + chunks[1:-1]
                wb(path, riff_mod.assemble(self.FORMS[name], moved, b""))
                md = metacrud.read(path)
                md.set("dc:title", ["Changed"])
                metacrud.write(path, md)
                after = self.chunks(path, name)
                self.assertEqual([code for code, _ in after], [code for code, _ in moved])
                self.assertEqual(after[0], moved[0])
                self.assertEqual(after[2:-1], moved[2:-1])
                self.assertEqual(metacrud.read(path).get("dc:title"), ["Changed"])
                self.assertIn((b"INAM", b"Changed\x00"), self.tags(path, name)[-1])

    def test_bytes_after_the_container_are_kept(self):
        path = self.copy("sample.wav")
        wb(path, rb(path) + b"appended by something else")
        original = rb(path)
        self.fill(path)
        data = rb(path)
        self.assertTrue(data.endswith(b"appended by something else"))
        self.assertEqual(struct.unpack("<I", data[4:8])[0], len(data) - 8 - 26)
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_avi_in_several_parts_is_read_but_not_changed(self):
        path = self.copy("sample.avi")
        self.fill(path)
        further = b"RIFF" + struct.pack("<I", 12) + b"AVIX" + b"JUNK" + struct.pack("<I", 0)
        wb(path, rb(path) + further)
        data = rb(path)
        self.assertEqual(metacrud.read(path).get("local:project"), ["Apollo"])
        code, out, err = self.run_cli("set", path, "title=x")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, self.printed(
            path, "AVI in more than one RIFF part cannot be changed"))
        self.assertEqual(rb(path), data)

    def test_damaged_and_oversize_files_are_refused(self):
        wav = rb(os.path.join(FIXTURES, "sample.wav"))
        avi = rb(os.path.join(FIXTURES, "sample.avi"))
        cases = {("damaged.wav", "cut short"): wav[:-10],
                 ("damaged.wav", "chunk past the end"): wav[:40] + struct.pack("<I", 5000) + wav[44:],
                 ("damaged.wav", "no chunks"): b"RIFF" + struct.pack("<I", 4) + b"WAVE",
                 ("damaged.wav", "RF64"): b"RF64" + wav[4:],
                 ("damaged.avi", "cut short"): avi[:len(avi) // 2]}
        for (name, what), content in cases.items():
            with self.subTest(file=name, what=what):
                path = os.path.join(self.dir, name)
                wb(path, content)
                code, out, err = self.run_cli("set", path, "dc:title=x")
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("metacrud: "), err)
                self.assertEqual(rb(path), content)

    def test_each_riff_form_has_its_own_handler(self):
        for name, handler in (("sample.wav", "wav"), ("sample.avi", "avi"),
                              ("sample.webp", "webp")):
            with self.subTest(file=name):
                self.assertEqual(metacrud.handler_for(self.copy(name)).name, handler)
                self.assertEqual(metacrud.handler_for(self.copy(name, "other.bin")).name, handler)


class Mp3Tests(Base):
    """MP3: the XMP packet in a 'PRIV' frame of the ID3v2 tag, and the
    frames players show kept in step with it."""

    TAGGED = ("sample_id3v23.mp3", "sample_id3v24.mp3", "sample_padded.mp3")
    SAMPLES = ("sample.mp3",) + TAGGED
    SHOWN = (b"TIT2", b"TPE1", b"TCOP", b"TDRC", b"TYER", b"COMM")

    def parts(self, path):
        return mp3_mod.split_file(rb(path))

    def frames(self, path):
        """The tag's frames as (name, content)."""
        tag = self.parts(path)[0]
        return [(name, tag.data((name, raw))) for name, raw in tag.frames]

    def others(self, frames):
        return [frame for frame in frames if frame[0] not in self.SHOWN]

    def test_the_packet_frame_is_added_after_the_others(self):
        for name in self.TAGGED:
            with self.subTest(file=name):
                path = self.copy(name)
                tag, sound = self.parts(path)
                self.fill(path)
                after, sound_after = self.parts(path)
                self.assertEqual(sound_after, sound)
                self.assertEqual(self.others(after.frames[:-1]), self.others(tag.frames))
                self.assertEqual(after.padding, tag.padding)
                self.assertEqual((after.version, after.revision), (tag.version, tag.revision))
                name_of, raw = after.frames[-1]
                self.assertEqual(name_of, b"PRIV")
                self.assertEqual(raw[8:10], b"\x00\x00")
                self.assertTrue(raw[10:].startswith(b"XMP\x00<?xpacket begin="))

    def test_frames_already_there_are_shown_and_reading_changes_nothing(self):
        for name, creator in (("sample_id3v23.mp3", "ffmpeg"), ("sample_id3v24.mp3", "ffmpeg"),
                              ("sample_padded.mp3", "mutagen")):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                md = metacrud.read(path)
                self.assertEqual([(entry.key, entry.value) for entry in md.entries],
                                 [("dc:title", "Tone"), ("dc:creator", creator)])
                metacrud.write(path, md)
                self.assertEqual(rb(path), original)
                # A key of another kind leaves the frames, and the packet does not repeat them.
                self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
                tag = self.parts(path)[0]
                self.assertEqual(tag.frames[:-1], mp3_mod.split_file(original)[0].frames)
                self.assertNotIn(b"Tone", tag.frames[-1][1])
                self.assertEqual(metacrud.read(path).get("dc:title"), ["Tone"])
                metacrud.write(path, md)
                self.assertEqual(rb(path), original)

    def test_the_five_frames_are_kept_in_step(self):
        path = self.copy("sample.mp3")
        original = rb(path)
        self.assertEqual(self.run_cli(
            "set", path, "dc:title=Reef survey", "dc:creator=Ann Lee", "dc:rights=(c) 2026",
            "dc:date=2026", "dc:description=Line one", "dc:subject=reef"), (0, "", ""))
        self.assertEqual(self.frames(path)[:-1], [
            (b"TIT2", b"\x00Reef survey"), (b"TPE1", b"\x00Ann Lee"),
            (b"TCOP", b"\x00(c) 2026"), (b"TYER", b"\x002026"),
            (b"COMM", b"\x00XXX\x00Line one")])
        self.assertEqual(self.run_cli("set", path, "dc:title=Changed"), (0, "", ""))
        self.assertEqual(self.frames(path)[0], (b"TIT2", b"\x00Changed"))
        self.assertEqual([name for name, _ in self.frames(path)],
                         [b"TIT2", b"TPE1", b"TCOP", b"TYER", b"COMM", b"PRIV"])
        self.assertEqual(self.run_cli("delete", path, "dc:rights"), (0, "", ""))
        self.assertEqual([name for name, _ in self.frames(path)],
                         [b"TIT2", b"TPE1", b"TYER", b"COMM", b"PRIV"])
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)

    def test_a_frame_holds_only_what_its_version_allows(self):
        for name, version in (("sample_id3v23.mp3", 3), ("sample_id3v24.mp3", 4)):
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(self.run_cli(
                    "set", path, "dc:creator=Ann Lee", "dc:creator=Bo Chen",
                    "dc:date=2026-03-14T09:30", "dc:title=Riff \u2014 \u2603"), (0, "", ""))
                frames = dict(self.frames(path))
                if version == 3:
                    self.assertNotIn(b"TPE1", frames)
                    self.assertNotIn(b"TYER", frames)
                    self.assertEqual(frames[b"TIT2"],
                                     b"\x01" + "Riff \u2014 \u2603".encode("utf-16"))
                else:
                    self.assertEqual(frames[b"TPE1"], b"\x00Ann Lee\x00Bo Chen")
                    self.assertEqual(frames[b"TDRC"], b"\x002026-03-14T09:30")
                    self.assertEqual(frames[b"TIT2"],
                                     b"\x03" + "Riff \u2014 \u2603".encode("utf-8"))
                self.assertEqual(metacrud.read(path).get("dc:creator"), ["Ann Lee", "Bo Chen"])
                # A date with a time zone, or two dates, has no frame in either.
                self.run_cli("set", path, "dc:date=2026-03-14T09:30Z")
                self.assertNotIn(b"TDRC", dict(self.frames(path)))
                self.run_cli("set", path, "dc:date=2026", "dc:date=2027")
                self.assertFalse({b"TDRC", b"TYER"} & set(dict(self.frames(path))))

    def test_frames_of_other_software_are_read_in_every_encoding(self):
        sound = rb(os.path.join(FIXTURES, "sample.mp3"))
        tag = mp3_mod.Tag(4, 0, [], b"")
        tag.frames = [
            tag.frame(b"TIT2", b"\x01" + "caf\u00e9".encode("utf-16") + b"\x00\x00"),
            tag.frame(b"TPE1", b"\x03Ann Lee\x00Bo Chen\x00"),
            tag.frame(b"TCOP", b"\x02" + "(c) \u2603".encode("utf-16-be")),
            tag.frame(b"TDRC", b"\x002026-03"),
            tag.frame(b"COMM", b"\x00engabout\x00Not this one"),
            tag.frame(b"COMM", b"\x01eng" + "".encode("utf-16") + b"\x00\x00"
                      + "Line \u2014 one".encode("utf-16")),
            tag.frame(b"TALB", b"\x00Samples")]
        path = os.path.join(self.dir, "theirs.mp3")
        wb(path, tag.to_bytes() + sound)
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries], [
            ("dc:title", "caf\u00e9"), ("dc:creator", "Ann Lee"), ("dc:creator", "Bo Chen"),
            ("dc:rights", "(c) \u2603"), ("dc:date", "2026-03"),
            ("dc:description", "Line \u2014 one")])
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)
        md.set("dc:description", ["Changed"])
        metacrud.write(path, md)
        frames = self.frames(path)
        self.assertEqual(frames[4], (b"COMM", b"\x00engabout\x00Not this one"))
        self.assertEqual(frames[5], (b"COMM", b"\x00eng\x00Changed"))
        self.assertEqual(frames[:4] + frames[6:7], [
            (name, tag.data((name, raw))) for name, raw in tag.frames[:4] + tag.frames[6:]])

    def test_a_frame_not_understood_is_not_shown_and_stays(self):
        sound = rb(os.path.join(FIXTURES, "sample.mp3"))
        tag = mp3_mod.Tag(3, 0, [], b"")
        packed = tag.frame(b"TIT2", b"\x00Tone")
        packed = (b"TIT2", packed[1][:9] + b"\x80" + packed[1][10:])
        tag.frames = [packed, tag.frame(b"TPE1", b"\x00One\x00Two"),
                      tag.frame(b"TCOP", b"\x07odd"), tag.frame(b"TYER", b"\x01\xff")]
        path = os.path.join(self.dir, "odd.mp3")
        wb(path, tag.to_bytes() + sound)
        self.assertEqual(metacrud.read(path).entries, [])
        self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
        self.assertEqual(self.parts(path)[0].frames[:-1], tag.frames)
        # Given a value, the key gets a frame that can be read in its place.
        self.assertEqual(self.run_cli("set", path, "dc:title=Ours"), (0, "", ""))
        after = self.parts(path)[0].frames
        self.assertEqual(self.frames(path)[0], (b"TIT2", b"\x00Ours"))
        self.assertEqual(after[1:-1], tag.frames[1:])

    def test_the_packet_wins_over_a_frame_and_the_next_write_puts_the_frame_right(self):
        path = self.copy("sample.mp3")
        self.run_cli("set", path, "dc:title=Ours")
        wb(path, rb(path).replace(b"\x00Ours", b"\x00Thei", 1))
        self.assertEqual(self.frames(path)[0], (b"TIT2", b"\x00Thei"))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Ours"])
        self.run_cli("set", path, "local:station=R-17")
        self.assertEqual(self.frames(path)[0], (b"TIT2", b"\x00Ours"))

    def test_clearing_takes_the_shown_frames_and_leaves_the_others(self):
        for name in ("sample_id3v23.mp3", "sample_id3v24.mp3"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.frames(path)
                self.fill(path)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(self.frames(path), self.others(before))
                self.assertEqual(metacrud.read(path).entries, [])

    def test_the_lengths_are_written_as_the_version_wants(self):
        for name, version in (("sample_id3v23.mp3", 3), ("sample_id3v24.mp3", 4)):
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                data = rb(path)
                tag, sound = self.parts(path)
                self.assertEqual(tag.version, version)
                size = data[6:10]
                self.assertEqual((size[0] << 21) | (size[1] << 14) | (size[2] << 7) | size[3],
                                 len(data) - len(sound) - 10)
                self.assertFalse(any(byte & 0x80 for byte in size))
                raw = tag.frames[-1][1]
                content = len(raw) - 10
                self.assertGreater(content, 5000)
                if version == 3:
                    self.assertEqual(struct.unpack(">I", raw[4:8])[0], content)
                else:
                    self.assertEqual([raw[4], raw[5], raw[6], raw[7]],
                                     [content >> 21 & 0x7F, content >> 14 & 0x7F,
                                      content >> 7 & 0x7F, content & 0x7F])

    def test_a_file_with_no_tag_gets_one_and_loses_it_again(self):
        path = self.copy("sample.mp3")
        original = rb(path)
        self.assertIsNone(self.parts(path)[0])
        self.fill(path)
        tag, sound = self.parts(path)
        self.assertEqual(sound, original)
        self.assertEqual((tag.version, tag.revision, tag.padding), (3, 0, b""))
        self.assertEqual([name for name, _ in tag.frames], [b"TIT2", b"COMM", b"PRIV"])
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)

    def test_frame_is_replaced_where_it_is(self):
        path = self.copy("sample_padded.mp3")
        self.fill(path)
        tag, sound = self.parts(path)
        tag.frames = [tag.frames[-1]] + tag.frames[:-1]
        wb(path, tag.to_bytes() + sound)
        md = metacrud.read(path)
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        after = self.parts(path)[0]
        self.assertEqual([name for name, _ in after.frames], [name for name, _ in tag.frames])
        self.assertEqual(after.frames[0][0], b"PRIV")
        self.assertEqual([frame for frame in after.frames[1:] if frame[0] != b"TIT2"],
                         [frame for frame in tag.frames[1:] if frame[0] != b"TIT2"])
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Changed"])
        self.assertEqual(dict(self.frames(path))[b"TIT2"], b"\x00Changed")

    def test_private_frames_of_others_are_left_alone(self):
        path = self.copy("sample_id3v23.mp3")
        tag, sound = self.parts(path)
        theirs = tag.frame(b"PRIV", b"com.example\x00secret")
        tag.frames.append(theirs)
        wb(path, tag.to_bytes() + sound)
        original = rb(path)
        held = metacrud.read(path)
        self.assertEqual(len(held.entries), 2)
        self.fill(path)
        self.assertIn(theirs, self.parts(path)[0].frames)
        metacrud.write(path, Metadata())
        self.assertEqual(self.parts(path)[0].frames,
                         self.others(mp3_mod.split_file(original)[0].frames))

    def test_an_old_tag_is_read_as_empty_and_not_written(self):
        sound = rb(os.path.join(FIXTURES, "sample.mp3"))
        body = b"TT2" + b"\x00\x00\x06" + b"\x00Tone\x00"
        path = os.path.join(self.dir, "old.mp3")
        wb(path, b"ID3\x02\x00\x00" + bytes([0, 0, 0, len(body)]) + body + sound)
        original = rb(path)
        self.assertEqual(metacrud.read(path).entries, [])
        code, out, err = self.run_cli("set", path, "title=x")
        self.assertEqual((code, out, err),
                         (2, "", self.printed(path, "ID3v2.2 tag cannot hold metadata")))
        self.assertEqual(rb(path), original)

    def test_tags_not_understood_and_damaged_files_are_refused(self):
        tagged = rb(os.path.join(FIXTURES, "sample_id3v23.mp3"))
        cases = {"unsynchronized": tagged[:5] + b"\x80" + tagged[6:],
                 "extended header": tagged[:5] + b"\x40" + tagged[6:],
                 "a later version": tagged[:3] + b"\x05" + tagged[4:],
                 "cut inside the tag": tagged[:40],
                 "frame past the end": tagged[:14] + b"\x00\x0f\xff\xff" + tagged[18:],
                 "length not seven bits": tagged[:6] + b"\x80" + tagged[7:],
                 "not sound": b"\xff\xfeh\x00e\x00l\x00l\x00o\x00",
                 "empty": b""}
        for what, content in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "odd.mp3")
                wb(path, content)
                for command in (("list", path), ("set", path, "title=x")):
                    code, out, err = self.run_cli(*command)
                    self.assertEqual((code, out), (2, ""))
                    self.assertTrue(err.startswith("metacrud: "), err)
                self.assertEqual(rb(path), content)

    def test_other_files_beginning_with_an_id3_tag_are_not_taken_for_mp3(self):
        path = self.copy("sample_id3v23.mp3", "sound.aac")
        with self.assertRaises(MetacrudError) as caught:
            metacrud.read(path)
        self.assertIn("unsupported format", str(caught.exception))
        self.assertEqual(metacrud.handler_for(self.copy("sample.mp3")).name, "mp3")
        self.assertEqual(metacrud.handler_for(self.copy("sample_id3v23.mp3")).name, "mp3")


class VorbisCommentTests(unittest.TestCase):
    """The comments FLAC and Ogg files share: seven names of their own, the
    rest in one METACRUD comment."""

    def metadata(self):
        md = Metadata()
        md.set("dc:title", ["Reef survey"])
        md.set("dc:creator", ["Ann Lee", "Bo Chen"])
        md.set("dc:description", ["Line one\nLine two"])
        md.set("dcterms:license", ["https://creativecommons.org/licenses/by/4.0/"])
        md.set("dcterms:source", ["https://example.org/archive"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        return md

    def test_seven_keys_have_names_of_their_own(self):
        md = self.metadata()
        md.set("dc:date", ["2026-03-14", "2027"])
        md.set("dc:rights", ["(c) 2026 Ann Lee"])
        md.set("dc:publisher", ["Reef Lab"])
        comments = vorbiscomment.updated([], md)
        self.assertEqual(comments[:-1], [
            b"TITLE=Reef survey", b"ARTIST=Ann Lee", b"ARTIST=Bo Chen",
            b"DESCRIPTION=Line one\nLine two", b"DATE=2026-03-14", b"DATE=2027",
            b"COPYRIGHT=(c) 2026 Ann Lee", b"ORGANIZATION=Reef Lab",
            b"LICENSE=https://creativecommons.org/licenses/by/4.0/"])
        lines = comments[-1].decode("utf-8").split("\n")
        self.assertEqual(lines[0][:17], "METACRUD=@prefix ")
        self.assertEqual(lines[-2:], [
            "dcterms:source = https://example.org/archive",
            "column[depth].qudt:hasUnit = unit:M"])
        self.assertFalse(any(line.startswith(("dc:", "dcterms:license")) for line in lines))
        self.assertEqual(sorted(vorbiscomment.read_comments(comments).lines()), sorted(md.lines()))

    def test_a_prefix_only_named_keys_use_is_not_declared(self):
        md = Metadata()
        md.set("dcterms:license", ["https://creativecommons.org/licenses/by/4.0/"])
        md.set("local:station", ["R-17"])
        self.assertEqual(vorbiscomment.updated([], md), [
            b"LICENSE=https://creativecommons.org/licenses/by/4.0/",
            b"METACRUD=@prefix local = urn:metacrud:local/\nlocal:station = R-17"])

    def test_keys_once_kept_in_our_comment_are_read_and_move(self):
        older = [b"TITLE=Tone",
                 b"METACRUD=@prefix dc = http://purl.org/dc/elements/1.1/\n"
                 b"@prefix dcterms = http://purl.org/dc/terms/\n"
                 b"dc:date = 2026\ndc:rights = Ours\ndc:publisher = Reef Lab\n"
                 b"dcterms:license = https://example.org/license"]
        md = vorbiscomment.read_comments(older)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries], [
            ("dc:title", "Tone"), ("dc:date", "2026"), ("dc:rights", "Ours"),
            ("dc:publisher", "Reef Lab"), ("dcterms:license", "https://example.org/license")])
        self.assertEqual(vorbiscomment.updated(older, md), [
            b"TITLE=Tone", b"DATE=2026", b"COPYRIGHT=Ours", b"ORGANIZATION=Reef Lab",
            b"LICENSE=https://example.org/license"])

    def test_what_an_earlier_version_stored_reads_as_it_did(self):
        both = [b"DATE=2026", b"COPYRIGHT=Theirs", b"ORGANIZATION=Reef Lab",
                b"METACRUD=@prefix dc = http://purl.org/dc/elements/1.1/\n"
                b"dc:date = 2026\ndc:date = 2027\ndc:rights = Ours\ndc:publisher = Other"]
        md = vorbiscomment.read_comments(both)
        self.assertEqual(md.get("dc:date"), ["2026", "2027"])
        self.assertEqual(md.get("dc:rights"), ["Ours"])
        self.assertEqual(md.get("dc:publisher"), ["Reef Lab", "Other"])
        self.assertEqual(vorbiscomment.updated(both, md), [
            b"DATE=2026", b"COPYRIGHT=Ours", b"ORGANIZATION=Reef Lab", b"DATE=2027",
            b"ORGANIZATION=Other"])

    def test_no_comment_of_ours_without_other_keys(self):
        md = Metadata()
        md.set("dc:title", ["Only a title"])
        self.assertEqual(vorbiscomment.updated([], md), [b"TITLE=Only a title"])
        self.assertEqual(vorbiscomment.updated([b"TITLE=Only a title"], Metadata()), [])

    def test_a_scoped_title_is_not_the_title(self):
        md = Metadata()
        md.set("dc:title", ["Of a column"], ("column", "depth"))
        self.assertEqual(vorbiscomment.updated([], md),
                         [b"METACRUD=@prefix dc = http://purl.org/dc/elements/1.1/\n"
                          b"column[depth].dc:title = Of a column"])

    def test_names_are_read_in_any_case_and_kept_as_written(self):
        theirs = [b"Title=Tone", b"artist=One", b"ALBUM=Samples", b"Artist=Two", b"date=2026"]
        md = vorbiscomment.read_comments(theirs)
        self.assertEqual(md.get("dc:title"), ["Tone"])
        self.assertEqual(md.get("dc:creator"), ["One", "Two"])
        self.assertEqual(md.get("dc:date"), ["2026"])
        self.assertEqual(len(md.entries), 4)
        self.assertEqual(vorbiscomment.updated(theirs, md), theirs)
        md.set("dc:creator", ["One", "Changed", "Third"])
        self.assertEqual(vorbiscomment.updated(theirs, md),
                         [b"Title=Tone", b"artist=One", b"ALBUM=Samples", b"Artist=Changed",
                          b"date=2026", b"ARTIST=Third"])
        md.delete("dc:creator")
        self.assertEqual(vorbiscomment.updated(theirs, md),
                         [b"Title=Tone", b"ALBUM=Samples", b"date=2026"])

    def test_our_comment_is_replaced_where_it_is(self):
        first = vorbiscomment.updated([b"ALBUM=Samples"], self.metadata())
        moved = [first[-1]] + first[:-1]
        md = vorbiscomment.read_comments(moved)
        md.set("local:station", ["R-17"])
        after = vorbiscomment.updated(moved, md)
        self.assertEqual(after[1:], moved[1:])
        self.assertTrue(after[0].endswith(b"\nlocal:station = R-17"))

    def test_a_header_is_built_and_parsed(self):
        comments = [b"TITLE=caf\xc3\xa9", b"", b"no equals sign"]
        header = vorbiscomment.build(b"some encoder", comments)
        self.assertEqual(vorbiscomment.parse(header + b"\x01rest"),
                         (b"some encoder", comments, len(header)))
        self.assertEqual(vorbiscomment.read_comments(comments).get("dc:title"), ["café"])
        for cut in (3, 10, len(header) - 1):
            with self.subTest(cut=cut):
                with self.assertRaises(MetacrudError):
                    vorbiscomment.parse(header[:cut])

    def test_a_value_that_is_not_utf8_is_refused(self):
        with self.assertRaises(MetacrudError):
            vorbiscomment.read_comments([b"TITLE=\xff\xfe"])


class FlacTests(Base):
    """FLAC: the entries as Vorbis comments, every other block and the sound untouched."""

    SAMPLES = ("sample.flac", "sample_tags.flac", "sample_bare.flac")

    def parts(self, path):
        return flac_mod.parse_blocks(rb(path))

    def comments(self, path):
        blocks = self.parts(path)[0]
        return vorbiscomment.parse([content for kind, content in blocks if kind == 4][0])

    def test_only_the_comment_block_changes(self):
        for name in ("sample.flac", "sample_tags.flac"):
            with self.subTest(file=name):
                path = self.copy(name)
                blocks, sound = self.parts(path)
                vendor = self.comments(path)[0]
                self.fill(path)
                after, sound_after = self.parts(path)
                self.assertEqual(sound_after, sound)
                self.assertEqual([kind for kind, _ in after], [kind for kind, _ in blocks])
                self.assertEqual([block for block in after if block[0] != 4],
                                 [block for block in blocks if block[0] != 4])
                self.assertEqual(self.comments(path)[0], vendor)
                self.assertTrue(vendor.startswith(b"reference libFLAC"))

    def test_a_file_with_no_comment_block_gets_one_after_the_first(self):
        path = self.copy("sample_bare.flac")
        original = rb(path)
        blocks, sound = self.parts(path)
        self.assertEqual([kind for kind, _ in blocks], [0])
        self.assertEqual(original[4], 0x80)
        self.fill(path)
        after, sound_after = self.parts(path)
        self.assertEqual((after[0], sound_after), (blocks[0], sound))
        self.assertEqual([kind for kind, _ in after], [0, 4])
        data = rb(path)
        self.assertEqual((data[4], data[4 + 4 + 34]), (0x00, 0x84))
        self.assertEqual(self.comments(path)[0], b"")
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)

    def test_tags_already_there_are_the_title_creator_and_date(self):
        path = self.copy("sample_tags.flac")
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries],
                         [("dc:title", "Tone"), ("dc:creator", "flac"), ("dc:date", "2026")])
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)
        md.set("local:station", ["R-17"])
        md.set("dc:title", ["Reef survey"])
        metacrud.write(path, md)
        self.assertEqual(self.comments(path)[1],
                         [b"TITLE=Reef survey", b"artist=flac", b"ALBUM=Samples", b"DATE=2026",
                          b"METACRUD=@prefix local = urn:metacrud:local/\nlocal:station = R-17"])
        metacrud.write(path, Metadata())
        self.assertEqual(self.comments(path)[1], [b"ALBUM=Samples"])

    def test_metaflac_shows_the_names_of_its_own(self):
        if not shutil.which("metaflac"):
            self.skipTest("metaflac is not installed")
        path = self.copy("sample.flac")
        self.assertEqual(self.run_cli(
            "set", path, "dc:date=2026-03-14", "dc:rights=(c) 2026 Ann Lee",
            "dc:publisher=Reef Lab", "dcterms:license=https://example.org/license"), (0, "", ""))
        shown = subprocess.run(["metaflac", "--export-tags-to=-", path], capture_output=True)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(shown.stdout.decode("utf-8").splitlines(), [
            "DATE=2026-03-14", "COPYRIGHT=(c) 2026 Ann Lee", "ORGANIZATION=Reef Lab",
            "LICENSE=https://example.org/license"])
        subprocess.run(["metaflac", "--set-tag=DATE=2027", "--set-tag=Copyright=Changed", path],
                       check=True)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:date"), ["2026-03-14", "2027"])
        self.assertEqual(md.get("dc:rights"), ["(c) 2026 Ann Lee", "Changed"])

    def test_damaged_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.flac"))
        tags = rb(os.path.join(FIXTURES, "sample_tags.flac"))
        cases = {"cut in the blocks": whole[:60],
                 "block past the end": whole[:5] + b"\xff\xff\xff" + whole[8:],
                 "first block is not the stream's": b"fLaC\x04" + whole[5:],
                 "comments cut short": tags.replace(b"\x04\x00\x00\x00\x0a\x00\x00\x00TITLE",
                                                    b"\x09\x00\x00\x00\x0a\x00\x00\x00TITLE"),
                 "an ID3 tag in front": b"ID3\x03\x00\x00\x00\x00\x00\x00" + whole}
        for what, content in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "damaged.flac")
                wb(path, content)
                for command in (("list", path), ("set", path, "title=x")):
                    code, out, err = self.run_cli(*command)
                    self.assertEqual((code, out), (2, ""))
                    self.assertTrue(err.startswith("metacrud: "), err)
                self.assertEqual(rb(path), content)

    def test_more_than_a_block_holds_is_refused(self):
        path = self.copy("sample.flac")
        original = rb(path)
        md = metacrud.read(path)
        md.set("local:long", ["x" * (1 << 24)])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, md)
        self.assertIn("too large for a FLAC file", str(caught.exception))
        self.assertEqual(rb(path), original)


class OggTests(Base):
    """Ogg Vorbis and Opus: the comment packet rewritten, the sound's packets untouched."""

    SAMPLES = ("sample.ogg", "sample_tags.ogg", "sample.opus")

    def assert_sound_pages(self, path):
        """Every page is numbered in turn and carries the checksum of its content."""
        pages = ogg_mod.parse_pages(rb(path))
        self.assertEqual([page.sequence for page in pages], list(range(len(pages))))
        for page in pages:
            blank = page.raw[:22] + b"\x00\x00\x00\x00" + page.raw[26:]
            self.assertEqual(struct.unpack("<I", page.raw[22:26])[0], ogg_mod.checksum(blank))
        return pages

    def test_the_checksum_is_ogg_s_own(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                self.assert_sound_pages(os.path.join(FIXTURES, name))

    def test_only_the_header_pages_change(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = ogg_mod.Stream(rb(path))
                self.fill(path)
                after = ogg_mod.Stream(rb(path))
                self.assertEqual(after.first.raw, before.first.raw)
                self.assertEqual([page.raw for page in after.sound],
                                 [page.raw for page in before.sound])
                self.assertEqual(after.packets[1:], before.packets[1:])
                self.assertEqual(after.comments()[0], before.comments()[0])
                self.assertEqual(after.comments()[2], before.comments()[2])
                self.assert_sound_pages(path)

    def test_a_header_that_needs_more_pages_renumbers_the_rest(self):
        for name in ("sample.ogg", "sample.opus"):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                before = ogg_mod.Stream(original)
                md = metacrud.read(path)
                md.set("local:long", ["y" * 200000])
                metacrud.write(path, md)
                after = ogg_mod.Stream(rb(path))
                self.assertGreater(len(after.header_pages), len(before.header_pages) + 2)
                self.assertEqual([(page.lacing, page.body) for page in after.sound],
                                 [(page.lacing, page.body) for page in before.sound])
                self.assertNotEqual(after.sound[0].sequence, before.sound[0].sequence)
                pages = self.assert_sound_pages(path)
                self.assertEqual(pages[1].flags & 0x01, 0)
                self.assertEqual(pages[2].flags & 0x01, 0x01)
                self.assertEqual(metacrud.read(path).get("local:long"), ["y" * 200000])
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path), original)

    def test_tags_already_there_are_the_title_and_creator(self):
        path = self.copy("sample_tags.ogg")
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries],
                         [("dc:title", "Tone"), ("dc:creator", "oggenc")])
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)
        md.set("local:station", ["R-17"])
        metacrud.write(path, md)
        comments = ogg_mod.Stream(rb(path)).comments()[1]
        self.assertEqual(comments[-1],
                         b"METACRUD=@prefix local = urn:metacrud:local/\nlocal:station = R-17")
        self.assertEqual(comments[:-1], ogg_mod.Stream(original).comments()[1])
        md.delete("local:station")
        metacrud.write(path, md)
        self.assertEqual(rb(path), original)

    def test_files_not_handled_are_refused(self):
        vorbis = rb(os.path.join(FIXTURES, "sample.ogg"))
        opus = rb(os.path.join(FIXTURES, "sample.opus"))
        pages = ogg_mod.parse_pages(vorbis)
        cases = {"two streams": vorbis + opus,
                 "another codec": vorbis.replace(b"\x01vorbis", b"\x80theora"),
                 "cut in a page": vorbis[:len(vorbis) - 20],
                 "cut after the first page": pages[0].raw,
                 "bytes that are no page": vorbis + b"TAG" + b"\x00" * 125,
                 "comments cut short": vorbis}
        at = vorbis.index(b"\x03vorbis") + 7
        cases["comments cut short"] = vorbis[:at] + b"\xff\xff\xff\x7f" + vorbis[at + 4:]
        for what, content in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "odd.ogg")
                wb(path, content)
                for command in (("list", path), ("set", path, "title=x")):
                    code, out, err = self.run_cli(*command)
                    self.assertEqual((code, out), (2, ""))
                    self.assertTrue(err.startswith("metacrud: %s: Ogg " % path), err)
                self.assertEqual(rb(path), content)


class Mp4Tests(Base):
    """MP4: the XMP packet in a 'uuid' box after everything else; the
    tags of the file's own are read and never written."""

    SAMPLES = ("sample.mp4", "sample_faststart.mp4", "sample_fragmented.mp4", "sample.m4a")
    XMP_ID = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC")

    def boxes(self, path):
        return mp4_mod.parse_boxes(rb(path))

    def tone(self):
        """What sample.mp4 holds in its own tags."""
        md = Metadata()
        md.set("dc:title", ["Tone"])
        return md

    def test_tags_of_the_file_s_own_are_shown_and_reading_changes_nothing(self):
        for name, expected in (
                ("sample.mp4", [("dc:title", "Tone")]),
                ("sample_faststart.mp4", [("dc:title", "Tone")]),
                ("sample.m4a", [("dc:title", "Tone"), ("dc:creator", "ffmpeg")]),
                ("sample_fragmented.mp4", [])):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                md = metacrud.read(path)
                self.assertEqual([(entry.key, entry.value) for entry in md.entries], expected)
                self.assertEqual(metacrud.write(path, md), [])
                self.assertEqual(rb(path), original)
                # A key of another kind is added, and the packet does not repeat the tags.
                self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
                self.assertNotIn(b"Tone", self.boxes(path)[-1][1][24:]
                                 if name != "sample_fragmented.mp4" else b"")
                self.assertEqual([(entry.key, entry.value) for entry in metacrud.read(path).entries
                                  if entry.key != "local:station"], expected)
                metacrud.write(path, md)
                self.assertEqual(rb(path), original)

    def test_a_key_the_tags_hold_cannot_be_removed(self):
        path = self.copy("sample.m4a")
        original = rb(path)
        for command in (("delete", path, "dc:title"), ("clear", path)):
            with self.subTest(command=command[0]):
                self.assertEqual(self.run_cli(*command), (2, "", self.printed(
                    path, "dc:title: the file's own tag cannot be removed")))
                self.assertEqual(rb(path), original)
        with self.assertRaises(MetacrudError) as caught:
            md = metacrud.read(path)
            md.delete("dc:creator")
            metacrud.write(path, md)
        self.assertEqual(str(caught.exception), self.refusal(
            path, "dc:creator: the file's own tag cannot be removed"))

    def test_another_value_goes_in_the_packet_and_the_user_is_told_once(self):
        path = self.copy("sample.mp4")
        tags = [box for box in self.boxes(path) if box[0] == b"moov"]
        self.assertEqual(self.run_cli("set", path, "dc:title=Changed"), (0, "", self.printed(
            path, "dc:title differs from the file's own tag")))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Changed"])
        self.assertEqual([box for box in self.boxes(path) if box[0] == b"moov"], tags)
        self.assertEqual(self.run_cli("set", path, "dc:title=Again", "local:x=1"), (0, "", ""))
        md = metacrud.read(path)
        md.set("dc:title", ["Tone"])
        self.assertEqual(metacrud.write(path, md), [])
        md.set("dc:title", ["Other"])
        self.assertEqual(metacrud.write(path, md), ["dc:title differs from the file's own tag"])

    def test_several_values_and_tags_not_understood(self):
        path = self.copy("sample_fragmented.mp4")
        boxes = self.boxes(path)
        at = [kind for kind, _ in boxes].index(b"moov")
        header = b"".join(raw for kind, raw in mp4_mod.boxes_of(boxes[at][1][8:], "MP4")
                          if kind != b"udta")
        data = struct.pack(">II", 1, 0)
        items = (self.box(b"\xa9ART", self.box(b"data", data + b"Ann Lee")
                          + self.box(b"data", data + b"Bo Chen"))
                 + self.box(b"\xa9nam", self.box(b"data", struct.pack(">II", 21, 0) + b"\x00\x01"))
                 + self.box(b"\xa9day", self.box(b"data", data + b"\xff\xfe"))
                 + self.box(b"cprt", self.box(b"data", data + "\u00a9 2026".encode("utf-8"))))
        user = self.box(b"udta", self.box(b"meta", b"\x00" * 4 + self.box(b"ilst", items)))
        moov = self.box(b"moov", header + user)
        wb(path, b"".join(raw for _, raw in boxes[:at]) + moov
           + b"".join(raw for _, raw in boxes[at + 1:]))
        self.assertEqual([(entry.key, entry.value) for entry in metacrud.read(path).entries],
                         [])
        items = items.replace(b"\xff\xfe", b"26")
        user = self.box(b"udta", self.box(b"meta", b"\x00" * 4 + self.box(b"ilst", items)))
        moov = self.box(b"moov", header + user)
        wb(path, b"".join(raw for _, raw in boxes[:at]) + moov
           + b"".join(raw for _, raw in boxes[at + 1:]))
        self.assertEqual([(entry.key, entry.value) for entry in metacrud.read(path).entries], [
            ("dc:creator", "Ann Lee"), ("dc:creator", "Bo Chen"), ("dc:rights", "\u00a9 2026"),
            ("dc:date", "26")])

    def box(self, kind, content):
        return struct.pack(">I4s", 8 + len(content), kind) + content

    def test_one_box_is_added_and_nothing_moves(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                before = self.boxes(path)
                self.fill(path)
                after = self.boxes(path)
                ours = [box for box in after if box[0] == b"uuid"]
                self.assertEqual(len(ours), 1)
                self.assertEqual([box for box in after if box[0] != b"uuid"], before)
                raw = ours[0][1]
                self.assertEqual(struct.unpack(">I", raw[:4])[0], len(raw))
                self.assertEqual(raw[8:24], self.XMP_ID)
                self.assertTrue(raw[24:].startswith(b"<?xpacket begin="))
                kept = len(original) - (24 if name == "sample_fragmented.mp4" else 0)
                self.assertEqual(rb(path)[:kept], original[:kept])

    def test_the_index_of_a_fragmented_file_stays_last(self):
        path = self.copy("sample_fragmented.mp4")
        self.assertEqual(self.boxes(path)[-1][0], b"mfra")
        self.fill(path)
        self.assertEqual([kind for kind, _ in self.boxes(path)][-2:], [b"uuid", b"mfra"])
        md = metacrud.read(path)
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        self.assertEqual([kind for kind, _ in self.boxes(path)].count(b"uuid"), 1)
        self.assertEqual(self.boxes(path)[-1][0], b"mfra")

    def test_box_at_the_end_is_replaced_there(self):
        path = self.copy("sample.mp4")
        before = self.boxes(path)
        self.fill(path)
        md = metacrud.read(path)
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        after = self.boxes(path)
        self.assertEqual(after[:-1], before)
        self.assertEqual(after[-1][0], b"uuid")
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Changed"])

    def test_a_box_elsewhere_is_blanked_and_nothing_moves(self):
        path = self.copy("sample_exiftool.mp4")
        original = rb(path)
        before = self.boxes(path)
        kinds = [kind for kind, _ in before]
        index = kinds.index(b"uuid")
        self.assertLess(index, kinds.index(b"mdat"))
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["By exiftool"])
        md.set("dc:title", ["By metacrud"])
        metacrud.write(path, md)
        after = self.boxes(path)
        self.assertEqual(after[:index] + after[index + 1:-1], before[:index] + before[index + 1:])
        blank = after[index][1]
        self.assertEqual(blank, before[index][1][:4] + b"free" + b"\x00" * (len(blank) - 8))
        self.assertEqual(after[-1][0], b"uuid")
        self.assertNotIn(b"By exiftool", rb(path))
        self.assertEqual(len(rb(path)), len(original) + len(after[-1][1]))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["By metacrud"])
        # The title goes back to what the file's own tag says; the tag cannot go.
        metacrud.write(path, self.tone())
        self.assertEqual(self.boxes(path)[:-1], after[:-1])
        self.assertEqual(metacrud.read(path), self.tone())

    def test_a_uuid_box_of_someone_else_is_left_alone(self):
        path = self.copy("sample.mp4")
        theirs = struct.pack(">I4s", 8 + 16 + 5, b"uuid") + bytes(range(16)) + b"other"
        wb(path, rb(path) + theirs)
        original = rb(path)
        self.assertEqual(metacrud.read(path), self.tone())
        self.fill(path)
        self.assertEqual(self.boxes(path)[-2][1], theirs)
        metacrud.write(path, self.tone())
        self.assertEqual(self.boxes(path)[:-1], mp4_mod.parse_boxes(original))
        self.assertEqual(metacrud.read(path), self.tone())

    def test_a_box_with_a_long_length_is_stepped_over(self):
        path = self.copy("sample.mp4")
        long_box = struct.pack(">I4sQ", 1, b"free", 16 + 6) + b"filler"
        wb(path, rb(path) + long_box)
        original = rb(path)
        self.fill(path)
        self.assertEqual(self.boxes(path)[-2][1], long_box)
        metacrud.write(path, self.tone())
        self.assertEqual(self.boxes(path)[:-1], mp4_mod.parse_boxes(original))
        self.assertEqual(metacrud.read(path), self.tone())

    def test_files_not_handled_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.mp4"))
        cases = {"cut in a box": (whole[:len(whole) - 100], "MP4 is truncated"),
                 "bytes that are no box": (whole + b"\x00\x00\x00", "MP4 is truncated"),
                 "length too small": (whole + struct.pack(">I4s", 4, b"free"),
                                      "MP4 is truncated"),
                 "last box to the end": (whole + struct.pack(">I4s", 0, b"mdat") + b"sound",
                                         "MP4 whose last box has no length"),
                 "QuickTime": (rb(os.path.join(FIXTURES, "sample.mov")),
                               "QuickTime and HEIF files are not supported"),
                 "HEIF": (whole[:8] + b"heic" + whole[12:],
                          "QuickTime and HEIF files are not supported")}
        for what, (content, message) in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "odd.mp4")
                wb(path, content)
                for command in (("list", path), ("set", path, "title=x")):
                    code, out, err = self.run_cli(*command)
                    self.assertEqual((code, out), (2, ""))
                    self.assertTrue(err.startswith("metacrud: %s: %s" % (path, message)), err)
                self.assertEqual(rb(path), content)

    def test_raw_names_are_not_supported(self):
        for name in ("raw.cr3",):
            with self.subTest(name):
                path = self.copy("sample.mp4", name)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertIn("unsupported format", str(caught.exception))


class QuickTimeTests(Base):
    """QuickTime: the XMP packet in 'moov/udta/XMP_', and nothing the
    movie's tables point at ever moves."""

    def boxes(self, data):
        return mp4_mod.boxes_of(data, "QuickTime file")

    def test_tags_of_the_file_s_own_are_shown_and_never_written(self):
        path = self.copy("sample_tags.mov")
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries], [
            ("dc:title", "Tone"), ("dc:creator", "ffmpeg"), ("dc:description", "A tone"),
            ("dc:rights", "(c) 2026"), ("dc:date", "2026")])
        self.assertEqual(metacrud.write(path, md), [])
        self.assertEqual(rb(path), original)
        self.assertEqual(self.run_cli("delete", path, "dc:date"), (2, "", self.printed(
            path, "dc:date: the file's own tag cannot be removed")))
        self.assertEqual(rb(path), original)
        self.assertEqual(self.run_cli("set", path, "dc:title=Changed", "local:x=1"),
                         (0, "", self.printed(path, "dc:title differs from the file's own tag")))
        after = metacrud.read(path)
        self.assertEqual(after.get("dc:title"), ["Changed"])
        self.assertEqual(after.get("dc:creator"), ["ffmpeg"])
        self.assertIn(b"\xa9nam\x00\x04\x55\xc4Tone", rb(path))

    def test_text_in_an_older_language_code_is_read_as_mac_roman(self):
        path = self.copy("sample_tags.mov")
        wb(path, rb(path).replace(b"\xa9nam\x00\x04\x55\xc4Tone", b"\xa9nam\x00\x04\x00\x00Caf\x8e"))
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Caf\u00e9"])
        wb(path, rb(path).replace(b"\xa9nam\x00\x04\x00\x00Caf\x8e", b"\xa9nam\x00\x09\x55\xc4Tone"))
        self.assertEqual(metacrud.read(path).get("dc:title"), [])

    def kinds(self, path):
        return [kind for kind, _ in self.boxes(rb(path))]

    def place_of(self, path, kind):
        """Where the first top-level box of a type starts in the file."""
        pos = 0
        for found, raw in self.boxes(rb(path)):
            if found == kind:
                return pos
            pos += len(raw)
        raise AssertionError("no %r box" % kind)

    def user_data(self, path):
        """The boxes in the movie header's user data."""
        movie = quicktime_mod._Movie(rb(path))
        return movie.items, movie.tail

    def rebuilt(self, change):
        """sample.mov with the boxes of its movie header changed by a function."""
        boxes = self.boxes(rb(os.path.join(FIXTURES, "sample.mov")))
        parts = change(self.boxes(mp4_mod.content_of(boxes[-1])))
        boxes[-1] = mp4_mod.build_box(b"moov", b"".join(raw for _, raw in parts), "test")
        path = os.path.join(self.dir, "rebuilt.mov")
        wb(path, b"".join(raw for _, raw in boxes))
        return path

    def frames(self, path):
        result = subprocess.run([ffmpeg_program(), "-loglevel", "error", "-i", path,
                                 "-f", "framemd5", "-"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_the_packet_goes_in_the_movie_headers_user_data(self):
        path = self.copy("sample.mov")
        original = rb(path)
        before = self.boxes(original)
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        after = self.boxes(rb(path))
        self.assertEqual(after[:-1], before[:-1])
        self.assertEqual(after[-1][0], b"moov")
        items, tail = self.user_data(path)
        self.assertEqual(([kind for kind, _ in items], tail), ([b"\xa9swr", b"XMP_"], b""))
        self.assertTrue(items[1][1][8:].startswith(b"<?xpacket begin="))
        self.assertEqual(rb(path)[:self.place_of(path, b"moov")],
                         original[:self.place_of(path, b"moov")])
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_a_free_box_after_the_header_takes_up_the_difference(self):
        path = self.copy("sample_padded.mov")
        original = rb(path)
        data_at = self.place_of(path, b"mdat")
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(len(rb(path)), len(original))
        self.assertEqual(self.place_of(path, b"mdat"), data_at)
        self.assertEqual(rb(path)[data_at:], original[data_at:])
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"free", b"wide", b"mdat"])
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_a_header_that_cannot_grow_is_left_alone(self):
        md = Metadata()
        md.set("dc:title", ["A title"])
        large = Metadata()
        large.set("dc:description", ["x" * 20000])
        for name, wanted in (("sample_faststart.mov", md), ("sample_padded.mov", large)):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(metacrud.read(path).entries, [])
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.write(path, wanted)
                self.assertEqual(str(caught.exception),
                                 self.refusal(path, quicktime_mod.WOULD_MOVE))
                self.assertEqual(rb(path), original)
        path = self.copy("sample_faststart.mov")
        code, out, err = self.run_cli("set", path, "title=A title")
        self.assertEqual((code, out, err),
                         (2, "", self.printed(path, quicktime_mod.WOULD_MOVE)))
        self.assertEqual(quicktime_mod.WOULD_MOVE,
                         "no room for metadata without moving the movie data")

    def test_padding_that_is_used_up_exactly_is_removed(self):
        path = self.copy("sample_padded.mov")
        md = Metadata()
        md.set("dc:title", ["x"])
        metacrud.write(path, md)
        spare = len(self.boxes(rb(path))[2][1])
        md.set("dc:title", ["x" * (1 + spare)])
        metacrud.write(path, md)
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"wide", b"mdat"])
        self.assertEqual(metacrud.read(path), md)
        # Four bytes fewer leave no room for a 'free' box: the packet is
        # filled out with spaces to the length it had.
        length = len(rb(path))
        md.set("dc:title", ["x" * (spare - 3)])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(len(rb(path)), length)
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"wide", b"mdat"])
        self.assertIn(b'</x:xmpmeta>\n    <?xpacket end="w"?>', rb(path))

    def test_a_packet_written_by_exiftool_is_changed_and_nothing_moves(self):
        path = self.copy("sample_exiftool.mov")
        original = rb(path)
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"mdat"])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["By exiftool"])
        md.set("dc:title", ["By metacrud, and longer than it was"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(len(rb(path)), len(original))
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"free", b"mdat"])
        data_at = self.place_of(path, b"mdat")
        self.assertEqual(rb(path)[data_at:], original[data_at:])
        self.assertNotIn(b"By exiftool", rb(path))
        metacrud.write(path, Metadata())
        self.assertEqual(self.kinds(path), [b"ftyp", b"moov", b"free", b"mdat"])
        self.assertEqual(rb(path)[data_at:], original[data_at:])
        self.assertNotIn(b"xpacket", rb(path))

    def without_user_data(self, parts):
        return [box for box in parts if box[0] != b"udta"]

    def test_a_header_without_user_data_gets_it_and_loses_it_again(self):
        path = self.rebuilt(self.without_user_data)
        original = rb(path)
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual([kind for kind, _ in self.user_data(path)[0]], [b"XMP_"])
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def terminated(self, parts):
        user = parts[-1]
        return parts[:-1] + [mp4_mod.build_box(
            b"udta", mp4_mod.content_of(user) + b"\x00\x00\x00\x00", "test")]

    def test_user_data_ended_by_four_zero_bytes_keeps_them_last(self):
        path = self.rebuilt(self.terminated)
        original = rb(path)
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        items, tail = self.user_data(path)
        self.assertEqual(([kind for kind, _ in items], tail),
                         ([b"\xa9swr", b"XMP_"], b"\x00\x00\x00\x00"))
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_a_file_without_a_file_type_box_and_the_other_extension(self):
        whole = rb(os.path.join(FIXTURES, "sample.mov"))
        path = os.path.join(self.dir, "old.qt")
        wb(path, whole[20:])
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.kinds(path), [b"wide", b"mdat", b"moov"])

    def twice(self, parts):
        packet = mp4_mod.build_box(b"XMP_", b"<x/>", "test")
        user = mp4_mod.build_box(b"udta", packet[1] + packet[1], "test")
        return parts[:-1] + [user]

    def compressed(self, parts):
        return [mp4_mod.build_box(b"cmov", b"\x00" * 8, "test")]

    def test_files_not_understood_are_refused_and_left_alone(self):
        whole = rb(os.path.join(FIXTURES, "sample.mov"))
        cases = {
            "MP4 under this name": (rb(os.path.join(FIXTURES, "sample.mp4")),
                                    "not a QuickTime file"),
            "cut short": (whole[:-50], "QuickTime file is truncated or damaged"),
            "no movie header": (whole[:4337], "QuickTime file has no single movie header"),
            "two movie headers": (whole + whole[4337:],
                                  "QuickTime file has no single movie header"),
            "text": (b"not a movie at all", "QuickTime file is truncated or damaged"),
            "two packets": (rb(self.rebuilt(self.twice)),
                            "QuickTime file has more than one XMP box"),
            "compressed header": (rb(self.rebuilt(self.compressed)),
                                  "compressed QuickTime movie headers are not supported"),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "odd.mov")
                wb(path, content)
                for action in (metacrud.read, self.fill):
                    with self.assertRaises(MetacrudError) as caught:
                        action(path)
                    self.assertEqual(str(caught.exception), self.refusal(path, message))
                self.assertEqual(rb(path), content)

    def test_the_movie_plays_the_same(self):
        if not ffmpeg_program():
            self.skipTest("ffmpeg not installed")
        for name in ("sample.mov", "sample_padded.mov", "sample_exiftool.mov"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.frames(path)
                md = metacrud.read(path)
                md.set("dc:title", ["A title"])
                md.set("dc:creator", ["Ada", "Ben"])
                metacrud.write(path, md)
                self.assertEqual(self.frames(path), before)

    def test_exiftool_reads_what_is_written(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in ("sample.mov", "sample_padded.mov", "sample_exiftool.mov"):
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("dc:title", ["A title"])
                md.set("dc:creator", ["Ada", "Ben"])
                metacrud.write(path, md)
                result = subprocess.run(
                    ["exiftool", "-validate", "-warning", "-a", "-j", "-XMP-dc:all", path],
                    capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                read = json.loads(result.stdout.decode("utf-8"))[0]
                self.assertEqual((read["Validate"], read["Title"], read["Creator"]),
                                 ("OK", "A title", ["Ada", "Ben"]))


def avif_supported():
    """Whether Pillow here reads and writes AVIF."""
    if not have("PIL"):
        return False
    return bool(importlib.import_module("PIL.features").check("avif"))


class HeifTests(Base):
    """HEIC and AVIF: the XMP packet is an item of 'meta', its bytes in a
    box at the end; the picture's bytes move but never change."""

    SAMPLES = ("sample.heic", "sample.avif", "sample_exif.avif", "sample_xmp.avif")

    def picture(self, path):
        return heif_mod._Picture(rb(path))

    def item_bytes(self, path, number):
        """The bytes of one item, wherever they are in the file."""
        data = rb(path)
        item = self.picture(path).locations.item(number)
        return b"".join(data[start:start + length] for start, length in item.places())

    def kinds(self, path):
        return [kind for kind, _ in mp4_mod.boxes_of(rb(path), "HEIF file")]

    def small(self):
        md = Metadata()
        md.set("dc:title", ["Reef"])
        md.set("dc:creator", ["Ada", "Ben"])
        return md

    def test_the_packet_is_an_item_that_describes_the_picture(self):
        for name in ("sample.heic", "sample.avif", "sample_exif.avif"):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                before = self.picture(path)
                image = self.item_bytes(path, before.primary)
                md = self.fill(path)
                self.assertEqual(metacrud.read(path), md)
                after = self.picture(path)
                number = max(before.infos.numbers()) + 1
                self.assertEqual(after.number, number)
                self.assertEqual(after.infos.numbers(), before.infos.numbers() + [number])
                entry = after.infos.entries[-1][1]
                self.assertTrue(entry.endswith(b"mimeXMP\x00application/rdf+xml\x00"))
                self.assertEqual(after.references.entries[-1][1],
                                 struct.pack(">I4sHHH", 14, b"cdsc", number, 1, before.primary))
                self.assertEqual(after.references.entries[:-1], before.references.entries)
                self.assertEqual(self.kinds(path), self.kinds(os.path.join(FIXTURES, name))
                                 + [b"mdat"])
                self.assertTrue(self.item_bytes(path, number).startswith(b"<?xpacket begin="))
                self.assertTrue(rb(path).endswith(b'<?xpacket end="w"?>'))
                self.assertEqual(self.item_bytes(path, before.primary), image)
                for item in before.locations.items:
                    self.assertEqual(self.item_bytes(path, item.number),
                                     b"".join(original[start:start + length]
                                              for start, length in item.places()))
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path), original)

    def test_the_user_is_told_when_the_pictures_bytes_move(self):
        note = [heif_mod.OFFSETS_REWRITTEN]
        for name in ("sample.heic", "sample.avif"):
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.small()
                self.assertEqual(metacrud.write(path, md), note)
                picture_at = self.picture(path).locations.items[0].places()
                md.set("dc:title", ["Reef, the second time and rather longer"])
                self.assertEqual(metacrud.write(path, md), [])
                self.assertEqual(self.picture(path).locations.items[0].places(), picture_at)
                self.assertEqual(metacrud.read(path), md)
                self.assertEqual(self.kinds(path).count(b"mdat"), 2)
                self.assertEqual(metacrud.write(path, Metadata()), note)
        path = self.copy("sample.avif")
        code, out, err = self.run_cli("set", path, "title=Reef")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err, "metacrud: %s: the picture's bytes were moved and their offsets "
                              "rewritten; the file may not come back byte for byte\n" % path)

    def test_a_packet_other_software_put_among_the_pictures_bytes(self):
        path = self.copy("sample_xmp.avif")
        original = rb(path)
        before = self.picture(path)
        image = self.item_bytes(path, before.primary)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:source"), ["By Pillow"])
        md.set("dc:title", ["Reef"])
        self.assertEqual(metacrud.write(path, md), [])
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(rb(path).count(b"By Pillow"), 1)
        self.assertEqual(self.kinds(path), [b"ftyp", b"meta", b"mdat", b"mdat"])
        self.assertEqual(len(rb(path)), len(original) + len(rb(path)) - rb(path).rindex(b"mdat") + 4)
        self.assertEqual(self.item_bytes(path, before.primary), image)
        metacrud.write(path, Metadata())
        after = self.picture(path)
        self.assertIsNone(after.number)
        self.assertEqual(after.infos.numbers(), [before.primary])
        self.assertEqual(after.references.entries, [])
        self.assertNotIn(b"iref", rb(path))
        self.assertNotIn(b"xpacket", rb(path))
        self.assertEqual(self.item_bytes(path, before.primary), image)

    def relaid(self, version, offset_size, base_size, name="sample.avif"):
        """A sample with its table of places written in another layout."""
        picture = self.picture(os.path.join(FIXTURES, name))
        table = picture.locations
        former = len(table.box()[1])
        places = {item.number: item.places() for item in table.items}
        table.version, table.offset_size, table.base_size = version, offset_size, base_size
        table.id_size = 4 if version == 2 else 2
        table.items = [self.laid(table, number, pieces) for number, pieces in places.items()]
        by = len(table.box()[1]) - former
        table.items = [self.laid(table, number, [(start + by, length)])
                       for number, [(start, length)] in places.items()]
        path = os.path.join(self.dir, "relaid" + os.path.splitext(name)[1])
        boxes = list(picture.boxes)
        boxes[picture.place] = picture._meta()
        wb(path, b"".join(raw for _, raw in boxes))
        return path

    def laid(self, table, number, places):
        (start, length), = places
        if table.offset_size:
            return heif_mod._Item(number, 0, 0, 0, [(0, start, length)])
        return heif_mod._Item(number, 0, 0, start, [(0, 0, length)])

    def test_every_layout_of_the_table_of_places(self):
        layouts = {"version 1": (1, 4, 0), "version 2": (2, 4, 0), "eight bytes": (1, 8, 0),
                   "from a base": (1, 0, 4), "base and offset": (0, 4, 4)}
        for label, layout in layouts.items():
            for name in ("sample.avif", "sample_exif.avif"):
                with self.subTest(label, file=name):
                    path = self.relaid(*layout, name=name)
                    original = rb(path)
                    primary = self.picture(path).primary
                    image = self.item_bytes(path, primary)
                    self.assertEqual(image, self.item_bytes(os.path.join(FIXTURES, name), primary))
                    md = self.fill(path)
                    self.assertEqual(metacrud.read(path), md)
                    self.assertEqual(self.item_bytes(path, primary), image)
                    self.assertEqual(self.picture(path).locations.version, layout[0])
                    metacrud.write(path, Metadata())
                    self.assertEqual(rb(path), original)

    @unittest.skipUnless(avif_supported(), "Pillow without AVIF")
    def test_the_other_layouts_are_pictures_pillow_opens(self):
        from PIL import Image, ImageChops
        with Image.open(os.path.join(FIXTURES, "sample.avif")) as image:
            wanted = image.convert("RGB")
        for layout in ((1, 4, 0), (2, 4, 0), (1, 8, 0), (1, 0, 4), (0, 4, 4)):
            with self.subTest(layout=layout):
                path = self.relaid(*layout)
                self.fill(path)
                with Image.open(path) as image:
                    self.assertIsNone(
                        ImageChops.difference(image.convert("RGB"), wanted).getbbox())

    def with_packet_inside_meta(self):
        """sample.avif with an XMP item whose bytes are in 'idat' inside
        'meta', which a table of version 1 can say."""
        packet = xmp.update_packet(None, self.small())
        picture = self.picture(self.relaid(1, 4, 0))
        held = mp4_mod.build_box(b"idat", b"padding " + packet, "test")
        added = len(held[1]) + len(heif_mod._packet_entry(2)[1]) + 16
        table = picture.locations
        table.items = [table.moved(item, added) for item in table.items]
        table.items.append(heif_mod._Item(2, 1, 0, 0, [(0, len(b"padding "), len(packet))]))
        picture.infos.entries.append(heif_mod._packet_entry(2))
        picture.parts.append(held)
        path = os.path.join(self.dir, "inside.avif")
        boxes = list(picture.boxes)
        boxes[picture.place] = picture._meta()
        wb(path, b"".join(raw for _, raw in boxes))
        return path

    def test_a_packet_kept_inside_meta_is_read_and_replaced(self):
        path = self.with_packet_inside_meta()
        primary = self.picture(path).primary
        image = self.item_bytes(path, primary)
        self.assertEqual(image, self.item_bytes(os.path.join(FIXTURES, "sample.avif"), primary))
        md = metacrud.read(path)
        self.assertEqual(md, self.small())
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.item_bytes(path, primary), image)
        self.assertEqual(self.picture(path).locations.item(2).method, 0)

    def test_files_not_understood_are_refused_and_left_alone(self):
        whole = rb(os.path.join(FIXTURES, "sample.avif"))
        filled = self.copy("sample.avif", "filled.avif")
        metacrud.write(filled, self.small())
        twice = self.picture(filled)
        twice.infos.entries.append(heif_mod._packet_entry(9))
        boxes = list(twice.boxes)
        boxes[twice.place] = twice._meta()
        elsewhere = self.picture(os.path.join(FIXTURES, "sample.avif"))
        elsewhere.locations.items[0].reference = 1
        outside = list(elsewhere.boxes)
        outside[elsewhere.place] = elsewhere._meta()
        cases = {
            "an MP4 under this name": (rb(os.path.join(FIXTURES, "sample.mp4")),
                                       heif_mod.NOT_HEIF, heif_mod.NOT_HEIF),
            "a sequence": (whole + struct.pack(">I4s", 8, b"moov"),
                           heif_mod.SEQUENCE, heif_mod.SEQUENCE),
            "cut short": (whole[:-20], "HEIF file is truncated or damaged",
                          "HEIF file is truncated or damaged"),
            "no meta": (whole[:32] + whole[267:], heif_mod.NOT_UNDERSTOOD,
                        heif_mod.NOT_UNDERSTOOD),
            "a later version of the table": (whole.replace(b"iloc\x00", b"iloc\x03"),
                                             heif_mod.NOT_UNDERSTOOD, heif_mod.NOT_UNDERSTOOD),
            "two packets": (b"".join(raw for _, raw in boxes),
                            "HEIF file has more than one XMP item",
                            "HEIF file has more than one XMP item"),
            "the picture in another file": (
                b"".join(raw for _, raw in outside), None,
                "HEIF items kept in other files are not supported"),
        }
        for label, (content, on_read, on_write) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "odd.avif")
                wb(path, content)
                if on_read is None:
                    self.assertEqual(metacrud.read(path).entries, [])
                else:
                    with self.assertRaises(MetacrudError) as caught:
                        metacrud.read(path)
                    self.assertEqual(str(caught.exception), self.refusal(path, on_read))
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.write(path, self.small())
                self.assertEqual(str(caught.exception), self.refusal(path, on_write))
                self.assertEqual(rb(path), content)

    def test_the_other_extension(self):
        path = self.copy("sample.heic", "photo.heif")
        md = self.fill(path)
        self.assertEqual(metacrud.read(path), md)

    @unittest.skipUnless(avif_supported(), "Pillow without AVIF")
    def test_pillow_sees_the_same_picture_and_the_packet(self):
        from PIL import Image, ImageChops
        for name in ("sample.avif", "sample_exif.avif", "sample_xmp.avif"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                    self.assertIsNone(
                        ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
                    self.assertEqual(dict(a.getexif()), dict(b.getexif()))
                    self.assertIn(b"Jane Doe", b.info["xmp"])

    def test_ffmpeg_decodes_the_same_picture(self):
        if not ffmpeg_program():
            self.skipTest("ffmpeg not installed")
        for name in ("sample.heic", "sample.avif"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.decoded(path)
                self.fill(path)
                self.assertEqual(self.decoded(path), before)
                md = metacrud.read(path)
                md.set("dc:title", ["Changed"])
                metacrud.write(path, md)
                self.assertEqual(self.decoded(path), before)

    def decoded(self, path):
        result = subprocess.run([ffmpeg_program(), "-loglevel", "error", "-i", path,
                                 "-f", "framemd5", "-"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"4608", result.stdout)
        return result.stdout

    def test_exiftool_reads_what_is_written(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("dc:title", ["Reef"])
                md.set("dc:creator", ["Ada", "Ben"])
                metacrud.write(path, md)
                result = subprocess.run(
                    ["exiftool", "-validate", "-warning", "-a", "-j", "-XMP-dc:all", path],
                    capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                read = json.loads(result.stdout.decode("utf-8"))[0]
                self.assertEqual((read["Validate"], read["Title"], read["Creator"]),
                                 ("OK", "Reef", ["Ada", "Ben"]))


class EpubTests(Base):
    """EPUB: the entries in the package file's <metadata>, everything else kept;
    what a book must have is not taken away unless the write is forced."""

    SAMPLES = ("sample.epub", "sample_epub2.epub", "sample_refined.epub")

    def fill_book(self, path):
        """As Base.fill, but without the empty value in an EPUB 3 book, which
        does not allow one."""
        version3 = epub_mod._Package(EpubTests.package(self, path)).version3
        return self.fill(path, keep=("local:empty",) if version3 else ())

    def package(self, path):
        """The text of the book's package file."""
        book = epub_mod._Book(rb(path))
        return book.text

    def parts(self, path, but=""):
        with zipfile.ZipFile(path) as book:
            return [(info.filename, info.compress_type, info.date_time, book.read(info.filename))
                    for info in book.infolist() if not info.filename.endswith(but or "\x00")]

    def test_every_value_comes_back(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.fill_book(path)
                got = metacrud.read(path)
                self.assertEqual(got, md)
                self.assertEqual(got.get("dc:subject"), ["sales", "finance", "north-west"])
                self.assertEqual(got.get("local:padded"), ["  leading and trailing spaces  "])
                self.assertEqual(got.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])
                self.assertEqual(got.prefixes.get("ex"), "http://example.org/ns#")
                before = rb(path)
                metacrud.write(path, got)
                self.assertEqual(rb(path), before)
                ET.fromstring(self.package(path).encode("utf-8"))

    def test_only_the_package_file_changes(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.parts(path, but=".opf")
                names = [part[0] for part in self.parts(path)]
                self.fill_book(path)
                self.assertEqual(self.parts(path, but=".opf"), before)
                self.assertEqual([part[0] for part in self.parts(path)], names)
                with zipfile.ZipFile(path) as book:
                    first = book.infolist()[0]
                    self.assertEqual((first.filename, first.compress_type),
                                     ("mimetype", zipfile.ZIP_STORED))
                    self.assertIsNone(book.testzip())

    def test_outside_the_metadata_nothing_changes(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.package(path)
                self.fill_book(path)
                after = self.package(path)
                cut = re.compile(r"<metadata\b.*</metadata>", re.S)
                declared = re.compile(r' prefix="[^"]*"')
                self.assertEqual(declared.sub("", cut.sub("", after)),
                                 declared.sub("", cut.sub("", before)))

    def test_elements_of_other_software_stay_where_they_are(self):
        kept = {"sample.epub": ['name="generator"/>'],
                "sample_epub2.epub": ["<!-- written by hand, in the way of older e-book software -->",
                                      '<meta name="cover" content="cover-image"/>',
                                      '<meta name="calibre:series" content="Samples"/>',
                                      'opf:role="aut" opf:file-as="Lee, Ann">',
                                      '<dc:identifier id="BookId" opf:scheme="UUID">'],
                "sample_refined.epub": ['<meta refines="#t1" property="title-type">main</meta>',
                                        '<meta property="belongs-to-collection">Samples</meta>',
                                        '<link rel="shelf:record" href="record.xml"/>',
                                        '<dc:identifier id="pub-id">',
                                        '<dc:title id="t1" xml:lang="en">']}
        for name, pieces in kept.items():
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill_book(path)
                text = self.package(path)
                for piece in pieces:
                    self.assertEqual(text.count(piece), 1, piece)

    def test_the_keys_are_the_books_own_elements(self):
        path = self.copy("sample_refined.epub")
        md = metacrud.read(path)
        self.assertEqual([(entry.key, entry.value) for entry in md.entries], [
            ("dc:identifier", "urn:uuid:0b0e3f0e-7c1c-4f58-8f0a-3d6c2a9b5e02"),
            ("dc:title", "Sample book"), ("dc:creator", "Ann Lee"), ("dc:creator", "Bo Chen"),
            ("dc:language", "en"), ("dcterms:modified", "2026-12-01T00:00:00Z"),
            ("rendition:layout", "reflowable"), ("shelf:mark", "B4")])
        self.assertEqual(md.prefixes["shelf"], "http://example.org/shelf/")
        self.assertEqual(md.prefixes["rendition"], "http://www.idpf.org/vocab/rendition/#")
        md.set("local:station", ["R-17"])
        md.set("dc:subject", ["reefs", "sound"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md)
        text = self.package(path)
        self.assertIn('    <meta property="local:station">R-17</meta>\n'
                      "    <dc:subject>reefs</dc:subject>\n    <dc:subject>sound</dc:subject>\n"
                      '    <meta property="metacrud:scoped">column[depth].qudt:hasUnit = unit:M'
                      "</meta>\n  </metadata>", text)
        self.assertIn(' prefix="shelf: http://example.org/shelf/ local: urn:metacrud:local/ '
                      'qudt: http://qudt.org/schema/qudt/ unit: http://qudt.org/vocab/unit/ '
                      'metacrud: urn:metacrud:1.0/">',
                      text)
        self.assertNotIn("rendition:", text.split("<metadata")[0])

    def test_an_epub_2_book_gets_named_meta_elements(self):
        path = self.copy("sample_epub2.epub")
        md = metacrud.read(path)
        self.assertEqual([entry.key for entry in md.entries],
                         ["dc:identifier", "dc:title", "dc:creator", "dc:language", "dc:date"])
        md.set("local:station", ["R-17", "R-18"])
        md.set("dc:description", ["Two lines\nand a \"quote\""], ("column", "depth"))
        metacrud.write(path, md)
        text = self.package(path)
        self.assertIn('    <meta name="@prefix local" content="urn:metacrud:local/"/>\n'
                      '    <meta name="local:station" content="R-17"/>\n'
                      '    <meta name="local:station" content="R-18"/>\n'
                      '    <meta name="column[depth].dc:description" '
                      'content="Two lines&#10;and a &quot;quote&quot;"/>\n  </metadata>', text)
        self.assertNotIn(" prefix=", text)
        self.assertEqual(metacrud.read(path), md)

    def test_adding_and_removing_gives_the_package_file_back(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.package(path)
                original = metacrud.read(path)
                self.fill_book(path)
                metacrud.write(path, original)
                self.assertEqual(self.package(path), before)

    def test_a_changed_value_keeps_the_elements_attributes(self):
        path = self.copy("sample_refined.epub")
        md = metacrud.read(path)
        md.set("dc:title", ["Another title"])
        md.set("dc:creator", ["Bo Chen", "Cy Dunn"])
        metacrud.write(path, md)
        text = self.package(path)
        self.assertIn('<dc:title id="t1" xml:lang="en">Another title</dc:title>', text)
        # The creator still wanted keeps its element; the other takes the new name.
        self.assertIn('<dc:creator id="c2">Bo Chen</dc:creator>', text)
        self.assertIn('<dc:creator id="c1">Cy Dunn</dc:creator>', text)
        self.assertEqual(text.count("<dc:creator"), 2)

    def test_what_refines_a_removed_element_goes_with_it(self):
        path = self.copy("sample_refined.epub")
        md = metacrud.read(path)
        md.set("dc:creator", ["Bo Chen"])
        metacrud.write(path, md)
        text = self.package(path)
        self.assertNotIn("Ann Lee", text)
        self.assertNotIn('refines="#c1"', text)
        self.assertIn('    <meta refines="#t1" property="title-type">main</meta>\n'
                      '    <dc:creator id="c2">Bo Chen</dc:creator>\n'
                      '    <meta refines="#c2" property="role" scheme="marc:relators">ill</meta>\n',
                      text)

    def test_a_prefix_declared_stays_while_something_uses_it(self):
        path = self.copy("sample_refined.epub")
        md = metacrud.read(path)
        md.delete("shelf:mark")
        del md.prefixes["shelf"]
        metacrud.write(path, md)
        text = self.package(path)
        self.assertNotIn("shelf:mark", text)
        self.assertIn(' prefix="shelf: http://example.org/shelf/">', text)

    def required(self, name):
        keys = ["dc:identifier", "dc:title", "dc:language"]
        return keys if name == "sample_epub2.epub" else keys + ["dcterms:modified"]

    def test_what_a_book_must_have_is_not_taken_away(self):
        for name in self.SAMPLES:
            for key in self.required(name):
                with self.subTest(file=name, key=key):
                    path = self.copy(name)
                    original = rb(path)
                    code, out, err = self.run_cli("delete", path, key)
                    self.assertEqual((code, out), (2, ""))
                    self.assertEqual(err, "metacrud: %s: an EPUB must keep %s\n" % (path, key))
                    self.assertEqual(rb(path), original)
                    md = metacrud.read(path)
                    md.delete(key)
                    self.assertEqual(metacrud.objections(path, md),
                                     ["an EPUB must keep %s" % key])
                    with self.assertRaises(MetacrudError):
                        metacrud.write(path, md)
                    self.assertEqual(rb(path), original)

    def test_changing_what_a_book_must_have_is_no_objection(self):
        path = self.copy("sample.epub")
        self.assertEqual(self.run_cli("set", path, "title=Another", "language=fr",
                                      "dc:identifier=urn:isbn:9780000000002"), (0, "", ""))
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["Another"])
        self.assertEqual(metacrud.objections(path, md), [])
        self.assertIn('<dc:identifier id="unique-identifier">urn:isbn:9780000000002<',
                      self.package(path))

    def test_force_takes_it_away_with_a_warning(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                code, out, err = self.run_cli("delete", path, "title", "--force")
                self.assertEqual((code, out), (0, ""))
                self.assertEqual(err, "metacrud: %s: an EPUB must keep dc:title\n" % path)
                self.assertEqual(metacrud.read(path).get("dc:title"), [])
                # What is gone already is not objected to again.
                self.assertEqual(self.run_cli("set", path, "local:station=R-17"), (0, "", ""))
                code, out, err = self.run_cli("clear", path, "--force")
                self.assertEqual((code, out), (0, ""))
                self.assertEqual(err.splitlines(),
                                 ["metacrud: %s: an EPUB must keep %s" % (path, key)
                                  for key in self.required(name) if key != "dc:title"])
                self.assertEqual(metacrud.read(path).entries, [])
                ET.fromstring(self.package(path).encode("utf-8"))

    def test_force_through_the_api(self):
        path = self.copy("sample.epub")
        md = metacrud.read(path)
        md.delete("dc:language")
        self.assertEqual(metacrud.write(path, md, force=True), ["an EPUB must keep dc:language"])
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(metacrud.write(path, md), [])

    def test_an_empty_value_is_refused_in_epub_3(self):
        """EPUB 3 allows no Dublin Core or <meta> element with no text but white space."""
        for name, key, value in (("sample.epub", "local:note", ""),
                                 ("sample.epub", "dc:creator", " \n "),
                                 ("sample_refined.epub", "dc:subject", "\t")):
            with self.subTest(file=name, key=key):
                path = self.copy(name)
                original = rb(path)
                md = metacrud.read(path)
                md.set(key, ["kept", value])
                objection = "EPUB 3 does not allow %s to be empty" % key
                self.assertEqual(metacrud.objections(path, md), [objection])
                with self.assertRaises(MetacrudError):
                    metacrud.write(path, md)
                self.assertEqual(rb(path), original)
                self.assertEqual(metacrud.write(path, md, force=True), [objection])
                self.assertEqual(metacrud.read(path), md)
                # What the book holds already is not objected to again.
                self.assertEqual(metacrud.objections(path, md), [])

    def test_an_empty_value_is_no_objection_in_epub_2(self):
        path = self.copy("sample_epub2.epub")
        md = metacrud.read(path)
        md.set("local:note", [""])
        md.set("dc:subject", [" "])
        self.assertEqual(metacrud.objections(path, md), [])
        self.assertEqual(metacrud.write(path, md), [])
        self.assertEqual(metacrud.read(path), md)

    def test_force_changes_nothing_for_other_formats(self):
        for name in ("sample.txt", "sample.png", "sample.odt"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                self.assertEqual(metacrud.objections(path, Metadata()), [])
                self.assertEqual(self.run_cli("clear", path, "--force"), (0, "", ""))
                self.assertEqual(metacrud.read(path).entries, [])

    def test_copy_takes_force(self):
        source = self.copy("sample.txt")
        target = self.copy("sample.epub")
        self.assertEqual(self.run_cli("copy", source, target, "--force"), (0, "", ""))

    def test_the_window_logic_asks_before_saving_over_objections(self):
        editor = gui.MetadataEditor()
        path = self.copy("sample.epub")
        editor.load(path)
        self.assertEqual(editor.objections(), [])
        titles = [index for index, entry in enumerate(editor.md.entries)
                  if entry.key == "dc:title"]
        editor.delete(titles[0])
        objections = editor.objections()
        self.assertEqual(objections, ["an EPUB must keep dc:title"])
        self.assertEqual(editor.force_question(objections),
                         "An EPUB must keep dc:title.\n\nSave anyway?")
        original = rb(path)
        with self.assertRaises(MetacrudError):
            editor.save()
        self.assertEqual(rb(path), original)
        notes = editor.save(force=True)
        self.assertEqual(editor.saved_status(notes),
                         "Saved.  Note: an EPUB must keep dc:title")
        self.assertEqual(metacrud.read(path).get("dc:title"), [])

    def with_part(self, name, part, content):
        """A copy of a sample with one more part in the package."""
        path = self.copy(name)
        with zipfile.ZipFile(path, "a") as book:
            book.writestr(part, content)
        return path

    def test_a_signed_book_is_read_but_not_changed(self):
        path = self.with_part("sample.epub", "META-INF/signatures.xml", "<signatures/>")
        original = rb(path)
        self.assertEqual(metacrud.read(path).get("dc:language"), ["en"])
        code, out, err = self.run_cli("set", path, "title=x")
        self.assertEqual((code, out, err), (2, "", self.printed(path, "EPUB is signed")))
        self.assertEqual(rb(path), original)

    def test_a_book_under_rights_management_is_refused(self):
        encryption = ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                      'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                      '<enc:CipherData><enc:CipherReference URI="%s"/></enc:CipherData>'
                      '</enc:EncryptedData></encryption>')
        locked = (("META-INF/rights.xml", "<rights/>"),
                  ("META-INF/encryption.xml", encryption % "OEBPS/content.opf"))
        for part, content in locked:
            with self.subTest(part):
                path = self.with_part("sample.epub", part, content)
                original = rb(path)
                for command in (("list", path), ("set", path, "title=x")):
                    code, out, err = self.run_cli(*command)
                    self.assertEqual((code, out, err), (2, "", self.printed(
                        path, "EPUB is under rights management")))
                self.assertEqual(rb(path), original)
        # A font tied to the book is encrypted too, and is no concern of ours.
        path = self.with_part("sample.epub", "META-INF/encryption.xml",
                              encryption % "OEBPS/fonts/one.otf")
        self.assertEqual(self.run_cli("set", path, "title=x"), (0, "", ""))

    def test_files_that_are_no_book_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.epub"))
        cases = {"cut short": whole[:len(whole) // 2],
                 "an Office file": rb(os.path.join(FIXTURES, "sample.docx")),
                 "an OpenDocument file": rb(os.path.join(FIXTURES, "sample.odt"))}
        for what, content in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "odd.epub")
                wb(path, content)
                code, out, err = self.run_cli("set", path, "title=x")
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("metacrud: "), err)
                self.assertIn("EPUB", err)
                self.assertEqual(rb(path), content)

    def test_a_package_file_laid_out_otherwise_is_refused(self):
        path = self.copy("sample_refined.epub")
        book = epub_mod._Book(rb(path))
        nested = book.text.replace("<dc:language>en</dc:language>",
                                   "<dc:language><![CDATA[en]]></dc:language>")
        with zipfile.ZipFile(path) as package:
            wb(path, epub_mod.rewritten(package, {book.path: nested.encode("utf-8")}, []))
        original = rb(path)
        code, out, err = self.run_cli("set", path, "title=x")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, self.printed(
            path, "EPUB package file is not laid out as expected"))
        self.assertEqual(rb(path), original)

    def test_epub_handler_is_chosen_by_name_among_zip_packages(self):
        self.assertEqual(metacrud.handler_for(self.copy("sample.epub")).name, "epub")


class OleOfficeTests(Base):
    """Word, Excel and PowerPoint files of the older kind: the entries are
    in the two property streams, and no other stream changes."""

    SAMPLES = ("sample.doc", "sample.xls", "sample.ppt")
    SUMMARY, DOCUMENT = ole_mod.SUMMARY, ole_mod.DOCUMENT

    def streams(self, path, but=()):
        """The content of every stream at the top level, by name."""
        held = cfb_mod.CompoundFile(rb(path))
        return {name: held.stream(name) for name in held.names() if name not in but}

    def section(self, path, stream, format_id):
        raw = cfb_mod.CompoundFile(rb(path)).stream(stream)
        return oleprops.PropertyStream(raw).section(format_id)

    def summary(self, path):
        return self.section(path, self.SUMMARY, ole_mod.SUMMARY_ID)

    def custom(self, path):
        return self.section(path, self.DOCUMENT, ole_mod.CUSTOM_ID)

    def in_code_page(self, name, code_page):
        """A sample whose property sections say they are in another code
        page, as Word writes them (its text is plain ASCII, so it stays valid)."""
        path = self.copy(name)
        data = rb(path)
        for stream in (self.SUMMARY, self.DOCUMENT):
            held = oleprops.PropertyStream(cfb_mod.CompoundFile(data).stream(stream))
            for section in held.sections:
                section.properties[oleprops.CODE_PAGE] = oleprops.code_page_value(code_page)
            data = cfb_mod.CompoundFile(data).with_stream(
                stream, held.serialized().ljust(4096, b"\x00"))
        wb(path, data)
        return path

    def renamed(self, name, old, new):
        """A sample with one of its streams given another name."""
        path = self.copy(name)
        data = bytearray(rb(path))
        entry = cfb_mod.CompoundFile(bytes(data)).top[old]
        encoded = (new + "\x00").encode("utf-16-le")
        data[entry.offset:entry.offset + 66] = encoded.ljust(64, b"\x00") + struct.pack(
            "<H", len(encoded))
        wb(path, bytes(data))
        return path

    def patched(self, name, stream, position, value):
        """A sample with bytes of one of its small streams changed."""
        path = self.copy(name)
        data = bytearray(rb(path))
        held = cfb_mod.CompoundFile(bytes(data))
        place = held._mini_places(held.top[stream])[position // 64] + position % 64
        data[place:place + len(value)] = value
        wb(path, bytes(data))
        return path

    def test_no_other_stream_changes(self):
        ours = (self.SUMMARY, self.DOCUMENT)
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.streams(path, but=ours)
                md = self.fill(path)
                self.assertEqual(metacrud.read(path), md)
                self.assertEqual(self.streams(path, but=ours), before)
                metacrud.write(path, Metadata())
                self.assertEqual(self.streams(path, but=ours), before)
                self.assertEqual(metacrud.read(path).entries, [])

    def test_the_standard_fields(self):
        path = self.copy("sample.doc")
        md = Metadata()
        md.set("dc:title", ["Survey \u2014 caf\u00e9"])
        md.set("dc:creator", ["Ada", "Ben"])
        md.set("dc:subject", ["reef", "sound"])
        md.set("dc:description", ["Two lines\nof it"])
        md.set("cp:lastModifiedBy", ["Cy"])
        md.set("cp:revision", ["7"])
        md.set("cp:category", ["Reports"])
        md.set("dcterms:created", ["2026-12-01T08:30:00Z"])
        md.set("dcterms:modified", ["2026-12-02T09:45:10.5Z"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        summary = self.summary(path)
        self.assertEqual({number: summary.text(number) for number in (2, 4, 5, 6, 8, 9)},
                         {2: "Survey \u2014 caf\u00e9", 4: "Ada; Ben", 5: "reef; sound",
                          6: "Two lines\nof it", 8: "Cy", 9: "7"})
        self.assertEqual(oleprops.time_of(summary.properties[12]),
                         (datetime.datetime(2026, 12, 1, 8, 30) - datetime.datetime(1601, 1, 1))
                         // datetime.timedelta(microseconds=1) * 10)
        self.assertEqual(oleprops.time_of(summary.properties[13]) % 10_000_000, 5_000_000)
        self.assertEqual(
            self.section(path, self.DOCUMENT, ole_mod.DOCUMENT_ID).text(2), "Reports")
        # What LibreOffice kept there and metacrud has no key for is still there.
        self.assertEqual(summary.text(7), "Normal.dotm")
        self.assertEqual(self.custom(path).names()[2], "AppVersion")
        self.assertEqual(metacrud.read(path).opaque, ["AppVersion"])

    def test_other_keys_are_named_properties(self):
        path = self.copy("sample.xls")
        md = metacrud.read(path)
        md.set("local:project", ["Alpha"])
        md.set("dc:language", ["en", "fr"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        custom = self.custom(path)
        named = {name: custom.text(number) for number, name in custom.names().items()}
        self.assertEqual(named["AppVersion"], "3.1")
        self.assertEqual(named["local:project"], "Alpha")
        self.assertEqual((named["dc:language"], named["dc:language#2"]), ("en", "fr"))
        self.assertEqual(named["column[depth].qudt:hasUnit"], "unit:M")
        self.assertEqual(named["@prefix qudt"], "http://qudt.org/schema/qudt/")
        self.assertEqual(metacrud.read(path).opaque, ["AppVersion"])

    def test_a_value_a_field_cannot_hold_exactly_is_a_named_property(self):
        cases = {"dc:title": ["  padded  "], "dc:creator": ["Roe; Bob"],
                 "dcterms:created": ["2026-12-01"], "dcterms:modified": ["last week"],
                 "cp:revision": ["3", "4"]}
        path = self.copy("sample.doc")
        md = Metadata()
        for key, values in cases.items():
            md.set(key, values)
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        summary = self.summary(path)
        for number in (2, 4, 9, 12, 13):
            self.assertNotIn(number, summary.properties)
        names = set(self.custom(path).names().values())
        self.assertTrue({"dc:title", "dc:creator", "dcterms:created", "cp:revision",
                         "cp:revision#2"} <= names)

    def test_a_code_page_as_word_writes(self):
        path = self.in_code_page("sample.doc", 1252)
        self.assertEqual(metacrud.read(path).get("dc:creator"), ["python-docx"])
        md = metacrud.read(path)
        md.set("dc:title", ["Caf\u00e9"])
        md.set("dc:description", ["Snow \u2603"])
        md.set("local:project", ["Alpha"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        summary = self.summary(path)
        self.assertEqual(summary.code_page, 1252)
        self.assertIn(b"Caf\xe9\x00", summary.properties[2])
        self.assertNotIn(6, summary.properties)
        custom = self.custom(path)
        self.assertEqual(custom.code_page, 65001)
        named = {name: custom.text(number) for number, name in custom.names().items()}
        self.assertEqual((named["dc:description"], named["AppVersion"], named["local:project"]),
                         ("Snow \u2603", "14.0000", "Alpha"))

    def test_named_properties_stay_in_their_code_page_when_it_holds_them(self):
        path = self.in_code_page("sample.xls", 1252)
        md = metacrud.read(path)
        md.set("local:project", ["Caf\u00e9"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.custom(path).code_page, 1252)

    def test_a_second_write_does_not_make_the_file_longer(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.fill(path)
                length = len(rb(path))
                md.set("dc:title", ["Changed"])
                md.set("local:more", ["x" * 500])
                metacrud.write(path, md)
                self.assertEqual(len(rb(path)), length)
                self.assertEqual(metacrud.read(path), md)

    def test_a_stream_reuses_its_sectors_and_gets_more_at_the_end(self):
        path = self.copy("sample.ppt")
        original = rb(path)
        self.assertGreater(len(self.streams(path)[self.SUMMARY]), 500000)
        md = metacrud.read(path)
        md.set("dc:title", ["Reef"])
        metacrud.write(path, md)
        self.assertLess(len(rb(path)) - len(original), 3 * 4096)
        picture = self.summary(os.path.join(FIXTURES, "sample.ppt")).properties[17]
        self.assertEqual(self.summary(path).properties[17], picture)
        md.set("dc:description", ["x" * 100000])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.summary(path).properties[17], picture)

    def test_what_is_taken_away_is_gone_from_the_file(self):
        path = self.copy("sample.doc")
        self.assertIn(b"python-docx", rb(path))
        md = metacrud.read(path)
        md.delete("dc:creator")
        md.delete("dc:description")
        md.set("local:secret", ["XYZZY-4711"])
        metacrud.write(path, md)
        self.assertNotIn(b"python-docx", rb(path))
        md.delete("local:secret")
        metacrud.write(path, md)
        self.assertNotIn(b"XYZZY", rb(path))

    def test_a_table_that_is_full_gets_another_sector(self):
        path = self.copy("sample.doc")
        md = metacrud.read(path)
        md.set("dc:description", ["x" * 200000])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        held = cfb_mod.CompoundFile(rb(path))
        self.assertGreater(held.fat_count, cfb_mod.CompoundFile(
            rb(os.path.join(FIXTURES, "sample.doc"))).fat_count)
        self.assertEqual(self.streams(path, but=(self.SUMMARY, self.DOCUMENT)),
                         self.streams(os.path.join(FIXTURES, "sample.doc"),
                                      but=(self.SUMMARY, self.DOCUMENT)))

    def test_a_file_grows_past_what_its_header_can_list(self):
        """The header names 109 sectors of the table; a file that needs
        more gets a sector that continues the list."""
        path = self.copy("sample.doc")
        ours = (self.SUMMARY, self.DOCUMENT)
        before = self.streams(path, but=ours)
        self.assertEqual(cfb_mod.CompoundFile(rb(path)).difat_count, 0)
        md = metacrud.read(path)
        md.set("dc:description", ["x" * 8000000])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        held = cfb_mod.CompoundFile(rb(path))
        self.assertEqual(held.difat_count, 1)
        self.assertGreater(held.fat_count, 109)
        self.assertEqual(self.streams(path, but=ours), before)
        md.set("dc:description", ["y" * 16400000])
        md.set("dc:title", ["Reef"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(cfb_mod.CompoundFile(rb(path)).difat_count, 2)
        self.assertEqual(self.streams(path, but=ours), before)
        md.set("dc:description", ["short"])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(self.streams(path, but=ours), before)

    def test_libreoffice_opens_a_file_that_grew_past_its_header(self):
        if not shutil.which("soffice"):
            self.skipTest("LibreOffice not installed")
        path = self.copy("sample.doc")
        md = metacrud.read(path)
        md.set("dc:title", ["Reef"])
        # Many values of moderate length: LibreOffice does not read one
        # property of several megabytes, whatever the file is like.
        for number in range(400):
            md.set("local:note%d" % number, [("%d " % number) * 5000])
        metacrud.write(path, md)
        self.assertEqual(cfb_mod.CompoundFile(rb(path)).difat_count, 1)
        saved = metacrud.read(self.converted(path, "docx"))
        self.assertEqual(saved.get("dc:title"), ["Reef"])
        for number in range(400):
            self.assertEqual(saved.get("local:note%d" % number),
                             md.get("local:note%d" % number))

    def test_files_not_handled_are_refused_and_left_alone(self):
        whole = rb(os.path.join(FIXTURES, "sample.doc"))
        cases = {
            "another compound file": (rb(self.renamed("sample.doc", "WordDocument", "Other")),
                                      ole_mod.NOT_OFFICE),
            "cut short": (whole[:3000], cfb_mod.DAMAGED),
            "a header that is wrong": (whole[:30] + b"\x0a\x00" + whole[32:], cfb_mod.DAMAGED),
            "a document with a password": (
                rb(self.patched("sample.doc", "WordDocument", 11, b"\x01")), ole_mod.PROTECTED),
            "a workbook with a password": (
                rb(self.patched("sample.xls", "Workbook", 20, b"\x2f\x00")), ole_mod.PROTECTED),
            "slides with a password": (
                rb(self.patched("sample.ppt", "Current User", 12, bytes.fromhex("DFC4D1F3"))),
                ole_mod.PROTECTED),
            "a newer document under a password": (
                rb(self.renamed("sample.doc", "\x01Ole", "EncryptedPackage")),
                ole_mod.PROTECTED),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "odd.doc")
                wb(path, content)
                for action in (metacrud.read, self.fill):
                    with self.assertRaises(MetacrudError) as caught:
                        action(path)
                    self.assertEqual(str(caught.exception), self.refusal(path, message))
                self.assertEqual(rb(path), content)

    def test_a_signed_file_is_read_and_not_changed(self):
        path = self.renamed("sample.doc", "\x01Ole", "_signatures")
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:creator"), ["python-docx"])
        md.set("dc:title", ["Changed"])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, md)
        self.assertEqual(str(caught.exception), self.refusal(path, ole_mod.SIGNED))
        self.assertEqual(rb(path), original)

    def test_a_file_without_property_streams_is_read_and_not_changed(self):
        path = self.renamed("sample.doc", self.SUMMARY, "Elsewhere")
        original = rb(path)
        self.assertEqual(metacrud.read(path).get("dc:creator"), [])
        with self.assertRaises(MetacrudError) as caught:
            self.fill(path)
        self.assertEqual(str(caught.exception), self.refusal(path, ole_mod.NO_PROPERTIES))
        self.assertEqual(rb(path), original)

    def test_other_compound_files_are_not_supported(self):
        for name in ("setup.msi", "mail.msg"):
            with self.subTest(name):
                path = self.copy("sample.doc", name)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertIn("unsupported format", str(caught.exception))

    def test_the_other_extensions(self):
        for name, sample in (("letter.dot", "sample.doc"), ("book.xlt", "sample.xls"),
                             ("show.pps", "sample.ppt"), ("deck.pot", "sample.ppt")):
            with self.subTest(name):
                path = self.copy(sample, name)
                md = metacrud.read(path)
                md.set("dc:title", ["Reef"])
                metacrud.write(path, md)
                self.assertEqual(metacrud.read(path), md)

    def converted(self, path, target):
        """A file as LibreOffice saves it in another format."""
        out = os.path.join(self.dir, "converted")
        profile = "-env:UserInstallation=" + pathlib.Path(self.dir, "profile").as_uri()
        result = subprocess.run(
            ["soffice", profile, "--headless", "--convert-to", target, "--outdir", out, path],
            capture_output=True, timeout=600)
        self.assertEqual(result.returncode, 0, result.stderr)
        made = os.listdir(out)
        self.assertEqual(len(made), 1, result.stderr)
        return os.path.join(out, made[0])

    def test_libreoffice_opens_the_file_and_shows_the_values(self):
        if not shutil.which("soffice"):
            self.skipTest("LibreOffice not installed")
        for name, target in (("sample.doc", "docx"), ("sample.xls", "xlsx"),
                             ("sample.ppt", "pptx")):
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("dc:title", ["Survey \u2014 caf\u00e9 \u2603"])
                md.set("dc:creator", ["Ada", "Ben"])
                md.set("dc:subject", ["reef"])
                md.set("local:project", ["Alpha"])
                md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
                metacrud.write(path, md)
                saved = metacrud.read(self.converted(path, target))
                for key in ("dc:title", "dc:creator", "dc:subject", "local:project"):
                    self.assertEqual(saved.get(key), md.get(key))
                self.assertEqual(saved.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])
                shutil.rmtree(os.path.join(self.dir, "converted"))

    def windows_property(self, path, name):
        """What Windows itself shows for a property of a file, as Explorer does."""
        script = ("$folder = (New-Object -ComObject Shell.Application).Namespace('%s'); "
                  "$item = $folder.ParseName('%s'); "
                  "($item.ExtendedProperty('%s') -join '; ')"
                  % (os.path.dirname(path), os.path.basename(path), name))
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                 script], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8", "replace").strip()

    @unittest.skipUnless(os.name == "nt", "needs Windows")
    def test_windows_shows_the_title_and_authors(self):
        """Windows reads these properties itself, with no Office installed;
        this is what Explorer's Details pane shows, not what Word shows."""
        path = self.copy("sample.doc")
        if self.windows_property(path, "System.Author") != "python-docx":
            self.skipTest("Windows shows no properties for .doc files here")
        md = metacrud.read(path)
        md.set("dc:title", ["Survey"])
        md.set("dc:creator", ["Ada", "Ben"])
        md.set("dc:subject", ["reef"])
        metacrud.write(path, md)
        self.assertEqual(self.windows_property(path, "System.Title"), "Survey")
        self.assertEqual(self.windows_property(path, "System.Author"), "Ada; Ben")
        self.assertEqual(self.windows_property(path, "System.Keywords"), "reef")


class TarTests(Base):
    """tar: the block is a record in a pax global header at the start of
    the archive; nothing else in the archive changes."""

    SAMPLES = ("sample.tar", "sample_ustar.tar", "sample_pax.tar", "sample_git.tar",
               "sample_gnutar.tar")
    BLOCK = ("---metacrud 1.0---\n@prefix dc = http://purl.org/dc/elements/1.1/\n"
             "dc:title = Survey\n---end---")

    def titled(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        return md

    def contents(self, path):
        """Every member of an archive: its name, kind, size, time and bytes."""
        with tarfile.open(path, mode="r:") as archive:
            return [(member.name, member.type, member.size, member.mtime,
                     archive.extractfile(member).read() if member.isfile() else None)
                    for member in archive.getmembers()]

    def test_a_global_header_is_put_before_the_first_member(self):
        for name in ("sample.tar", "sample_ustar.tar", "sample_pax.tar", "sample_gnutar.tar"):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                metacrud.write(path, self.titled())
                data = rb(path)
                record = b"112 METACRUD.block=" + self.BLOCK.encode("utf-8") + b"\n"
                self.assertEqual(len(record), 112)
                self.assertEqual(data[:100].rstrip(b"\x00"), b"pax_global_header")
                self.assertEqual(data[156:157], b"g")
                self.assertEqual(data[124:136], b"%011o\x00" % len(record))
                self.assertEqual(data[512:1024], record.ljust(512, b"\x00"))
                self.assertEqual(data[1024:], original)
                self.assertEqual(metacrud.read(path), self.titled())
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path), original)

    def test_the_members_are_what_they_were(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.contents(path)
                md = self.fill(path)
                self.assertEqual(metacrud.read(path), md)
                self.assertEqual(self.contents(path), before)
                with tarfile.open(path, mode="r:") as archive:
                    self.assertIn("METACRUD.block", archive.pax_headers)

    def test_a_global_header_already_there_gets_the_record(self):
        path = self.copy("sample_git.tar")
        original = rb(path)
        commit = b"52 comment=0123456789abcdef0123456789abcdef01234567\n"
        self.assertEqual(original[512:512 + len(commit)], commit)
        metacrud.write(path, self.titled())
        data = rb(path)
        record = b"112 METACRUD.block=" + self.BLOCK.encode("utf-8") + b"\n"
        self.assertEqual(data[512:1024], (commit + record).ljust(512, b"\x00"))
        self.assertEqual(data[:124] + data[136:148] + data[156:512],
                         original[:124] + original[136:148] + original[156:512])
        self.assertEqual(data[1024:], original[1024:])
        with tarfile.open(path, mode="r:") as archive:
            self.assertEqual(archive.pax_headers["comment"],
                             "0123456789abcdef0123456789abcdef01234567")
        md = self.titled()
        md.set("dc:description", ["x" * 3000])
        metacrud.write(path, md)
        self.assertEqual(metacrud.read(path), md)
        self.assertEqual(rb(path)[512:512 + len(commit)], commit)
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_the_length_of_a_record_counts_its_own_digits(self):
        for size in (1, 70, 76, 77, 78, 79, 80, 975, 976, 977, 9972, 9973, 9974, 99970):
            with self.subTest(size=size):
                record = tar_mod._record(b"METACRUD.block", b"v" * size)
                length = record.partition(b" ")[0]
                self.assertEqual(int(length), len(record))
                self.assertEqual(tar_mod._records(record), [(b"METACRUD.block", record)])

    def test_gnu_tar_lists_and_extracts_the_same_without_a_word(self):
        if not shutil.which("tar"):
            self.skipTest("tar not installed")
        self.read_the_same_by("tar")

    def test_bsdtar_lists_and_extracts_the_same_without_a_word(self):
        """bsdtar is libarchive's tar, which macOS's and Windows' tar are."""
        if not shutil.which("bsdtar"):
            self.skipTest("bsdtar not installed")
        self.read_the_same_by("bsdtar")

    def read_the_same_by(self, program):
        """Have a tar program list and extract each sample before and after
        it is filled, and expect the same."""
        for name in ("sample.tar", "sample_pax.tar", "sample_git.tar", "sample_gnutar.tar"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.listed(path, program)
                extracted = self.extracted(path, "before-" + name, program)
                self.assertEqual(len(extracted), 2)
                self.fill(path)
                self.assertEqual(self.listed(path, program), before)
                self.assertEqual(self.extracted(path, "after-" + name, program), extracted)

    def extracted(self, path, folder, program):
        """The files tar takes out of an archive, as (name, content) pairs.
        The names are compared with tar's own and not with tarfile's: from a
        plain archive Windows' tar reads a name in the Windows code page."""
        out = os.path.join(self.dir, folder)
        os.mkdir(out)
        result = subprocess.run([program, "-xf", path, "-C", out], capture_output=True)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        return sorted((os.path.relpath(os.path.join(where, each), out),
                       rb(os.path.join(where, each)))
                      for where, _, files in os.walk(out) for each in files)

    def listed(self, path, program):
        result = subprocess.run([program, "-tvf", path], capture_output=True)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return result.stdout

    def with_records(self, whole, records):
        """sample_git.tar with other bytes for its global header's records."""
        size = b"%011o\x00" % len(records)
        header = whole[:124] + size + whole[136:148] + b" " * 8 + whole[156:512]
        header = header[:148] + b"%06o\x00 " % sum(header) + header[156:]
        return header + records.ljust(512, b"\x00") + whole[1024:]

    def test_files_not_understood_are_refused_and_left_alone(self):
        whole = rb(os.path.join(FIXTURES, "sample_git.tar"))
        compressed = io.BytesIO()
        with gzip.GzipFile(fileobj=compressed, mode="wb", mtime=0) as packed:
            packed.write(whole)
        cases = {
            "text": (b"not an archive\n" * 40, tar_mod.NOT_TAR),
            "too short": (whole[:300], tar_mod.NOT_TAR),
            "not whole blocks": (whole + b"x", tar_mod.NOT_TAR),
            "compressed": (compressed.getvalue(), tar_mod.NOT_TAR),
            "a header changed": (whole[:20] + b"X" + whole[21:], tar_mod.NOT_TAR),
            "a block that is no block": (
                self.with_records(whole, b"33 METACRUD.block=something else\n"),
                tar_mod.NOT_UNDERSTOOD),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "odd.tar")
                wb(path, content)
                for action in (metacrud.read, self.fill):
                    with self.assertRaises(MetacrudError) as caught:
                        action(path)
                    self.assertEqual(str(caught.exception), self.refusal(path, message))
                self.assertEqual(rb(path), content)

    def test_compressed_archives_are_not_supported(self):
        whole = rb(os.path.join(FIXTURES, "sample.tar"))
        for name in ("archive.tar.gz", "archive.tgz"):
            with self.subTest(name):
                path = os.path.join(self.dir, name)
                with gzip.open(path, "wb") as packed:
                    packed.write(whole)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertIn("unsupported format", str(caught.exception))

    def test_an_archive_with_no_members_is_read_and_not_written(self):
        path = self.copy("sample_empty.tar")
        original = rb(path)
        self.assertEqual(metacrud.read(path).entries, [])
        self.assertEqual(metacrud.write(path, Metadata()), [])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, self.titled())
        self.assertEqual(str(caught.exception), self.refusal(path, tar_mod.NO_MEMBERS))
        self.assertEqual(rb(path), original)


class JsonTests(Base):
    """A JSON file keeps its entries in a 'metacrud' member of its top-level
    object, as JSON-LD or in the plain form; nothing else in the file changes."""

    LOCAL = "urn:metacrud:local/"
    DC = "http://purl.org/dc/elements/1.1/"
    FILES = ["sample.json", "sample_compact.json", "sample_crlf.json", "sample_empty.json",
             "sample.jsonld", "sample_vocab.jsonld"]

    def described(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("dc:creator", ["Ada", "Zo\u00eb"])
        md.set("local:project", ["Alpha"])
        md.set("dcterms:license", ["https://example.org/license"])
        md.set("cp:revision", ["3"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        md.set("dc:subject", ["reef", "unit:M"], ("column", "depth"))
        md.set("local:note", ["warm"], ("column", "temp"))
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        md.set("qudt:hasUnit", ["unit:FT"], ("column", "depth", ("sheet", "Summary")))
        md.set("local:checked", ["yes"], ("page", "2"))
        return md

    def document(self, path):
        return json.loads(rb(path).decode("utf-8-sig"))

    def test_the_json_ld_form(self):
        path = self.copy("sample.json")
        metacrud.write(path, self.described())
        self.assertEqual(self.document(path)["metacrud"], {
            "@context": {
                "@vocab": self.LOCAL,
                "dc": self.DC,
                "dcterms": "http://purl.org/dc/terms/",
                "cp": {"@id": "http://schemas.openxmlformats.org/package/2006/metadata/"
                              "core-properties", "@prefix": True},
                "qudt": "http://qudt.org/schema/qudt/",
                "unit": "http://qudt.org/vocab/unit/",
                "csvw": "http://www.w3.org/ns/csvw#",
                "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
                "metacrud": "urn:metacrud:1.0/",
            },
            "@id": "",
            "dc:title": "Survey",
            "dc:creator": ["Ada", "Zo\u00eb"],
            "project": "Alpha",
            "dcterms:license": {"@id": "https://example.org/license"},
            "cp:revision": "3",
            "csvw:tableSchema": {"csvw:column": {"@list": [
                {"csvw:name": "depth", "qudt:hasUnit": {"@id": "unit:M"},
                 "dc:subject": ["reef", {"@id": "unit:M"}]},
                {"csvw:name": "temp", "note": "warm"},
            ]}},
            "csvw:table": [{"rdfs:label": "Summary", "reviewed": "yes",
                            "csvw:tableSchema": {"csvw:column": {"@list": [
                                {"csvw:name": "depth", "qudt:hasUnit": {"@id": "unit:FT"}}]}}}],
            "metacrud:part": [{"metacrud:partType": "page", "metacrud:partName": "2",
                              "checked": "yes"}],
        })
        self.assertEqual(metacrud.read(path), self.described())

    def test_a_sheet_stored_as_a_part_is_still_read(self):
        """What was written before a sheet became a table."""
        path = os.path.join(self.dir, "former.json")
        member = {
            "@context": {"@vocab": self.LOCAL, "qudt": "http://qudt.org/schema/qudt/",
                         "unit": "http://qudt.org/vocab/unit/", "metacrud": "urn:metacrud:1.0/"},
            "@id": "",
            "metacrud:part": [{"metacrud:partType": "sheet", "metacrud:partName": "Summary",
                              "reviewed": "yes"}],
            "metacrud:scoped": ["sheet[Summary].column[depth].qudt:hasUnit = unit:M"]}
        wb(path, json.dumps({"rows": 3, "metacrud": member}).encode("utf-8"))
        md = metacrud.read(path)
        self.assertEqual(md.get("local:reviewed", ("sheet", "Summary")), ["yes"])
        depth = ("column", "depth", ("sheet", "Summary"))
        self.assertEqual(md.get("qudt:hasUnit", depth), ["unit:M"])
        md.set("local:reviewed", ["twice"], ("sheet", "Summary"))
        metacrud.write(path, md)
        stored = self.document(path)["metacrud"]
        self.assertEqual(stored["csvw:table"], [{
            "rdfs:label": "Summary", "reviewed": "twice",
            "csvw:tableSchema": {"csvw:column": {"@list": [
                {"csvw:name": "depth", "qudt:hasUnit": {"@id": "unit:M"}}]}}}])
        self.assertNotIn("metacrud:part", stored)
        self.assertNotIn("metacrud:scoped", stored)

    def test_the_plain_form(self):
        path = self.copy("sample.json")
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("local:project", ["Alpha"])
        md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        metacrud.write(path, md, json_form="plain")
        self.assertEqual(self.document(path)["metacrud"], {
            "prefixes": {"dc": self.DC, "local": self.LOCAL,
                         "qudt": "http://qudt.org/schema/qudt/",
                         "unit": "http://qudt.org/vocab/unit/"},
            "entries": {"dc:title": ["Survey"], "local:project": ["Alpha"],
                        "column[depth].qudt:hasUnit": ["unit:M"]},
        })

    def test_everything_reads_back_in_both_forms(self):
        for name in self.FILES:
            for form in ("json-ld", "plain"):
                with self.subTest(file=name, form=form):
                    path = self.copy(name)
                    md = self.fill(path)
                    md.set("csvw:name", ["Depth"], ("column", "depth"))
                    metacrud.write(path, md, json_form=form, keep_form=False)
                    self.assertEqual(metacrud.read(path), md)
                    self.assertEqual(jsonmember.form_of(self.document(path)["metacrud"]), form)

    def test_the_member_is_added_last_in_the_files_own_layout(self):
        md = Metadata()
        md.set("dc:title", ["Caf\u00e9"])
        md.set("local:project", ["Alpha"])
        expected = {
            "sample.json":
                ',\n  "metacrud": {\n    "@context": {\n      "@vocab": "urn:metacrud:local/",\n'
                '      "dc": "%s"\n    },\n    "@id": "",\n    "dc:title": "Caf\u00e9",\n'
                '    "project": "Alpha"\n  }\n}\n' % self.DC,
            "sample_compact.json":
                ',"metacrud":{"@context":{"@vocab":"urn:metacrud:local/","dc":"%s"},"@id":"",'
                '"dc:title":"Caf\\u00e9","project":"Alpha"}}' % self.DC,
            "sample_crlf.json":
                ',\r\n\t"metacrud": {\r\n\t\t"@context": {\r\n\t\t\t"@vocab": '
                '"urn:metacrud:local/",\r\n\t\t\t"dc": "%s"\r\n\t\t},\r\n\t\t"@id": "",\r\n'
                '\t\t"dc:title": "Caf\\u00e9",\r\n\t\t"project": "Alpha"\r\n\t}\r\n}\r\n' % self.DC,
            "sample_empty.json":
                '{"metacrud": {"@context": {"@vocab": "urn:metacrud:local/", "dc": "%s"}, '
                '"@id": "", "dc:title": "Caf\\u00e9", "project": "Alpha"}}\n' % self.DC,
        }
        for name, tail in expected.items():
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path).decode("utf-8")
                metacrud.write(path, md)
                written = rb(path).decode("utf-8")
                self.assertTrue(written.endswith(tail), written)
                kept = len(written) - len(tail)
                self.assertEqual(written[:kept], original[:kept])
                metacrud.write(path, Metadata())
                self.assertEqual(rb(path).decode("utf-8"), original)

    def test_a_file_in_plain_ascii_stays_so(self):
        path = self.copy("sample_compact.json")
        md = Metadata()
        md.set("dc:title", ["Caf\u00e9 \u2603"])
        metacrud.write(path, md)
        rb(path).decode("ascii")
        self.assertEqual(metacrud.read(path), md)
        path = self.copy("sample.json")
        metacrud.write(path, md)
        self.assertIn("Caf\u00e9 \u2603".encode("utf-8"), rb(path))

    def test_a_member_that_is_not_last_is_changed_and_removed_where_it_is(self):
        for position, text in {
            "first": '{\n "metacrud": {"entries": {"dc:title": ["Old"]}, "prefixes": {}},\n "a": 1\n}\n',
            "middle": '{"a": 1, "metacrud": {"entries": {"dc:title": ["Old"]}, "prefixes": {}}, "b": 2}',
            "only": '{ "metacrud": {"entries": {"dc:title": ["Old"]}, "prefixes": {}} }',
        }.items():
            with self.subTest(position=position):
                path = os.path.join(self.dir, position + ".json")
                wb(path, text.encode("utf-8"))
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["Old"])
                md.set("dc:title", ["New"])
                metacrud.write(path, md)
                written = rb(path).decode("utf-8")
                start, end = text.index('{"entries"'), text.index('{}}') + 3
                self.assertEqual(written[:start], text[:start])
                self.assertTrue(written.endswith(text[end:]))
                self.assertEqual(metacrud.read(path), md)
                metacrud.write(path, Metadata())
                document = self.document(path)
                self.assertNotIn("metacrud", document)
                self.assertEqual(document, {key: value for key, value in json.loads(text).items()
                                            if key != "metacrud"})

    def test_a_file_keeps_the_form_it_has(self):
        path = self.copy("sample.json")
        self.assertEqual(self.run_cli("set", path, "--json-form", "plain", "title=One"),
                         (0, "", ""))
        self.assertEqual(jsonmember.form_of(self.document(path)["metacrud"]), "plain")
        self.assertEqual(self.run_cli("set", path, "project=Alpha"), (0, "", ""))
        self.assertEqual(self.document(path)["metacrud"]["entries"],
                         {"dc:title": ["One"], "local:project": ["Alpha"]})
        self.assertEqual(self.run_cli("set", path, "--json-form", "json-ld", "title=Two"),
                         (0, "", ""))
        ours = self.document(path)["metacrud"]
        self.assertEqual((ours["dc:title"], ours["project"]), ("Two", "Alpha"))
        self.assertEqual(self.run_cli("add", path, "keywords=reef"), (0, "", ""))
        self.assertEqual(jsonmember.form_of(self.document(path)["metacrud"]), "json-ld")

    def test_the_configuration_names_the_form_of_a_new_file_only(self):
        named = os.path.join(self.dir, "metacrud.conf")
        wb(named, b"[json]\nform = plain\n")
        with mock.patch.dict(os.environ, {"METACRUD_CONFIG": named}):
            fresh = self.copy("sample.json")
            self.assertEqual(self.run_cli("set", fresh, "title=One"), (0, "", ""))
            self.assertEqual(jsonmember.form_of(self.document(fresh)["metacrud"]), "plain")
            linked = self.copy("sample_compact.json")
            metacrud.write(linked, self.described())
            self.assertEqual(self.run_cli("set", linked, "title=One"), (0, "", ""))
            self.assertEqual(jsonmember.form_of(self.document(linked)["metacrud"]), "json-ld")
            other = self.copy("sample_empty.json")
            self.assertEqual(self.run_cli("set", other, "--json-form", "json-ld", "title=One"),
                             (0, "", ""))
            self.assertEqual(jsonmember.form_of(self.document(other)["metacrud"]), "json-ld")
            self.assertEqual(metacrud.load_config().json_form, "plain")
            wb(named, b"[json]\nform = yaml\n")
            code, out, err = self.run_cli("set", fresh, "title=Two")
            self.assertEqual((code, out), (2, ""))
            self.assertEqual(err, "metacrud: %s: form in [json] is 'yaml'; write one of: "
                                  "json-ld, plain\n" % named)

    def test_an_unknown_form_is_refused(self):
        path = self.copy("sample.json")
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, self.described(), json_form="yaml")
        self.assertEqual(str(caught.exception), self.refusal(path, "unknown JSON form 'yaml'"))

    def test_a_bare_name_that_is_also_a_prefix_keeps_its_prefix(self):
        path = self.copy("sample.json")
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("local:dc", ["odd"])
        md.set("local:project", ["Alpha"])
        metacrud.write(path, md)
        ours = self.document(path)["metacrud"]
        self.assertEqual((ours["local:dc"], ours["project"]), ("odd", "Alpha"))
        self.assertEqual(ours["@context"]["local"], self.LOCAL)
        self.assertEqual(metacrud.read(path), md)

    def test_a_key_that_names_its_part_is_a_line(self):
        path = self.copy("sample.json")
        md = Metadata()
        md.set("csvw:name", ["Depth"], ("column", "depth"))
        metacrud.write(path, md)
        self.assertEqual(self.document(path)["metacrud"]["metacrud:scoped"],
                         ["column[depth].csvw:name = Depth"])
        self.assertEqual(metacrud.read(path), md)

    def test_files_not_understood_are_refused_and_left_alone(self):
        ld = '{"metacrud": {"@context": {"@vocab": "urn:metacrud:local/"%s}%s}}'
        cases = {
            "not JSON": ('{"a": 1', json_mod.NOT_JSON),
            "not UTF-8": (b'{"a": "\xff"}', json_mod.NOT_JSON),
            "a list": ('[{"a": 1}]', json_mod.NOT_AN_OBJECT),
            "a number": ("5", json_mod.NOT_AN_OBJECT),
            "someone else's member": ('{"metacrud": "Penguin"}', jsonmember.UNREADABLE),
            "neither form": ('{"metacrud": {"entries": {}}}', jsonmember.UNREADABLE),
            "values not lists": ('{"metacrud": {"entries": {"dc:x": "y"}, "prefixes": {}}}',
                                 jsonmember.UNREADABLE),
            "the member twice": ('{"metacrud": {"entries": {}, "prefixes": {}}, "a": 1, '
                                 '"metacrud": {"entries": {}, "prefixes": {}}}', json_mod.TWICE),
            "another vocabulary": ('{"metacrud": {"@context": {"@vocab": "http://example.org/"}}}',
                                   jsonmember.UNREADABLE),
            "a context by address": ('{"metacrud": {"@context": "http://example.org/c"}}',
                                     jsonmember.UNREADABLE),
            "about something else": (ld % ("", ', "@id": "http://example.org/x"'),
                                     jsonmember.UNREADABLE),
            "a nested value": (ld % ("", ', "x": {"y": "z"}'), jsonmember.UNREADABLE),
            "a typed value": (ld % ("", ', "x": {"@value": "1", "@type": "xsd:integer"}'),
                              jsonmember.UNREADABLE),
            "a number for a value": (ld % ("", ', "x": 5'), jsonmember.UNREADABLE),
            "an undeclared prefix": (ld % ("", ', "ex:x": "y"'), jsonmember.UNREADABLE),
            "a keyword": (ld % ("", ', "@type": "x"'), jsonmember.UNREADABLE),
            "a column without a name": (
                ld % (', "csvw": "http://www.w3.org/ns/csvw#"',
                      ', "csvw:tableSchema": {"csvw:column": {"@list": [{"x": "y"}]}}'),
                jsonmember.UNREADABLE),
            "columns not in a list": (
                ld % (', "csvw": "http://www.w3.org/ns/csvw#"',
                      ', "csvw:tableSchema": {"csvw:column": [{"csvw:name": "a"}]}'),
                jsonmember.UNREADABLE),
        }
        for label, (content, message) in cases.items():
            with self.subTest(label):
                path = os.path.join(self.dir, "case.json")
                data = content if isinstance(content, bytes) else content.encode("utf-8")
                wb(path, data)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertEqual(str(caught.exception), self.refusal(path, message))
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.write(path, self.described())
                self.assertEqual(str(caught.exception), self.refusal(path, message))
                self.assertEqual(rb(path), data)

    def test_a_member_named_metacrud_deeper_in_the_file_is_not_ours(self):
        path = self.copy("sample.json")
        # The sample's nested member has the name the tool's member once had.
        former = "im" + "print"
        text = rb(path).decode("utf-8")
        wb(path, text.replace('{"%s": "not ours"}' % former,
                              '{"%s": "not ours", "metacrud": "nor this"}' % former
                              ).encode("utf-8"))
        nested = {former: "not ours", "metacrud": "nor this"}
        self.assertEqual(self.document(path)["nested"], nested)
        self.assertEqual(metacrud.read(path).entries, [])
        metacrud.write(path, self.described())
        self.assertEqual(self.document(path)["nested"], nested)

    def test_a_json_ld_file_takes_the_same_member(self):
        path = self.copy("sample.jsonld")
        self.assertEqual(self.run_cli("set", path, "title=Survey", "project=Alpha"), (0, "", ""))
        document = self.document(path)
        self.assertEqual(document["@context"], {"schema": "https://schema.org/"})
        self.assertEqual(document["metacrud"]["project"], "Alpha")
        self.assertEqual(self.run_cli("get", path, "dc:title"), (0, "Survey\n", ""))

    def test_a_file_whose_vocabulary_shows_the_member_gets_a_note(self):
        path = self.copy("sample_vocab.jsonld")
        note = "metacrud: %s: the file's @vocab makes the metacrud member part of its RDF\n" % path
        self.assertEqual(self.run_cli("set", path, "title=Survey"), (0, "", note))
        self.assertEqual(metacrud.write(path, metacrud.read(path)), [json_mod.SEEN_AS_RDF])
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), rb(os.path.join(FIXTURES, "sample_vocab.jsonld")))

    def test_the_window_saves_in_the_configured_form(self):
        named = os.path.join(self.dir, "metacrud.conf")
        wb(named, b"[json]\nform = plain\n")
        with mock.patch.dict(os.environ, {"METACRUD_CONFIG": named}):
            path = self.copy("sample.json")
            editor = gui.MetadataEditor()
            editor.load(path)
            editor.add("dc:title", "Survey")
            editor.save()
        self.assertEqual(jsonmember.form_of(self.document(path)["metacrud"]), "plain")

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_an_rdf_reader_gets_the_statements_of_the_export(self):
        rdflib = importlib.import_module("rdflib")
        compare = importlib.import_module("rdflib.compare")
        path = self.copy("sample.json")
        md = self.described()
        metacrud.write(path, md)
        base = "http://example.org/sample.json"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            member = rdflib.Graph().parse(data=json.dumps(self.document(path)["metacrud"]),
                                          format="json-ld", publicID=base)
        turtle = rdflib.Graph().parse(data=export.to_turtle(md), format="turtle", publicID=base)
        self.assertEqual(len(member), len(turtle))
        self.assertTrue(compare.isomorphic(member, turtle))
        self.assertIn((rdflib.URIRef(base), rdflib.URIRef(self.LOCAL + "project"),
                       rdflib.Literal("Alpha")), member)


class ZipTests(Base):
    """ZIP archives: the block in the archive comment, nothing else changed."""

    SAMPLES = ("sample.zip", "sample_comment.zip")
    THEIRS = b"Survey archive, made by zip.\r\nSecond line."

    def members(self, path):
        with zipfile.ZipFile(path) as archive:
            return [(info.filename, info.CRC, info.compress_type, info.header_offset,
                     archive.read(info.filename)) for info in archive.infolist()]

    def test_only_the_comment_and_its_length_change(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before, comment = zip_mod.split_archive(rb(path))
                members = self.members(path)
                self.fill(path)
                after, block = zip_mod.split_archive(rb(path))
                self.assertEqual(after, before)
                self.assertEqual(self.members(path), members)
                self.assertTrue(block.startswith(comment))
                with zipfile.ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(archive.comment, block)

    def test_the_block_is_the_text_form(self):
        path = self.copy("sample.zip")
        md = metacrud.read(path)
        md.set("dc:title", ["Reef caf\u00e9"])
        md.set("local:station", ["R-17"])
        metacrud.write(path, md)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.comment.decode("utf-8"), (
                "---metacrud 1.0---\n"
                "@prefix dc = http://purl.org/dc/elements/1.1/\n"
                "@prefix local = urn:metacrud:local/\n"
                "dc:title = Reef caf\u00e9\n"
                "local:station = R-17\n"
                "---end---\n"))

    def test_a_comment_of_someone_else_is_kept(self):
        path = self.copy("sample_comment.zip")
        original = rb(path)
        self.assertEqual(metacrud.read(path).entries, [])
        self.fill(path)
        with zipfile.ZipFile(path) as archive:
            comment = archive.comment
        self.assertTrue(comment.startswith(self.THEIRS + b"\n---metacrud 1.0---\n"))
        md = metacrud.read(path)
        md.set("dc:title", ["Changed"])
        metacrud.write(path, md)
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.comment.count(b"---metacrud 1.0---"), 1)
            self.assertTrue(archive.comment.startswith(self.THEIRS + b"\n"))
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_a_comment_ending_in_a_line_break_comes_back_as_it_was(self):
        path = self.copy("sample.zip")
        with zipfile.ZipFile(path, "a") as archive:
            archive.comment = b"ends with a break\n"
        original = rb(path)
        self.fill(path)
        metacrud.write(path, Metadata())
        self.assertEqual(rb(path), original)

    def test_too_much_for_a_comment_is_refused(self):
        path = self.copy("sample.zip")
        original = rb(path)
        md = metacrud.read(path)
        md.set("local:long", ["x" * 70000])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.write(path, md)
        self.assertIn("too large for a ZIP comment", str(caught.exception))
        self.assertEqual(rb(path), original)

    def test_damaged_archives_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.zip"))
        cases = {"cut short": whole[:-5],
                 "bytes after the end": whole + b"junk",
                 "no end record": whole[:whole.rfind(b"PK\x05\x06")],
                 "directory damaged": whole.replace(b"PK\x01\x02", b"PK\x01\x03")}
        for what, data in cases.items():
            with self.subTest(what):
                path = os.path.join(self.dir, "damaged.zip")
                wb(path, data)
                code, _, err = self.run_cli("set", path, "title=x")
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("metacrud: %s: ZIP " % path), err)
                self.assertEqual(rb(path), data)

    def test_office_and_opendocument_files_keep_their_own_handlers(self):
        for name, handler in (("sample.docx", "ooxml"), ("sample.odt", "odf"),
                              ("sample.zip", "zip")):
            with self.subTest(file=name):
                self.assertEqual(metacrud.handler_for(self.copy(name)).name, handler)
        self.assertEqual(metacrud.handler_for(self.copy("sample.docx", "renamed.zip")).name, "zip")


class TransferTests(Base):
    """The metadata is ordinary file content, so any byte-exact transfer keeps it."""

    def test_survives_copy_zip_and_tar(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                expected = self.fill(path)
                digest = sha(path)

                os.makedirs(os.path.join(self.dir, "copied"), exist_ok=True)
                plain = os.path.join(self.dir, "copied", name)
                with open(path, "rb") as src, open(plain, "wb") as dst:   # content only,
                    dst.write(src.read())                                  # no attributes
                self.assertEqual(sha(plain), digest)
                self.assertEqual(metacrud.read(plain), expected)

                zpath = os.path.join(self.dir, name + ".zip")
                with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                    z.write(path, name)
                out = os.path.join(self.dir, "unzipped")
                with zipfile.ZipFile(zpath) as z:
                    z.extract(name, out)
                self.assertEqual(sha(os.path.join(out, name)), digest)
                self.assertEqual(metacrud.read(os.path.join(out, name)), expected)

                tpath = os.path.join(self.dir, name + ".tar")
                with tarfile.open(tpath, "w") as t:
                    t.add(path, name)
                out = os.path.join(self.dir, "untarred")
                os.makedirs(out, exist_ok=True)
                with tarfile.open(tpath) as t:
                    member = t.getmember(name)
                    with t.extractfile(member) as src, open(os.path.join(out, name), "wb") as dst:
                        dst.write(src.read())
                self.assertEqual(metacrud.read(os.path.join(out, name)), expected)

    def test_metadata_is_inside_the_file_not_beside_it(self):
        path = self.copy("sample.png")
        self.fill(path)
        self.assertEqual(sorted(os.listdir(self.dir)), ["sample.png"])
        self.assertIn(b"<dc:creator>", rb(path))


class CliTests(Base):
    def test_crud_through_the_cli(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                code, _, err = self.run_cli(
                    "set", path, "title=CLI title", "author=Jane Doe", "owner=Finance",
                    "project=Apollo", "column[air_temp].qudt:hasUnit=unit:DEG_C",
                    "local:formula=a=b+c")
                self.assertEqual(code, 0, err)
                code, _, _ = self.run_cli("add", path, "author=Bob Roe", "keywords=one",
                                          "keywords=two")
                self.assertEqual(code, 0)
                code, out, _ = self.run_cli("get", path, "author")
                self.assertEqual(out.splitlines(), ["Jane Doe", "Bob Roe"])
                code, out, _ = self.run_cli("get", path, "formula")
                self.assertEqual(out.strip(), "a=b+c")
                code, out, _ = self.run_cli("get", path, "column[air_temp].qudt:hasUnit")
                self.assertEqual(out.strip(), "unit:DEG_C")
                code, out, _ = self.run_cli("list", path)
                self.assertIn("xmpRights:Owner", out)
                code, _, _ = self.run_cli("set", path, "title=Changed")
                code, out, _ = self.run_cli("get", path, "dc:title")
                self.assertEqual(out.strip(), "Changed")
                code, _, _ = self.run_cli("delete", path, "project")
                self.assertEqual(code, 0)
                code, out, _ = self.run_cli("get", path, "project")
                self.assertEqual((code, out), (1, ""))
                code, _, err = self.run_cli("delete", path, "project")
                self.assertEqual(code, 1)
                code, out, _ = self.run_cli("export", path, "--format", "turtle")
                self.assertIn("dc:title", out)
                code, _, _ = self.run_cli("clear", path)
                code, out, _ = self.run_cli("list", path)
                self.assertIn("(no metadata)", out)

    def test_prefix_command_and_unknown_prefix(self):
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("set", path, "acme:code=7")
        self.assertEqual(code, 2)
        self.assertIn("unknown prefix", err)
        code, _, _ = self.run_cli("prefix", path, "acme=http://acme.example/ns/")
        self.assertEqual(code, 0)
        code, _, err = self.run_cli("set", path, "acme:code=7")
        self.assertEqual(code, 0, err)
        code, out, _ = self.run_cli("prefix", path)
        self.assertIn("http://acme.example/ns/", out)

    def test_copy_between_formats(self):
        src = self.copy("sample.csv")
        self.fill(src)
        for name in ("sample.png", "sample.pdf", "sample.docx"):
            dst = self.copy(name)
            code, _, err = self.run_cli("copy", src, dst)
            self.assertEqual(code, 0, err)
            got = metacrud.read(dst)
            for key, values in TRICKY:
                self.assertEqual(got.get(key), values, (name, key))
            for scope, key, values in SCOPED:
                self.assertEqual(got.get(key, scope), values)

    def test_errors_are_reported_cleanly(self):
        code, _, err = self.run_cli("list", os.path.join(self.dir, "missing.png"))
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("metacrud:"))

    def test_every_command_parses(self):
        parser = build_parser()
        for argv, expected in [
            (["list", "f", "--json"], {"command": "list", "json": True, "template": None}),
            (["list", "f", "--template"], {"template": [""], "no_default": False}),
            (["templates"], {"file": None, "json": False}),
            (["config", "f", "--json"], {"file": "f", "json": True}),
            (["set", "f", "a=1", "--no-split"], {"no_split": True, "split": None}),
            (["list", "f", "--template", "team.txt"], {"template": ["team.txt"]}),
            (["list", "f", "--template", "a", "--template", "b", "--no-default"],
             {"template": ["a", "b"], "no_default": True}),
            (["apply", "f"], {"template": None, "backup": False}),
            (["apply", "f", "--template", "team.txt", "--backup"],
             {"template": ["team.txt"], "backup": True}),
            (["gui", "f", "--template", "team.txt"], {"template": ["team.txt"]}),
            (["ls", "f"], {"file": "f", "json": False}),
            (["check", "f"], {"files": ["f"], "template": None, "no_default": False,
                              "strict": False}),
            (["check", "f", "g", "--template", "a", "--template", "b", "--no-default",
              "--strict"],
             {"files": ["f", "g"], "template": ["a", "b"], "no_default": True, "strict": True}),
            (["get", "f", "title"], {"key": "title"}),
            (["set", "f", "a=1", "--prefix", "ex=http://example.org/", "--backup"],
             {"pairs": ["a=1"], "prefix": ["ex=http://example.org/"], "append": False,
              "backup": True}),
            (["add", "f", "a=1", "a=2"], {"pairs": ["a=1", "a=2"], "append": True,
                                          "backup": False}),
            (["delete", "f", "a", "b"], {"keys": ["a", "b"], "backup": False}),
            (["rm", "f", "a"], {"keys": ["a"]}),
            (["clear", "f", "--backup"], {"backup": True}),
            (["list", "f", "--flat"], {"flat": True, "json": False}),
            (["column", "f", "air_temp"], {"name": "air_temp", "fields": [], "backup": False}),
            (["column", "f", "air_temp", "unit=DEG_C", "desc=Air", "--backup"],
             {"name": "air_temp", "fields": ["unit=DEG_C", "desc=Air"], "backup": True}),
            (["columns", "f", "--json"], {"command": "columns", "file": "f", "json": True}),
            (["prefix", "f", "--remove", "ex"], {"pairs": [], "remove": ["ex"]}),
            (["copy", "a", "b"], {"source": "a", "target": "b", "backup": False}),
            (["export", "f"], {"format": "turtle"}),
            (["export", "f", "--format", "json"], {"format": "json"}),
            (["formats"], {"command": "formats"}),
            (["terms"], {"prefix": None, "json": False}),
            (["terms", "dc", "--json"], {"prefix": "dc", "json": True}),
            (["help"], {"command": "help", "topic": None}),
            (["help", "syntax"], {"topic": "syntax", "markdown": False}),
            (["help", "examples", "--markdown"], {"topic": "examples", "markdown": True}),
            (["completion", "bash"], {"command": "completion", "shell": "bash"}),
            (["gui"], {"file": None, "debug": False, "template": None}),
            (["gui", "f", "--debug"], {"file": "f", "debug": True}),
        ]:
            with self.subTest(argv=argv):
                args = vars(parser.parse_args(argv))
                self.assertTrue(callable(args["func"]))
                for name, value in expected.items():
                    self.assertEqual(args[name], value, name)

    def test_split_stores_several_values_typed_as_one(self):
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("add", "--split", ",", path, "keywords=sales, finance,,tax",
                                    "column[wind].dc:subject=a,b", "keywords=audit")
        self.assertEqual(code, 0, err)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:subject"), ["sales", "finance", "tax", "audit"])
        self.assertEqual(md.get("dc:subject", ("column", "wind")), ["a", "b"])
        code, _, err = self.run_cli("set", "--split", "/", path, "author=Doe, Jane/Roe, Sam",
                                    "title=Sales/by region")
        self.assertEqual(code, 0, err)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:creator"), ["Doe, Jane", "Roe, Sam"])
        self.assertEqual(md.get("dc:title"), ["Sales/by region"])
        self.assertEqual(md.get("dc:subject"), ["sales", "finance", "tax", "audit"])

    def test_set_notes_a_value_that_names_no_bundled_term(self):
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("set", path, "dc:type=dcmitype:Datset",
                                    "column[a].qudt:hasUnit=unit:DEGC", "title=unit of work")
        self.assertEqual(code, 0)
        self.assertEqual(err.splitlines(), [
            "metacrud: note: dcmitype:Datset is not a dcmitype term; "
            "did you mean dcmitype:Dataset?",
            "metacrud: note: unit:DEGC is not a unit term; did you mean unit:DEG_C?"])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:type"), ["dcmitype:Datset"])
        code, _, err = self.run_cli("add", path, "dc:type=dcmitype:Dataset")
        self.assertEqual((code, err), (0, ""))

    def test_nothing_is_split_unless_asked(self):
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("set", path, "keywords=sales,finance", "author=Doe, Jane")
        self.assertEqual(code, 0, err)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:subject"), ["sales,finance"])
        self.assertEqual(md.get("dc:creator"), ["Doe, Jane"])

    def test_split_at_nothing_is_refused_and_the_file_is_untouched(self):
        path = self.copy("sample.csv")
        with open(path, "rb") as handle:
            before = handle.read()
        code, _, err = self.run_cli("add", "--split", "", path, "keywords=a,b")
        self.assertNotEqual(code, 0)
        self.assertIn("split", err)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), before)

    def test_read_only_commands_have_no_backup_option(self):
        parser = build_parser()
        for argv in (["list", "f"], ["get", "f", "key"], ["export", "f"], ["columns", "f"],
                     ["check", "f"]):
            with self.subTest(command=argv[0]):
                self.assertNotIn("backup", vars(parser.parse_args(argv)))


class ColumnTests(Base):
    """Columns of a table: the header row, the four fields, the notes and the commands."""

    HEADER = ["timestamp", "air_temp", "wind_speed", "pressure"]

    def table(self, data, name="table.csv"):
        path = os.path.join(self.dir, name)
        wb(path, data)
        return path

    def test_column_names_of_the_fixtures(self):
        self.assertEqual(metacrud.column_names(self.copy("sample.csv")), self.HEADER)
        # A file written under the old name, with a block and CRLF line endings.
        self.assertEqual(metacrud.column_names(self.copy("legacy_sample.csv")), self.HEADER)
        described = self.fill(self.copy("sample.csv", "filled.csv"))
        self.assertTrue(described.entries)
        self.assertEqual(metacrud.column_names(os.path.join(self.dir, "filled.csv")), self.HEADER)

    def test_column_names_edge_cases(self):
        for label, name, data, expected in [
            ("utf-8 mark", "a.csv", b"\xef\xbb\xbfa,b\r\n1,2\r\n", ["a", "b"]),
            ("utf-16", "a.csv", "﻿té,b\n1,2\n".encode("utf-16-le"), ["té", "b"]),
            ("accents", "a.csv", "température,b\n".encode("utf-8"), ["température", "b"]),
            ("tabs", "a.tsv", b"a b\tc,d\n1\t2\n", ["a b", "c,d"]),
            ("tab extension", "a.tab", b"a\tb\n", ["a", "b"]),
            ("comma in quotes", "a.csv", b'a,"b,c",d\n', ["a", "b,c", "d"]),
            ("line break in quotes", "a.csv", b'a,"b\nc"\n1,2\n', ["a", "b\nc"]),
            ("bracket and equals", "a.csv", b"a]b,c=d,e[f]\n", ["a]b", "c=d", "e[f]"]),
            ("repeated and blank", "a.csv", b"a,,b,a\n", ["a", "b"]),
            ("spaces kept", "a.csv", b"a, b\n", ["a", " b"]),
            ("blank first line", "a.csv", b"\n,\na,b\n", ["a", "b"]),
            ("no line end", "a.csv", b"a,b", ["a", "b"]),
            ("empty file", "a.csv", b"", []),
            ("block and nothing else", "a.csv", b"# ---metacrud 1.0---\n# dc:title = T\n"
                                              b"# ---end---\n", []),
            ("block above", "a.csv", b"# ---metacrud 1.0---\r\n# dc:title = a,b\r\n"
                                     b"# ---end---\r\nx,y\r\n", ["x", "y"]),
        ]:
            with self.subTest(case=label):
                path = self.table(data, name)
                before = sha(path)
                self.assertEqual(metacrud.column_names(path), expected)
                self.assertTrue(metacrud.is_table(path))
                self.assertEqual(sha(path), before)

    def test_only_tables_have_columns(self):
        for name in ("sample.txt", "sample.png", "sample.py", "sample.docx", "sample.odt"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertFalse(metacrud.is_table(path))
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.column_names(path)
                self.assertIn("is not a table", str(caught.exception))
                self.assertIn("metacrud set", str(caught.exception))
        missing = os.path.join(self.dir, "missing.csv")
        self.assertFalse(metacrud.is_table(missing))
        with self.assertRaises(MetacrudError):
            metacrud.column_names(missing)

    def test_fields_are_stored_under_their_keys(self):
        self.assertEqual([(field.name, field.key) for field in metacrud.COLUMN_FIELDS],
                         [("unit", "qudt:hasUnit"), ("kind", "qudt:hasQuantityKind"),
                          ("type", "csvw:datatype"), ("desc", "dc:description")])
        md = Metadata()
        md.declare_prefix("acme", "http://acme.example/ns/")
        md.set("acme:sensor", ["S-7"], ("column", "air_temp"))
        md.set("dc:description", ["Whole file"])
        notes = metacrud.set_column_fields(md, "air_temp", {
            "desc": "Air: at 2 m", "unit": "DEG_C", "kind": "quantitykind:Temperature",
            "type": "decimal"})
        self.assertEqual(notes, [])
        scope = ("column", "air_temp")
        self.assertEqual(md.get("dc:description", scope), ["Air: at 2 m"])
        self.assertEqual(md.get("qudt:hasUnit", scope), ["unit:DEG_C"])
        self.assertEqual(md.get("qudt:hasQuantityKind", scope), ["quantitykind:Temperature"])
        self.assertEqual(md.get("csvw:datatype", scope), ["decimal"])
        self.assertEqual(md.prefixes["unit"], "http://qudt.org/vocab/unit/")
        # A unit from somewhere else is kept as typed.
        metacrud.set_column_fields(md, "air_temp", {"unit": "acme:furlong"})
        self.assertEqual(md.get("qudt:hasUnit", scope), ["acme:furlong"])
        # An empty value removes the field and nothing else.
        metacrud.set_column_fields(md, "air_temp", {"unit": "", "type": "", "kind": ""})
        self.assertEqual([(entry.scope, entry.key) for entry in md.entries],
                         [(scope, "acme:sensor"), (None, "dc:description"),
                          (scope, "dc:description")])
        metacrud.set_column_fields(md, "air_temp", {"unit": ""})

    def test_an_unknown_field_changes_nothing(self):
        md = Metadata()
        before = md.lines()
        with self.assertRaises(MetacrudError) as caught:
            metacrud.set_column_fields(md, "air_temp", {"unit": "DEG_C", "units": "DEG_C"})
        self.assertIn("'units'", str(caught.exception))
        self.assertIn("unit, kind, type, desc", str(caught.exception))
        self.assertEqual(md.lines(), before)

    def test_any_full_key_can_be_set_on_a_column(self):
        md = Metadata()
        scope = ("column", "air_temp")
        notes = metacrud.set_column_fields(md, "air_temp", {
            "dcterms:source": "Sensor 4", "qudt:hasUnit": "DEG_C", "kind": "Temperature"})
        self.assertEqual(notes, [])
        # A full key is stored as typed; the key of a usual field is that field.
        self.assertEqual(md.get("dcterms:source", scope), ["Sensor 4"])
        self.assertEqual(md.get("qudt:hasUnit", scope), ["unit:DEG_C"])
        column = metacrud.describe_columns(md, ["air_temp"])[0]
        self.assertEqual(column.other_keys, ("dcterms:source",))
        self.assertEqual([(prop.key, prop.values, prop.field is not None)
                          for prop in column.properties()], [
            ("qudt:hasUnit", ("unit:DEG_C",), True),
            ("qudt:hasQuantityKind", ("quantitykind:Temperature",), True),
            ("csvw:datatype", (), True),
            ("dc:description", (), True),
            ("dcterms:source", ("Sensor 4",), False),
        ])
        unit, source = column.properties()[0], column.properties()[-1]
        self.assertEqual((unit.name(True), unit.name(False)), ("Unit", "qudt:hasUnit"))
        self.assertEqual((unit.text(True), unit.text(False)), ("DEG_C", "unit:DEG_C"))
        self.assertEqual((source.name(True), source.text(True)), ("dcterms:source", "Sensor 4"))
        metacrud.set_column_fields(md, "air_temp", {"dcterms:source": ""})
        self.assertEqual(md.get("dcterms:source", scope), [])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.set_column_fields(md, "air_temp", {"nowhere:thing": "1"})
        self.assertIn("unknown prefix 'nowhere'", str(caught.exception))

    def test_notes_for_unknown_columns_units_and_kinds(self):
        md = Metadata()
        for name, fields, header, expected in [
            ("air_temp", {"unit": "DEG_C", "kind": "Temperature"}, self.HEADER, []),
            ("air_temp", {"unit": "DEGC"}, self.HEADER,
             ["unit:DEGC is not a unit term; did you mean unit:DEG_C?"]),
            ("air_temp", {"unit": "unit:hectopa"}, self.HEADER,
             ["unit:hectopa is not a unit term; did you mean unit:HectoPA?"]),
            ("air_temp", {"unit": "zzzzzzzz"}, self.HEADER,
             ["unit:zzzzzzzz is not a unit term (to list them: metacrud terms unit)"]),
            ("air_temp", {"kind": "Temprature"}, self.HEADER,
             ["quantitykind:Temprature is not a quantitykind term; "
              "did you mean quantitykind:Temperature?"]),
            ("air_temp", {"unit": "acme:furlong", "desc": "unit:NOPE", "type": "x"},
             self.HEADER, []),
            ("air_tmp", {"unit": "DEGC"}, self.HEADER,
             ["air_tmp is not a column in the header row; did you mean air_temp?",
              "unit:DEGC is not a unit term; did you mean unit:DEG_C?"]),
            ("humidity", {"desc": "x"}, self.HEADER,
             ["humidity is not a column in the header row "
              "(to list them: metacrud columns FILE)"]),
            ("humidity", {"desc": "x"}, None, []),
            ("humidity", {"desc": ""}, [], [
                "humidity is not a column in the header row "
                "(to list them: metacrud columns FILE)"]),
        ]:
            with self.subTest(name=name, fields=fields):
                md.declare_prefix("acme", "http://acme.example/ns/")
                self.assertEqual(metacrud.set_column_fields(md, name, fields, header), expected)
        self.assertEqual(metacrud.column_note("air_temp", self.HEADER), None)
        self.assertEqual(keys.value_note("unit:DEG_C"), None)
        self.assertEqual(keys.value_note("plain text"), None)
        self.assertEqual(keys.value_note("http://example.org/x"), None)
        # Stored as typed all the same.
        self.assertEqual(md.get("qudt:hasUnit", ("column", "air_tmp")), ["unit:DEGC"])

    def test_describe_columns_follows_the_header_then_the_rest(self):
        md = Metadata()
        md.declare_prefix("acme", "http://acme.example/ns/")
        md.set("dc:description", ["Gone"], ("column", "old_name"))
        md.set("qudt:hasUnit", ["unit:HectoPA"], ("column", "pressure"))
        md.set("acme:sensor", ["S-7"], ("column", "pressure"))
        md.set("dcterms:license", ["MIT"], ("column", "pressure"))
        md.set("dc:subject", ["a", "b"], ("column", "air_temp"))
        md.set("dc:description", ["Totals"], ("sheet", "pressure"))
        md.set("dc:title", ["Weather"])
        columns = metacrud.describe_columns(md, self.HEADER)
        self.assertEqual([(column.name, column.in_header) for column in columns],
                         [(name, True) for name in self.HEADER] + [("old_name", False)])
        by_name = {column.name: column for column in columns}
        self.assertEqual(dict(by_name["timestamp"].values), {})
        self.assertEqual(by_name["timestamp"].text("unit"), "")
        self.assertEqual(dict(by_name["pressure"].values), {"unit": ("unit:HectoPA",)})
        self.assertEqual(by_name["pressure"].text("unit"), "unit:HectoPA")
        self.assertEqual(by_name["pressure"].other_keys, ("acme:sensor", "dcterms:license"))
        self.assertEqual(by_name["air_temp"].other_keys, ("dc:subject",))
        self.assertEqual(by_name["old_name"].text("desc"), "Gone")
        self.assertEqual(metacrud.describe_columns(Metadata(), []), [])

    def test_short_form_and_standing_notes(self):
        unit, kind, datatype, description = metacrud.COLUMN_FIELDS
        for field, stored, shown in [
            (unit, "unit:DEG_C", "DEG_C"), (unit, "acme:furlong", "acme:furlong"),
            (kind, "quantitykind:Temperature", "Temperature"), (kind, "unit:K", "unit:K"),
            (datatype, "decimal", "decimal"), (description, "unit:K", "unit:K"),
        ]:
            with self.subTest(field=field.name, stored=stored):
                self.assertEqual(field.shown(stored), shown)
                self.assertEqual(field.stored(shown), stored)
        md = Metadata()
        self.assertEqual(metacrud.column_notes(md, self.HEADER), [])
        md.set("qudt:hasUnit", ["unit:DEGC", "unit:K"], ("column", "air_temp"))
        md.set("qudt:hasUnit", ["unit:DEGC"], ("column", "old_name"))
        md.set("dc:description", ["unit:NOPE"], ("column", "pressure"))
        md.set("qudt:hasUnit", ["unit:NOPE"], ("sheet", "Summary"))
        before = md.lines()
        self.assertEqual(metacrud.column_notes(md, self.HEADER), [
            "unit:DEGC is not a unit term; did you mean unit:DEG_C?",
            "old_name is not a column in the header row "
            "(to list them: metacrud columns FILE)",
        ])
        self.assertEqual(md.lines(), before)
        columns = metacrud.describe_columns(md, self.HEADER)
        self.assertEqual(columns[1].shown(unit), "DEGC, K")
        self.assertEqual(columns[0].shown(unit), "")

    def test_column_command(self):
        path = self.copy("sample.csv")
        original = rb(path)
        code, out, err = self.run_cli("column", path, "air_temp", "unit=DEG_C",
                                      "kind=Temperature", "desc=Air temperature at 2 m",
                                      "type=decimal", "--backup")
        self.assertEqual((code, out, err), (0, "", ""))
        self.assertEqual(rb(path + ".bak"), original)
        md = metacrud.read(path)
        self.assertEqual([format_key(entry.scope, entry.key) + " = " + entry.value
                          for entry in md.entries],
                         ["column[air_temp].qudt:hasUnit = unit:DEG_C",
                          "column[air_temp].qudt:hasQuantityKind = quantitykind:Temperature",
                          "column[air_temp].dc:description = Air temperature at 2 m",
                          "column[air_temp].csvw:datatype = decimal"])
        code, out, err = self.run_cli("column", path, "air_temp")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "column[air_temp]\n"
                              "  qudt:hasUnit          unit:DEG_C\n"
                              "  qudt:hasQuantityKind  quantitykind:Temperature\n"
                              "  dc:description        Air temperature at 2 m\n"
                              "  csvw:datatype         decimal\n")
        code, out, err = self.run_cli("column", path, "wind_speed")
        self.assertEqual((code, out, err), (0, "column[wind_speed]\n  (no metadata)\n", ""))
        code, out, err = self.run_cli("column", path, "air_temp", "unit=", "kind=", "type=")
        self.assertEqual((code, out, err), (0, "", ""))
        self.assertEqual(len(metacrud.read(path).entries), 1)
        code, out, err = self.run_cli("column", path, "air_temp", "desc=")
        self.assertEqual(code, 0)
        self.assertEqual(metacrud.read(path).entries, [])

    def test_column_command_refuses_what_it_cannot_do(self):
        path = self.copy("sample.csv")
        text = self.copy("sample.txt")
        for argv, message in [
            (["column", path, "air_temp", "units=DEG_C"], "unknown column field 'units'"),
            (["column", path, "air_temp", "unit=DEG_C", "unit=K"], "unit is given twice"),
            (["column", path, "air_temp", "unit"], "expected KEY=VALUE"),
            (["column", path, "", "unit=K"], "the column name is empty"),
            (["column", text, "air_temp", "unit=K"], "is not a table"),
            (["columns", text], "is not a table"),
        ]:
            with self.subTest(argv=argv[2:]):
                before = [sha(path), sha(text)]
                code, out, err = self.run_cli(*argv)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("metacrud: "), err)
                self.assertIn(message, err)
                self.assertEqual([sha(path), sha(text)], before)

    def test_notes_reach_the_user_and_not_the_file(self):
        path = self.copy("sample.csv")
        code, out, err = self.run_cli("column", path, "air_tmp", "unit=DEGC",
                                      "desc=Air temperature")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err, "metacrud: note: air_tmp is not a column in the header row; "
                              "did you mean air_temp?\n"
                              "metacrud: note: unit:DEGC is not a unit term; "
                              "did you mean unit:DEG_C?\n")
        with open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.assertEqual(text.split("timestamp,")[0].splitlines(), [
            "# ---metacrud 1.0---",
            "# @prefix qudt = http://qudt.org/schema/qudt/",
            "# @prefix unit = http://qudt.org/vocab/unit/",
            "# @prefix dc = http://purl.org/dc/elements/1.1/",
            "# column[air_tmp].qudt:hasUnit = unit:DEGC",
            "# column[air_tmp].dc:description = Air temperature",
            "# ---end---",
        ])
        for word in ("note", "did you mean", "not a"):
            self.assertNotIn(word, text)
        code, out, err = self.run_cli("column", path, "air_tmp")
        self.assertEqual(code, 0)
        self.assertIn("column[air_tmp]\n", out)
        self.assertIn("did you mean air_temp?", err)
        code, out, err = self.run_cli("columns", path)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[-1],
                         "air_tmp (not in the header)  unit:DEGC              "
                         "Air temperature")

    def test_columns_command(self):
        path = self.copy("sample.csv")
        code, out, err = self.run_cli("columns", path)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "Column      Unit  Kind  Type  Description\n"
                              "timestamp\nair_temp\nwind_speed\npressure\n")
        self.run_cli("column", path, "air_temp", "unit=DEG_C", "desc=Air\ntemperature")
        self.run_cli("column", path, "pressure", "type=decimal", "kind=ForcePerArea")
        self.run_cli("set", path, "title=Weather", "column[pressure].dcterms:source=Station 12")
        before = sha(path)
        code, out, err = self.run_cli("columns", path)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join([
            "Column      Unit        Kind                       Type     Description",
            "timestamp",
            "air_temp    unit:DEG_C                                      Air\\ntemperature",
            "wind_speed",
            "pressure                quantitykind:ForcePerArea  decimal",
            "",
            "Also described with other keys (see metacrud list): pressure",
            "",
        ]))
        code, out, err = self.run_cli("columns", path, "--json")
        self.assertEqual((code, err), (0, ""))
        document = json.loads(out)
        self.assertEqual([column["name"] for column in document["columns"]], self.HEADER)
        self.assertEqual(document["columns"][1], {
            "name": "air_temp", "in_header": True,
            "fields": {"unit": ["unit:DEG_C"], "desc": ["Air\ntemperature"]},
            "other_keys": []})
        self.assertEqual(document["columns"][3]["other_keys"], ["dcterms:source"])
        self.assertEqual(sha(path), before)
        empty = self.table(b"")
        self.assertEqual(self.run_cli("columns", empty), (0, "(no columns)\n", ""))

    def test_a_column_name_with_brackets_survives(self):
        path = self.table(b"a]b=c,d\n1,2\n")
        code, _, err = self.run_cli("column", path, "a]b=c", "unit=K")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(metacrud.read(path).get("qudt:hasUnit", ("column", "a]b=c")),
                         ["unit:K"])
        code, out, _ = self.run_cli("list", path)
        self.assertEqual(out, "column[a\\]b=c]\n  qudt:hasUnit  unit:K\n")
        code, out, _ = self.run_cli("columns", path)
        self.assertEqual(out.splitlines()[1], "a]b=c   unit:K")

    def test_list_groups_by_part_and_flat_does_not(self):
        path = self.copy("sample.csv")
        self.assertEqual(self.run_cli("list", path)[1], "(no metadata)\n")
        self.assertEqual(self.run_cli("list", path, "--flat")[1], "(no metadata)\n")
        self.run_cli("set", path, "column[air_temp].qudt:hasUnit=unit:DEG_C",
                     "title=Station 12", "sheet[Summary].dc:description=Totals",
                     "column[air_temp].dc:description=Air temperature",
                     "author=Jane Doe", "column[pressure].csvw:datatype=decimal")
        code, out, err = self.run_cli("list", path)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join([
            "dc:title    Station 12",
            "dc:creator  Jane Doe",
            "",
            "column[air_temp]",
            "  qudt:hasUnit    unit:DEG_C",
            "  dc:description  Air temperature",
            "",
            "sheet[Summary]",
            "  dc:description  Totals",
            "",
            "column[pressure]",
            "  csvw:datatype   decimal",
            "",
        ]))
        code, out, err = self.run_cli("list", path, "--flat")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join([
            "column[air_temp].qudt:hasUnit    unit:DEG_C",
            "dc:title                         Station 12",
            "sheet[Summary].dc:description    Totals",
            "column[air_temp].dc:description  Air temperature",
            "dc:creator                       Jane Doe",
            "column[pressure].csvw:datatype   decimal",
            "",
        ]))
        self.assertEqual(self.run_cli("list", path, "--json")[1],
                         self.run_cli("list", path, "--json", "--flat")[1])
        self.assertEqual(self.run_cli("ls", path)[1], self.run_cli("list", path)[1])
        self.run_cli("delete", path, "title", "author")
        self.assertTrue(self.run_cli("list", path)[1].startswith("column[air_temp]\n"))

    def test_list_with_a_template_keeps_its_section(self):
        path = self.copy("sample.csv")
        self.run_cli("set", path, "title=Station 12", "column[air_temp].qudt:hasUnit=unit:DEG_C")
        grouped = self.run_cli("list", path, "--template")[1]
        flat = self.run_cli("list", path, "--template", "--flat")[1]
        self.assertTrue(grouped.startswith(
            "dc:title  Station 12\n\ncolumn[air_temp]\n  qudt:hasUnit  unit:DEG_C\n\n"
            "Not set (template dublin-core):\n"))
        self.assertTrue(flat.startswith(
            "dc:title                       Station 12\n"
            "column[air_temp].qudt:hasUnit  unit:DEG_C\n\nNot set (template dublin-core):\n"))
        self.assertEqual(grouped.split("Not set")[1], flat.split("Not set")[1])


class NetcdfTests(Base):
    """NetCDF classic files: entries as global attributes and attributes of variables."""

    SAMPLES = ("sample.nc", "sample_cf.nc", "sample_cdf5.nc")
    FOREIGN = ["Conventions", "history"]

    def dataset(self, path):
        """The file as the netCDF4 package reads it, closed when the test ends."""
        import netCDF4
        dataset = netCDF4.Dataset(path)
        self.addCleanup(dataset.close)
        return dataset

    def data(self, path):
        """Every variable's values and its attributes that are not metacrud's."""
        import netCDF4
        with netCDF4.Dataset(path) as dataset:
            dataset.set_auto_mask(False)
            return {name: (variable[:].tolist(),
                           {each: variable.getncattr(each) for each in variable.ncattrs()
                            if ":" not in each})
                    for name, variable in dataset.variables.items()}

    def attributes(self, path):
        import netCDF4
        with netCDF4.Dataset(path) as dataset:
            return {name: dataset.getncattr(name) for name in dataset.ncattrs()}

    def padded(self, name, room):
        """A copy of a sample with spare room after its header, as a file
        written to be added to has."""
        path = self.copy(name, "padded.nc")
        data = rb(path)
        header = netcdf_mod._Header(data)
        lists = [variable.attributes.raw for variable in header.variables]
        wb(path, header.built(header.globals.raw, lists, room) + b"\x00" * room
           + data[header.end:])
        return path

    def test_samples_are_read(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                md = metacrud.read(self.copy(name))
                self.assertEqual(md.opaque[:2], self.FOREIGN)
        self.assertEqual(metacrud.read(self.copy("sample.nc")).entries, [])
        md = metacrud.read(self.copy("sample_cf.nc"))
        self.assertEqual([(entry.key, entry.value) for entry in md.entries], [
            ("dc:title", "Reef survey"), ("dc:publisher", "Marine Lab"),
            ("dc:source", "CTD casts"), ("dc:description", "Provisional"),
            ("dc:creator", "Ann Lee")])
        # A number is not text: it stays, and is not offered for editing.
        self.assertEqual(md.opaque, self.FOREIGN + ["revision"])
        self.assertEqual([handler.name for handler in metacrud.supported_formats()
                          if ".nc" in handler.extensions], ["netcdf"])

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_data_and_other_attributes_survive_in_every_format(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.data(path)
                kept = {each: value for each, value in self.attributes(path).items()
                        if each in self.FOREIGN + ["revision"]}
                filled = self.fill(path)
                self.assertEqual(metacrud.read(path), filled)
                self.assertEqual(self.data(path), before)
                found = self.attributes(path)
                self.assertEqual({each: found[each] for each in kept}, kept)
                self.assertEqual(self.dataset(path).data_model,
                                 self.dataset(os.path.join(FIXTURES, name)).data_model)

    def with_attributes(self, name, added=(), of_variable=None):
        """A copy of a sample with text attributes added by hand: to the
        file, or to the variable named."""
        path = self.copy(name)
        data = rb(path)
        header = netcdf_mod._Header(data)
        layout = header.layout
        new = [layout.attribute(key, text) for key, text in added]
        globals_raw = header.globals.raw if of_variable else layout.attribute_list(
            header.globals.attributes + new)
        lists = [layout.attribute_list(variable.attributes.attributes + new)
                 if variable.name == of_variable else variable.attributes.raw
                 for variable in header.variables]
        grown = len(header.built(globals_raw, lists, 0)) - header.end
        wb(path, header.built(globals_raw, lists, grown) + data[header.end:])
        return path

    @unittest.skipUnless(have("scipy"), "scipy is not installed")
    def test_scipy_reads_a_filled_file(self):
        from scipy.io import netcdf_file
        path = self.copy("sample.nc")
        self.run_cli("set", path, "title=Reef survey", "column[depth].qudt:hasUnit=unit:M")
        with netcdf_file(path, "r", mmap=False) as dataset:
            self.assertEqual(dataset.title, b"Reef survey")
            self.assertEqual(getattr(dataset, "dc:title"), b"Reef survey")
            self.assertEqual(dataset.variables["depth"][:].tolist(), [0.5, 5.0, 12.5])
            self.assertEqual(getattr(dataset, "column[depth].qudt:hasUnit"), b"unit:M")

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_every_key_is_an_attribute_under_its_own_name(self):
        path = self.copy("sample.nc")
        self.assertEqual(self.run_cli(
            "set", path, "title=Reef survey", "publisher=Marine Lab", "dc:source=CTD casts",
            "description=Line one\nLine two", "creator=Ann Lee",
            "dcterms:license=https://creativecommons.org/licenses/by/4.0/",
            "subject=reef", "subject=a \\ b", "project=Apollo")[0], 0)
        found = self.attributes(path)
        self.assertEqual(list(found), self.FOREIGN + [
            "dc:title", "dc:publisher", "dc:source", "dc:description", "dc:creator",
            "dcterms:license", "dc:subject", "local:project", "metacrud:prefixes",
            "title", "institution", "source", "summary", "creator_name"])
        # The record, as in every data format, and the convention's copy of it.
        for key, name, value in (("dc:title", "title", "Reef survey"),
                                 ("dc:publisher", "institution", "Marine Lab"),
                                 ("dc:source", "source", "CTD casts"),
                                 ("dc:creator", "creator_name", "Ann Lee")):
            self.assertEqual((found[key], found[name]), (value, value))
        self.assertEqual((found["dc:description"], found["summary"]),
                         ("Line one\\nLine two", "Line one\nLine two"))
        # Several values are one to a line, a backslash doubled as in the text form.
        self.assertEqual(found["dc:subject"], "reef\na \\\\ b")
        self.assertEqual(found["metacrud:prefixes"],
                         "dc = http://purl.org/dc/elements/1.1/\n"
                         "dcterms = http://purl.org/dc/terms/\n"
                         "local = urn:metacrud:local/")
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:subject"), md.get("dc:title"), md.notes),
                         (["reef", "a \\ b"], ["Reef survey"], []))
        self.assertEqual(md.opaque, self.FOREIGN)
        # A second creator is more than the convention's attribute holds.
        self.run_cli("add", path, "creator=Bo Chen")
        found = self.attributes(path)
        self.assertNotIn("creator_name", found)
        self.assertEqual(found["dc:creator"], "Ann Lee\nBo Chen")
        self.run_cli("set", path, "creator=Bo Chen")
        found = self.attributes(path)
        self.assertEqual((found["dc:creator"], found["creator_name"]), ("Bo Chen", "Bo Chen"))
        self.run_cli("delete", path, "dc:creator")
        found = self.attributes(path)
        self.assertNotIn("dc:creator", found)
        self.assertNotIn("creator_name", found)

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_a_file_with_only_the_conventions_attributes_is_read_by_them(self):
        path = self.copy("sample_cf.nc")
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.get("dc:description"), md.notes),
                         (["Reef survey"], ["Provisional"], []))
        self.run_cli("set", path, "title=Reef survey, second pass", "description=Checked")
        found = self.attributes(path)
        # What was not changed stays where the file had it, and only there.
        self.assertEqual(list(found), self.FOREIGN + [
            "title", "institution", "source", "comment", "creator_name", "revision",
            "dc:title", "dc:description", "metacrud:prefixes"])
        self.assertEqual(found["metacrud:prefixes"], "dc = http://purl.org/dc/elements/1.1/")
        # The description's copy was in `comment`, so it stays there.
        self.assertEqual((found["title"], found["dc:title"], found["comment"],
                          found["dc:description"], int(found["revision"])),
                         ("Reef survey, second pass", "Reef survey, second pass", "Checked",
                          "Checked", 3))
        self.run_cli("delete", path, "dc:source")
        found = self.attributes(path)
        self.assertNotIn("source", found)
        self.assertNotIn("dc:source", found)
        self.assertEqual(self.run_cli("clear", path)[0], 0)
        self.assertEqual(list(self.attributes(path)), self.FOREIGN + ["revision"])

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_a_copy_someone_changed_loses_to_the_key_and_the_reader_is_told(self):
        path = self.with_attributes("sample_cf.nc", [("dc:title", "By its key")])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["By its key"])
        self.assertNotIn("title", md.opaque)
        self.assertEqual(md.notes, [nativeattrs.DIFFERS % ("title", "dc:title")])
        self.assertEqual(self.run_cli("get", path, "dc:title"), (
            0, "By its key\n", self.printed(path, nativeattrs.DIFFERS % ("title", "dc:title"))))
        # The next write puts the copy right again.
        self.run_cli("set", path, "local:x=1")
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.notes), (["By its key"], []))
        self.assertEqual(self.attributes(path)["title"], "By its key")

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_a_key_about_a_column_is_an_attribute_of_the_file(self):
        path = self.copy("sample.nc")
        self.assertEqual(self.run_cli(
            "set", path, "column[depth].qudt:hasUnit=unit:M",
            "column[depth].dc:description=Below datum",
            "column[salinity].qudt:hasUnit=unit:PSU",
            "sheet[Summary].local:reviewed=yes")[0], 0)
        dataset = self.dataset(path)
        # A variable is not taken for a column: its attributes are its own.
        self.assertEqual(dataset.variables["depth"].ncattrs(), ["units", "long_name"])
        for name, value in (("column[depth].qudt:hasUnit", "unit:M"),
                            ("column[depth].dc:description", "Below datum"),
                            ("column[salinity].qudt:hasUnit", "unit:PSU"),
                            ("sheet[Summary].local:reviewed", "yes")):
            self.assertEqual(dataset.getncattr(name), value)
        md = metacrud.read(path)
        self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])
        self.assertEqual(md.get("qudt:hasUnit", ("column", "salinity")), ["unit:PSU"])

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_keys_an_earlier_version_kept_on_a_variable_are_read_and_moved(self):
        path = self.with_attributes(
            "sample.nc", [("qudt:hasUnit", "unit:M"), ("dc:description", "Below datum")],
            of_variable="depth")
        md = metacrud.read(path)
        depth = ("column", "depth")
        self.assertEqual((md.get("qudt:hasUnit", depth), md.get("dc:description", depth)),
                         (["unit:M"], ["Below datum"]))
        self.assertEqual(self.run_cli("set", path, "column[depth].qudt:hasUnit=unit:FT")[0], 0)
        import netCDF4
        # Closed before the next write: Windows does not replace a file that is open.
        with netCDF4.Dataset(path) as dataset:
            self.assertEqual(dataset.variables["depth"].ncattrs(), ["units", "long_name"])
            self.assertEqual((dataset.getncattr("column[depth].qudt:hasUnit"),
                              dataset.getncattr("column[depth].dc:description")),
                             ("unit:FT", "Below datum"))
        self.assertEqual(self.run_cli("clear", path)[0], 0)
        self.assertEqual(rb(path), rb(os.path.join(FIXTURES, "sample.nc")))

    def test_an_attribute_named_like_a_key_is_someone_elses_until_its_prefix_is_declared(self):
        path = self.copy("sample.nc")
        data = rb(path)
        header = netcdf_mod._Header(data)
        added = header.globals.attributes + [header.layout.attribute("lab:probe", "P-7"),
                                             header.layout.attribute("Note", "a:b")]
        lists = [variable.attributes.raw for variable in header.variables]
        new = header.built(header.layout.attribute_list(added), lists, 0)
        wb(path, header.built(header.layout.attribute_list(added), lists,
                              len(new) - header.end) + data[header.end:])
        md = metacrud.read(path)
        self.assertEqual(md.entries, [])
        self.assertEqual(md.opaque, self.FOREIGN + ["lab:probe", "Note"])
        self.run_cli("set", path, "title=T")
        self.assertEqual(metacrud.read(path).opaque, self.FOREIGN + ["lab:probe", "Note"])
        # Declaring the prefix makes that attribute an entry, kept as it was.
        code, out, err = self.run_cli("set", path, "lab:site=Reef", "--prefix",
                                      "lab=http://lab.example/ns#")
        self.assertEqual((code, out), (0, ""))
        self.assertIn(self.printed(path, nativeattrs.TAKEN_IN % "lab:probe"), err)
        md = metacrud.read(path)
        self.assertEqual((md.get("lab:probe"), md.get("lab:site"), md.opaque),
                         (["P-7"], ["Reef"], self.FOREIGN + ["Note"]))
        # Setting it says what it is from then on, with nothing more to tell.
        self.assertNotIn("lab:probe", self.run_cli("set", path, "lab:probe=P-9")[2])
        self.assertEqual(metacrud.read(path).get("lab:probe"), ["P-9"])

    def test_writing_what_is_there_changes_nothing(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.assertEqual(metacrud.write(path, metacrud.read(path)), [])
                self.assertEqual(rb(path), original)

    def test_a_copy_is_not_put_where_someone_keeps_a_number(self):
        path = self.copy("sample.nc")
        data = rb(path)
        header = netcdf_mod._Header(data)
        layout = header.layout
        raw = layout.named("title") + struct.pack(">I", 4) + layout.number(1, layout.count) \
            + struct.pack(">i", 7)
        added = header.globals.attributes + [netcdf_mod._Attribute("title", 4, raw[-4:], raw)]
        lists = [variable.attributes.raw for variable in header.variables]
        new = header.built(layout.attribute_list(added), lists, 0)
        wb(path, header.built(layout.attribute_list(added), lists, len(new) - header.end)
           + data[header.end:])
        self.assertEqual(metacrud.read(path).opaque, self.FOREIGN + ["title"])
        self.assertEqual(self.run_cli("set", path, "title=Reef survey")[0], 0)
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.opaque, md.notes),
                         (["Reef survey"], self.FOREIGN + ["title"], []))
        header = netcdf_mod._Header(rb(path))
        theirs = [each for each in header.globals.attributes if each.name == "title"]
        self.assertEqual([(each.kind, each.values) for each in theirs],
                         [(4, struct.pack(">i", 7))])

    def test_a_number_under_a_keys_name_is_replaced_when_the_key_is_set(self):
        path = self.copy("sample.nc")
        data = rb(path)
        header = netcdf_mod._Header(data)
        layout = header.layout
        raw = layout.named("dc:title") + struct.pack(">I", 4) \
            + layout.number(1, layout.count) + struct.pack(">i", 7)
        added = header.globals.attributes + [netcdf_mod._Attribute("dc:title", 4, raw[-4:], raw)]
        lists = [variable.attributes.raw for variable in header.variables]
        grown = len(header.built(layout.attribute_list(added), lists, 0)) - header.end
        wb(path, header.built(layout.attribute_list(added), lists, grown) + data[header.end:])
        self.assertEqual(metacrud.read(path).opaque, self.FOREIGN + ["dc:title"])
        self.assertEqual(metacrud.write(path, metacrud.read(path)), [])
        code, out, err = self.run_cli("set", path, "title=Reef survey")
        self.assertEqual((code, out), (0, ""))
        self.assertIn(self.printed(path, nativeattrs.REPLACED % "dc:title"), err)
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.opaque), (["Reef survey"], self.FOREIGN))
        names = [each.name for each in netcdf_mod._Header(rb(path)).globals.attributes]
        self.assertEqual(names.count("dc:title"), 1)

    def test_the_user_is_told_when_the_data_moves(self):
        path = self.copy("sample.nc")
        self.assertEqual(self.run_cli("set", path, "title=Reef survey"),
                         (0, "", self.printed(path, netcdf_mod.MOVED)))
        # The same length again: nothing moves.
        self.assertEqual(self.run_cli("set", path, "title=Reef review"), (0, "", ""))

    @unittest.skipUnless(have("netCDF4"), "netCDF4 is not installed")
    def test_spare_room_after_the_header_is_used_first(self):
        path = self.padded("sample.nc", 256)
        before = self.data(path)
        self.assertEqual(before, self.data(os.path.join(FIXTURES, "sample.nc")))
        start = netcdf_mod._Header(rb(path)).data_start()
        original = rb(path)
        self.assertEqual(self.run_cli("set", path, "title=Reef survey"), (0, "", ""))
        self.assertEqual(netcdf_mod._Header(rb(path)).data_start(), start)
        self.assertEqual(rb(path)[start:], original[start:])
        self.assertEqual(self.data(path), before)
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)
        # More than the room holds: the data moves after all.
        self.assertEqual(self.run_cli("set", path, "description=" + "x" * 400),
                         (0, "", self.printed(path, netcdf_mod.MOVED)))
        self.assertEqual(self.data(path), before)

    def test_what_netcdf_cannot_hold_is_refused(self):
        path = self.copy("sample.nc")
        original = rb(path)
        for argument, message in (
                ("column[a/b].dc:title=x", netcdf_mod.BAD_NAME % "column[a/b].dc:title"),
                # A name NetCDF would not find again: not in composed form.
                ("column[e\u0301].dc:title=x", netcdf_mod.BAD_NAME % "column[e\u0301].dc:title")):
            with self.subTest(argument=argument):
                md = metacrud.read(path)
                scope, key = parse_key(argument.partition("=")[0])
                md.set(key, [argument.partition("=")[2]], scope)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.write(path, md)
                self.assertEqual(str(caught.exception), self.refusal(path, message))
                self.assertEqual(rb(path), original)
        header = netcdf_mod._Header(original)
        lists = [variable.attributes.raw for variable in header.variables]
        with self.assertRaises(MetacrudError) as caught:
            header.built(header.globals.raw, lists, 1 << 31)
        self.assertEqual(str(caught.exception), netcdf_mod.TOO_FAR)

    def test_damaged_and_other_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.nc"))
        for cut in (3, 6, 40, 200):
            with self.subTest(cut=cut):
                path = os.path.join(self.dir, "cut.nc")
                wb(path, whole[:cut])
                with self.assertRaises(MetacrudError):
                    metacrud.read(path)
        path = os.path.join(self.dir, "four.nc")
        wb(path, hdf5_mod.SIGNATURE + b"\x00" * 64)
        with self.assertRaises(MetacrudError) as caught:
            metacrud.read(path)
        self.assertEqual(str(caught.exception), self.refusal(
            path, hdf5_mod.UNREADABLE if have("h5py") else hdf5_mod.NEEDS_H5PY))
        # A list that is neither absent nor of the kind expected.
        path = os.path.join(self.dir, "odd.nc")
        wb(path, whole[:8] + b"\x00\x00\x00\x0c" + whole[12:])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.read(path)
        self.assertEqual(str(caught.exception), self.refusal(path, netcdf_mod.DAMAGED))


class ParquetTests(Base):
    """Parquet files: entries as key-value pairs of the footer."""

    SAMPLES = ("sample.parquet", "sample_bare.parquet", "sample_meta.parquet")

    def pairs(self, path):
        """The footer's key-value pairs as pyarrow reads them."""
        import pyarrow.parquet
        found = pyarrow.parquet.read_metadata(path).metadata or {}
        return {key.decode("utf-8"): value.decode("utf-8") for key, value in found.items()}

    def table(self, path):
        import pyarrow.parquet
        return pyarrow.parquet.read_table(path)

    def with_pairs(self, name, pairs):
        """A copy of a sample whose footer holds these pairs, each as its bytes."""
        path = self.copy(name, "made.parquet")
        data = rb(path)
        footer = parquet_mod._Footer(data)
        made = [parquet_mod._Pair(None, None, raw) for raw in pairs]
        new = footer.with_pairs(footer.pairs + made)
        wb(path, data[:footer.start] + new + struct.pack("<I", len(new)) + b"PAR1")
        return path

    def test_samples_are_read(self):
        self.assertEqual(metacrud.read(self.copy("sample.parquet")).opaque, ["ARROW:schema"])
        md = metacrud.read(self.copy("sample_bare.parquet"))
        self.assertEqual((md.entries, md.opaque), ([], []))
        md = metacrud.read(self.copy("sample_meta.parquet"))
        self.assertEqual((md.entries, sorted(md.opaque)),
                         ([], ["ARROW:schema", "owner", "pandas"]))
        self.assertEqual([handler.name for handler in metacrud.supported_formats()
                          if ".parquet" in handler.extensions], ["parquet"])

    def test_only_the_footer_changes(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                start = parquet_mod._Footer(original).start
                filled = self.fill(path)
                self.assertEqual(metacrud.read(path), filled)
                data = rb(path)
                self.assertEqual(data[:start], original[:start])
                self.assertEqual(struct.unpack("<I", data[-8:-4])[0], len(data) - 8 - start)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(rb(path), original)
                self.assertEqual(metacrud.write(path, metacrud.read(path)), [])
                self.assertEqual(rb(path), original)

    @unittest.skipUnless(have("pyarrow"), "pyarrow is not installed")
    def test_pyarrow_reads_the_pairs_and_the_same_table(self):
        for name in self.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.table(path)
                theirs = self.pairs(path)
                self.assertEqual(self.run_cli(
                    "set", path, "title=Reef survey", "creator=Ann Lee", "creator=Bo \\ Chen",
                    "description=Line one\nLine two", "project=Apollo",
                    "column[depth].qudt:hasUnit=unit:M"), (0, "", ""))
                found = self.pairs(path)
                self.assertEqual({key: found[key] for key in theirs}, theirs)
                self.assertEqual({key: value for key, value in found.items()
                                  if key not in theirs}, {
                    "dc:title": "Reef survey",
                    "dc:creator": "Ann Lee\nBo \\\\ Chen",
                    "dc:description": "Line one\\nLine two",
                    "local:project": "Apollo",
                    "column[depth].qudt:hasUnit": "unit:M",
                    "metacrud:prefixes": "dc = http://purl.org/dc/elements/1.1/\n"
                                         "local = urn:metacrud:local/\n"
                                         "qudt = http://qudt.org/schema/qudt/\n"
                                         "unit = http://qudt.org/vocab/unit/"})
                self.assertTrue(self.table(path).equals(before))
                import pyarrow.parquet
                was = pyarrow.parquet.read_metadata(os.path.join(FIXTURES, name))
                now = pyarrow.parquet.read_metadata(path)
                self.assertEqual((now.num_rows, now.num_row_groups, now.created_by,
                                  now.format_version, now.schema.to_arrow_schema()),
                                 (was.num_rows, was.num_row_groups, was.created_by,
                                  was.format_version, was.schema.to_arrow_schema()))
                self.assertEqual(now.row_group(0).to_dict(), was.row_group(0).to_dict())

    @unittest.skipUnless(have("pyarrow"), "pyarrow is not installed")
    def test_a_file_pyarrow_writes_with_our_keys_is_read(self):
        import pyarrow
        import pyarrow.parquet
        path = os.path.join(self.dir, "theirs.parquet")
        table = pyarrow.table({"depth": [1.0, 2.0]}).replace_schema_metadata({
            "dc:title": "Written by Arrow", "dc:subject": "reef\nshore", "lab:probe": "P-7",
            "metacrud:prefixes": "dc = http://purl.org/dc/elements/1.1/"})
        pyarrow.parquet.write_table(table, path)
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.get("dc:subject")),
                         (["Written by Arrow"], ["reef", "shore"]))
        # lab is not a prefix the file declares: that pair is someone else's.
        self.assertEqual(sorted(md.opaque), ["ARROW:schema", "lab:probe"])
        self.assertEqual(self.run_cli("set", path, "title=Changed"), (0, "", ""))
        self.assertEqual(self.pairs(path)["dc:title"], "Changed")
        self.assertEqual(self.pairs(path)["lab:probe"], "P-7")
        # Once the prefix is declared that pair is an entry, kept as it was.
        self.assertEqual(self.run_cli("set", path, "lab:site=Reef", "--prefix",
                                      "lab=http://lab.example/ns#"),
                         (0, "", self.printed(path, nativeattrs.TAKEN_IN % "lab:probe")))
        md = metacrud.read(path)
        self.assertEqual((md.get("lab:probe"), md.get("lab:site"), sorted(md.opaque)),
                         (["P-7"], ["Reef"], ["ARROW:schema"]))
        self.assertEqual(self.pairs(path)["lab:probe"], "P-7")

    def test_pairs_in_other_shapes_stay(self):
        # A pair with no value, one whose key is not text, and one with a
        # field no version of the format has.
        odd = [b"\x18\x05owner\x00", b"\x18\x02\xff\xfe\x18\x01x\x00",
               b"\x18\x03k:v\x18\x01x\x15\x02\x00"]
        path = self.with_pairs("sample_bare.parquet", odd)
        original = rb(path)
        md = metacrud.read(path)
        self.assertEqual(md.entries, [])
        self.assertEqual(md.opaque, ["owner", "(a key that is not text)", "k:v"])
        self.fill(path)
        footer = parquet_mod._Footer(rb(path))
        self.assertEqual([pair.raw for pair in footer.pairs[:3]], odd)
        self.assertEqual(self.run_cli("clear", path), (0, "", ""))
        self.assertEqual(rb(path), original)
        # A pair named as a key would be, but with no value, is replaced
        # when that key is set, and the user is told.
        path = self.with_pairs("sample_bare.parquet", [b"\x18\x08dc:title\x00"])
        self.assertEqual(metacrud.read(path).opaque, ["dc:title"])
        self.assertEqual(self.run_cli("set", path, "project=Apollo"), (0, "", ""))
        self.assertEqual(metacrud.read(path).opaque, ["dc:title"])
        self.assertEqual(self.run_cli("set", path, "title=T"),
                         (0, "", self.printed(path, nativeattrs.REPLACED % "dc:title")))
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.opaque), (["T"], []))
        self.assertEqual([pair.key for pair in parquet_mod._Footer(rb(path)).pairs].count(
            "dc:title"), 1)

    def test_many_pairs_and_long_values(self):
        path = self.copy("sample.parquet")
        md = metacrud.read(path)
        for number in range(40):
            md.set("local:k%d" % number, ["v" * (number + 1) * 50])
        metacrud.write(path, md)
        back = metacrud.read(path)
        self.assertEqual(back.get("local:k39"), ["v" * 2000])
        self.assertEqual(len(back.entries), 40)
        if have("pyarrow"):
            self.assertEqual(len(self.pairs(path)), 42)

    def test_damaged_and_encrypted_files_are_refused(self):
        whole = rb(os.path.join(FIXTURES, "sample.parquet"))
        start = parquet_mod._Footer(whole).start
        path = os.path.join(self.dir, "odd.parquet")
        for data, message in (
                (whole[:-4] + b"PARE", parquet_mod.ENCRYPTED),
                (whole[:-4] + b"PARX", parquet_mod.DAMAGED),
                (whole[:-8] + struct.pack("<I", len(whole)) + b"PAR1", parquet_mod.DAMAGED),
                (whole[:start] + b"\xff" * 20 + struct.pack("<I", 20) + b"PAR1",
                 parquet_mod.DAMAGED),
                (whole[:start + 30] + struct.pack("<I", 30) + b"PAR1", parquet_mod.DAMAGED),
                (whole[:8], parquet_mod.NOT_PARQUET)):
            with self.subTest(message=message, length=len(data)):
                wb(path, data)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertEqual(str(caught.exception), self.refusal(path, message))
                with self.assertRaises(MetacrudError):
                    metacrud.write(path, self.titled())
                self.assertEqual(rb(path), data)

    def titled(self):
        md = Metadata()
        md.set("dc:title", ["A title"])
        return md


class ThriftCompactTests(unittest.TestCase):
    """The compact protocol: finding the fields of a structure and writing them back."""

    def test_fields_of_every_type_are_stepped_over(self):
        data = bytes([
            0x11,                           # field 1: true
            0x12,                           # field 2: false
            0x13, 0x7F,                     # field 3: a byte
            0x15, 0xAC, 0x02,               # field 4: a number, two bytes long
            0x17, 0, 0, 0, 0, 0, 0, 0xF0, 0x3F,     # field 5: a double
            0x18, 0x03, 0x61, 0x62, 0x63,   # field 6: a string
            0x19, 0x25, 0x02, 0x04,         # field 7: a list of two numbers
            0x19, 0x21, 0x01, 0x02,         # field 8: a list of two booleans
            0x1B, 0x01, 0x58, 0x02, 0x01, 0x61,     # field 9: a map of one number to a string
            0x1C, 0x15, 0x02, 0x00,         # field 10: a structure with one field
            0x06, 0xC8, 0x01, 0x02,         # field 100, its number written out
            0x00])
        fields = thriftcompact.Reader(data).fields()
        self.assertEqual([(field.number, field.kind, len(field.value)) for field in fields], [
            (1, 1, 0), (2, 2, 0), (3, 3, 1), (4, 5, 2), (5, 7, 8), (6, 8, 4), (7, 9, 3),
            (8, 9, 3), (9, 11, 5), (10, 12, 3), (100, 6, 1)])
        self.assertEqual(thriftcompact.structure(fields), data)
        # Without the field before it, a field's header is written again.
        self.assertEqual(thriftcompact.structure(fields[:5] + fields[6:]),
                         data[:16] + bytes([0x29]) + data[22:])
        self.assertEqual(thriftcompact.Reader(fields[5].value).binary(), b"abc")
        self.assertEqual(thriftcompact.Reader(fields[6].value).list_header(), (2, 5))

    def test_numbers_strings_and_headers_are_written(self):
        self.assertEqual(thriftcompact.varint(0), b"\x00")
        self.assertEqual(thriftcompact.varint(300), b"\xac\x02")
        self.assertEqual(thriftcompact.Reader(b"\xac\x02").varint(), 300)
        self.assertEqual(thriftcompact.binary(b"abc"), b"\x03abc")
        self.assertEqual(thriftcompact.list_header(2, 12), b"\x2c")
        self.assertEqual(thriftcompact.list_header(15, 12), b"\xfc\x0f")
        self.assertEqual(thriftcompact.Reader(b"\xfc\x0f").list_header(), (15, 12))
        self.assertEqual(thriftcompact.field_header(5, 9, 4), b"\x19")
        self.assertEqual(thriftcompact.field_header(5, 9, 0), b"\x59")
        self.assertEqual(thriftcompact.field_header(100, 6, 5), b"\x06\xc8\x01")

    def test_damage_is_an_error(self):
        for data in (b"", b"\x18", b"\x18\x05ab", b"\x1f\x00", b"\x19\xfc",
                     b"\x15" + b"\xff" * 11, b"\x1c" * 80):
            with self.subTest(data=data):
                with self.assertRaises(MetacrudError) as caught:
                    thriftcompact.Reader(data).fields()
                self.assertEqual(str(caught.exception), thriftcompact.DAMAGED)


class Hdf5Tests(Base):
    """HDF5 files, and NetCDF-4 files, through the h5py package."""

    # The attributes a NetCDF file's conventions name, which metacrud writes.
    NATIVE = ("title", "institution", "source", "summary", "comment", "creator_name")

    def content(self, path):
        """Everything in the file that is not metacrud's: each group and
        dataset by path, with its values and its other attributes."""
        import h5py
        found = {}
        with h5py.File(path, "r") as file:
            items = {"/": file}
            file.visititems(lambda name, item: items.__setitem__(name, item))
            for name, item in items.items():
                values = item[()].tolist() if isinstance(item, h5py.Dataset) else None
                others = {each: repr(item.attrs[each]) for each in item.attrs
                          if ":" not in each and each not in self.NATIVE}
                found[name] = (values, others)
        return found

    def attributes(self, path, item="/"):
        import h5py
        with h5py.File(path, "r") as file:
            return {name: file[item].attrs[name] for name in file[item].attrs}

    def test_the_handlers_are_there_with_or_without_h5py(self):
        by_extension = {extension: handler.name for handler in metacrud.supported_formats()
                        for extension in handler.extensions}
        self.assertEqual((by_extension[".h5"], by_extension[".hdf5"], by_extension[".nc"]),
                         ("hdf5", "hdf5", "netcdf"))

    def test_without_h5py_the_file_is_refused_and_says_why(self):
        for name in ("sample.h5", "sample_nc4.nc"):
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                with mock.patch.dict(sys.modules, {"h5py": None}):
                    with self.assertRaises(MetacrudError) as caught:
                        metacrud.read(path)
                    self.assertEqual(str(caught.exception),
                                     self.refusal(path, hdf5_mod.NEEDS_H5PY))
                    self.assertEqual(self.run_cli("set", path, "title=T"),
                                     (2, "", self.printed(path, hdf5_mod.NEEDS_H5PY)))
                    # A classic NetCDF file needs nothing.
                    self.assertEqual(metacrud.read(self.copy("sample.nc")).entries, [])
                self.assertEqual(rb(path), original)

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_samples_are_read(self):
        md = metacrud.read(self.copy("sample.h5"))
        self.assertEqual((md.entries, md.opaque), ([], ["owner", "revision"]))
        md = metacrud.read(self.copy("sample_nc4.nc"))
        self.assertEqual([(entry.key, entry.value) for entry in md.entries],
                         [("dc:title", "Reef survey"), ("dc:publisher", "Marine Lab")])
        self.assertIn("history", md.opaque)

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_everything_else_in_the_file_is_what_it_was(self):
        for name in ("sample.h5", "sample_nc4.nc"):
            with self.subTest(file=name):
                path = self.copy(name)
                before = self.content(path)
                filled = self.fill(path)
                self.assertEqual(metacrud.read(path), filled)
                self.assertEqual(self.content(path), before)
                self.assertEqual(self.run_cli("list", path)[0], 0)
                unchanged = rb(path)
                self.assertEqual(metacrud.write(path, metacrud.read(path)), [])
                self.assertEqual(rb(path), unchanged)
                self.assertEqual(self.run_cli("clear", path), (0, "", ""))
                self.assertEqual(metacrud.read(path).entries, [])
                self.assertEqual(self.content(path), before)

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_every_key_is_an_attribute_of_the_root_group(self):
        path = self.copy("sample.h5")
        self.assertEqual(self.run_cli(
            "set", path, "title=Reef survey", "creator=Ann Lee", "creator=Bo Chen",
            "column[depth].qudt:hasUnit=unit:M", "column[casts/temp].dc:description=Temperature",
            "sheet[Summary].local:reviewed=yes"), (0, "", ""))
        root = self.attributes(path)
        self.assertEqual({name: value for name, value in root.items()
                          if name not in ("owner", "revision")}, {
            "dc:title": "Reef survey",
            "dc:creator": "Ann Lee\nBo Chen",
            "column[depth].qudt:hasUnit": "unit:M",
            "column[casts/temp].dc:description": "Temperature",
            "sheet[Summary].local:reviewed": "yes",
            "metacrud:prefixes": "dc = http://purl.org/dc/elements/1.1/\n"
                                 "qudt = http://qudt.org/schema/qudt/\n"
                                 "unit = http://qudt.org/vocab/unit/\n"
                                 "local = urn:metacrud:local/"})
        self.assertEqual((root["owner"], int(root["revision"])), ("Marine Lab", 3))
        # A dataset is not taken for a column: its attributes are its own.
        self.assertEqual(self.attributes(path, "depth"), {"units": "m"})
        self.assertEqual(self.attributes(path, "casts/temp"), {})
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:description", ("column", "casts/temp")), ["Temperature"])
        self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_keys_an_earlier_version_kept_on_a_dataset_are_read_and_moved(self):
        import h5py
        path = self.copy("sample.h5")
        with h5py.File(path, "r+") as file:
            file["depth"].attrs["qudt:hasUnit"] = "unit:M"
            file["casts/temp"].attrs["dc:description"] = "Temperature"
        md = metacrud.read(path)
        self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:M"])
        self.assertEqual(md.get("dc:description", ("column", "casts/temp")), ["Temperature"])
        self.assertEqual(self.run_cli("set", path, "column[depth].qudt:hasUnit=unit:FT"),
                         (0, "", ""))
        self.assertEqual(self.attributes(path, "depth"), {"units": "m"})
        self.assertEqual(self.attributes(path, "casts/temp"), {})
        root = self.attributes(path)
        self.assertEqual((root["column[depth].qudt:hasUnit"],
                          root["column[casts/temp].dc:description"]), ("unit:FT", "Temperature"))

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_an_attribute_someone_else_wrote_is_replaced_or_taken_in_and_said_so(self):
        import h5py
        path = self.copy("sample.h5")
        with h5py.File(path, "r+") as file:
            file.attrs["dc:title"] = 5
            file.attrs["lab:probe"] = "P-7"
        md = metacrud.read(path)
        self.assertEqual((md.entries, sorted(md.opaque)),
                         ([], ["dc:title", "lab:probe", "owner", "revision"]))
        self.assertEqual(self.run_cli("set", path, "description=Fine"), (0, "", ""))
        self.assertEqual(sorted(metacrud.read(path).opaque),
                         ["dc:title", "lab:probe", "owner", "revision"])
        # A number under a key's name is replaced when the key is set.
        self.assertEqual(self.run_cli("set", path, "title=T"),
                         (0, "", self.printed(path, nativeattrs.REPLACED % "dc:title")))
        self.assertEqual(self.attributes(path)["dc:title"], "T")
        # Text under a name that becomes a key is kept, as an entry.
        self.assertEqual(self.run_cli("set", path, "lab:site=Reef", "--prefix",
                                      "lab=http://lab.example/ns#"),
                         (0, "", self.printed(path, nativeattrs.TAKEN_IN % "lab:probe")))
        md = metacrud.read(path)
        self.assertEqual((md.get("lab:probe"), md.get("lab:site"), md.get("dc:title")),
                         (["P-7"], ["Reef"], ["T"]))
        self.assertEqual(sorted(md.opaque), ["owner", "revision"])
        # Setting a key someone else's text is under replaces that text.
        path = self.copy("sample.h5")
        with h5py.File(path, "r+") as file:
            file.attrs["lab:probe"] = "P-7"
        self.assertEqual(self.run_cli("set", path, "lab:probe=P-9", "--prefix",
                                      "lab=http://lab.example/ns#"),
                         (0, "", self.printed(path, nativeattrs.REPLACED % "lab:probe")))
        self.assertEqual(metacrud.read(path).get("lab:probe"), ["P-9"])

    @unittest.skipUnless(have("h5py") and have("netCDF4"), "h5py or netCDF4 is not installed")
    def test_a_netcdf4_file_has_the_conventions_names_as_copies(self):
        import netCDF4
        path = self.copy("sample_nc4.nc")
        with netCDF4.Dataset(path) as dataset:
            before = {name: variable[:].tolist() for name, variable in dataset.variables.items()}
        self.assertEqual(self.run_cli(
            "set", path, "title=Reef survey, second pass", "description=A summary",
            "creator=Ann Lee", "dcterms:license=https://creativecommons.org/licenses/by/4.0/",
            "column[temp].qudt:hasUnit=unit:DEG_C"), (0, "", ""))
        with netCDF4.Dataset(path) as dataset:
            found = {name: dataset.getncattr(name) for name in dataset.ncattrs()}
            # The institution was not changed, so it stays where the file had it.
            self.assertEqual(found, {
                "title": "Reef survey, second pass", "dc:title": "Reef survey, second pass",
                "institution": "Marine Lab",
                # The sample was made before the tool was renamed.
                "history": "made for the %s tests" % ("im" + "print"),
                "summary": "A summary", "dc:description": "A summary",
                "creator_name": "Ann Lee", "dc:creator": "Ann Lee",
                "dcterms:license": "https://creativecommons.org/licenses/by/4.0/",
                "column[temp].qudt:hasUnit": "unit:DEG_C",
                "metacrud:prefixes": "dc = http://purl.org/dc/elements/1.1/\n"
                                     "dcterms = http://purl.org/dc/terms/\n"
                                     "qudt = http://qudt.org/schema/qudt/\n"
                                     "unit = http://qudt.org/vocab/unit/"})
            temp = dataset.variables["temp"]
            self.assertEqual({name: temp.getncattr(name) for name in temp.ncattrs()},
                             {"units": "degC"})
            self.assertEqual(temp.filters()["zlib"], True)
            self.assertEqual({name: variable[:].tolist()
                              for name, variable in dataset.variables.items()}, before)
            self.assertEqual(dataset.data_model, "NETCDF4")
        self.run_cli("add", path, "creator=Bo Chen")
        with netCDF4.Dataset(path) as dataset:
            self.assertNotIn("creator_name", dataset.ncattrs())
            self.assertEqual(dataset.getncattr("dc:creator"), "Ann Lee\nBo Chen")
        # Another program changes the copy: the key's own attribute is read.
        with netCDF4.Dataset(path, "a") as dataset:
            dataset.title = "Changed elsewhere"
        md = metacrud.read(path)
        self.assertEqual((md.get("dc:title"), md.notes), (
            ["Reef survey, second pass"], [nativeattrs.DIFFERS % ("title", "dc:title")]))
        self.run_cli("set", path, "local:x=1")
        with netCDF4.Dataset(path) as dataset:
            self.assertEqual(dataset.title, "Reef survey, second pass")

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_a_file_h5py_cannot_open_is_refused(self):
        for name in ("broken.h5", "broken.nc"):
            with self.subTest(file=name):
                path = os.path.join(self.dir, name)
                data = hdf5_mod.SIGNATURE + b"\x00" * 64
                wb(path, data)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.read(path)
                self.assertEqual(str(caught.exception),
                                 self.refusal(path, hdf5_mod.UNREADABLE))
                with self.assertRaises(MetacrudError):
                    metacrud.write(path, Metadata())
                self.assertEqual(rb(path), data)
        whole = rb(os.path.join(FIXTURES, "sample.h5"))
        path = os.path.join(self.dir, "cut.h5")
        wb(path, whole[:600])
        with self.assertRaises(MetacrudError):
            metacrud.read(path)


class WorkbookColumnTests(Base):
    """Columns of the sheets of a workbook: a part of a part."""

    WORKBOOKS = ("sample_sheets.xlsx", "sample_sheets.ods")
    SHEETS = [("Summary", ["site", "depth", "temp ]"]),
              ("Readings", ["time", "depth", "2024"]),
              ("Empty", [])]
    DEPTH = ("column", "depth", ("sheet", "Summary"))
    MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
    WORKBOOK_PARTS = [
        ("[Content_Types].xml",
         "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>"),
        ("_rels/.rels",
         "<Relationships xmlns='%s'><Relationship Id='rId1' Type='http://schemas."
         "openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
         "Target='xl/workbook.xml'/></Relationships>" % RELS),
        ("xl/workbook.xml",
         "<workbook xmlns='%s' "
         "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
         "<sheets><sheet name='Inline' sheetId='1' r:id='rId1'/>"
         "<sheet name='Chart' sheetId='2' r:id='rId2'/>"
         "<sheet name='Rich' sheetId='3' r:id='rId3'/></sheets></workbook>" % MAIN),
        ("xl/_rels/workbook.xml.rels",
         "<Relationships xmlns='%s'>"
         "<Relationship Id='rId1' Type='http://x/worksheet' Target='worksheets/one.xml'/>"
         "<Relationship Id='rId2' Type='http://x/chartsheet' Target='chartsheets/c.xml'/>"
         "<Relationship Id='rId3' Type='http://x/worksheet' Target='/xl/worksheets/two.xml'/>"
         "<Relationship Id='rId4' Type='http://x/sharedStrings' Target='sharedStrings.xml'/>"
         "</Relationships>" % RELS),
        ("xl/worksheets/one.xml",
         "<worksheet xmlns='%s'>"
         "<sheetData><row r='1'><c r='A1'/></row><row r='3'>"
         "<c r='A3' t='inlineStr'><is><t>name</t></is></c>"
         "<c r='B3' t='str'><f>1+1</f><v>made</v></c><c r='C3'><v>7</v></c>"
         "<c r='D3' t='b'><v>1</v></c></row>"
         "<row r='4'><c r='A4' t='inlineStr'><is><t>not a heading</t></is></c></row>"
         "</sheetData></worksheet>" % MAIN),
        ("xl/chartsheets/c.xml", "<chartsheet xmlns='%s'/>" % MAIN),
        ("xl/worksheets/two.xml",
         "<worksheet xmlns='%s'>"
         "<sheetData><row r='1'><c r='A1' t='s'><v>2</v></c><c r='B1' t='s'><v>0</v></c>"
         "<c r='C1' t='s'><v>9</v></c></row></sheetData></worksheet>" % MAIN),
        ("xl/sharedStrings.xml",
         "<sst xmlns='%s'>"
         "<si><t>plain</t></si><si><t>unused</t></si>"
         "<si><r><t>ri</t></r><r><rPr/><t>ch</t></r><rPh><t>reading</t></rPh></si>"
         "<si><t>after</t></si></sst>" % MAIN),
    ]

    def package(self, name, parts):
        """A ZIP package holding these parts, as a file."""
        path = os.path.join(self.dir, name)
        with zipfile.ZipFile(path, "w") as package:
            for part, text in parts:
                package.writestr(part, text)
        return path

    def refused(self, call, message):
        with self.assertRaises(MetacrudError) as caught:
            call()
        self.assertEqual(str(caught.exception), message)

    def test_a_part_of_a_part_is_written_outermost_first(self):
        text = "sheet[Summary].column[depth].qudt:hasUnit"
        self.assertEqual(parse_key(text), (self.DEPTH, "qudt:hasUnit"))
        self.assertEqual(format_key(self.DEPTH, "qudt:hasUnit"), text)
        self.assertEqual(metacrud.format_scope(self.DEPTH), "sheet[Summary].column[depth]")
        awkward = ("column", "a ] b", ("sheet", "Q1.final [x]"))
        self.assertEqual(parse_key(format_key(awkward, "dc:title")), (awkward, "dc:title"))
        deep = ("field", "f", ("dataset", "d", ("group", "g")))
        self.assertEqual(format_key(deep, "local:k"), "group[g].dataset[d].field[f].local:k")
        self.assertEqual(parse_key("group[g].dataset[d].field[f].k"), (deep, "local:k"))
        self.assertEqual(model.scope_within(self.DEPTH), ("sheet", "Summary"))
        self.assertIsNone(model.scope_within(("sheet", "Summary")))
        self.assertIsNone(model.scope_within(None))
        self.assertEqual(model.split_scope(text[:-4]),
                         ("sheet[Summary].column[depth].", "qudt:has"))
        # A value that looks like a part is still a value.
        self.assertEqual(model.parse_line("sheet[a].column[b].dc:title = sheet[c].column[d].x"),
                         ("sheet[a].column[b].dc:title", "sheet[c].column[d].x"))

    def test_every_format_keeps_a_column_of_a_sheet(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                md = metacrud.read(path)
                md.set("qudt:hasUnit", ["unit:M"], self.DEPTH)
                md.set("dc:description", ["Depth = below ] datum"], self.DEPTH)
                md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
                metacrud.write(path, md)
                back = metacrud.read(path)
                self.assertEqual(back.get("qudt:hasUnit", self.DEPTH), ["unit:M"])
                self.assertEqual(back.get("dc:description", self.DEPTH),
                                 ["Depth = below ] datum"])
                self.assertEqual(back.get("local:reviewed", ("sheet", "Summary")), ["yes"])
                self.assertEqual(self.run_cli("get", path,
                                              "sheet[Summary].column[depth].qudt:hasUnit"),
                                 (0, "unit:M\n", ""))

    def test_forms_stored_as_rdf_describe_a_sheets_columns_in_its_table(self):
        for name, form, written in (
                ("sample.png", ["--xmp-form", "rdf"], b"<rdfs:label>Summary</rdfs:label>"),
                ("sample.json", ["--json-form", "json-ld"], b'"rdfs:label": "Summary"')):
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(self.run_cli(
                    "set", path, "sheet[Summary].column[depth].qudt:hasUnit=unit:M",
                    "column[depth].qudt:hasUnit=unit:FT",
                    "sheet[Summary].row[3].local:checked=yes", *form), (0, "", ""))
                stored = rb(path)
                self.assertIn(written, stored)
                self.assertNotIn(b"sheet[Summary].column[depth]", stored)
                # Anything deeper than a sheet's column stays a line.
                self.assertIn(b"sheet[Summary].row[3].local:checked = yes", stored)
                md = metacrud.read(path)
                self.assertEqual(md.get("qudt:hasUnit", self.DEPTH), ["unit:M"])
                self.assertEqual(md.get("qudt:hasUnit", ("column", "depth")), ["unit:FT"])
                self.assertEqual(md.get("local:checked", ("row", "3", ("sheet", "Summary"))),
                                 ["yes"])

    def test_export_describes_a_sheet_as_a_table(self):
        md = Metadata()
        md.set("dc:title", ["Survey"])
        md.set("qudt:hasUnit", ["unit:M"], self.DEPTH)
        md.set("dc:description", ["Depth"], self.DEPTH)
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "temp", ("sheet", "Summary")))
        md.set("local:reviewed", ["yes"], ("sheet", "Summary"))
        md.set("local:note", ["no columns"], ("sheet", "Notes"))
        md.set("local:k", ["v"], ("dataset", "d", ("group", "g")))
        turtle = export.to_turtle(md)
        self.assertIn("\n".join([
            '   csvw:table [ rdfs:label "Summary" ;',
            '        local:reviewed "yes" ;',
            '        csvw:tableSchema [ csvw:column (',
            '            [ csvw:name "depth" ;',
            '              qudt:hasUnit unit:M ;',
            '              dc:description "Depth" ]',
            '            [ csvw:name "temp" ;',
            '              qudt:hasUnit unit:DEG_C ]',
            '          ) ] ] ,',
            '      [ rdfs:label "Notes" ;',
            '        local:note "no columns" ] ;']), turtle)
        self.assertIn("\n".join([
            '   metacrud:part [ metacrud:partType "group" ;',
            '        metacrud:partName "g" ;',
            '        metacrud:part [ metacrud:partType "dataset" ;',
            '              metacrud:partName "d" ;',
            '              local:k "v" ] ] .']), turtle)
        for prefix in ("csvw", "rdfs", "metacrud"):
            self.assertIn("@prefix %s: <%s> ." % (prefix, KNOWN_PREFIXES[prefix]), turtle)
        document = export.to_document(md)
        self.assertEqual(document["entries"][1]["scope"], {
            "type": "column", "name": "depth", "within": {"type": "sheet", "name": "Summary"}})
        self.assertEqual(document["entries"][4]["scope"], {"type": "sheet", "name": "Summary"})

    @unittest.skipUnless(have("rdflib"), "rdflib is not installed")
    def test_exported_tables_are_read_by_an_rdf_parser(self):
        import rdflib
        from rdflib.collection import Collection
        md = Metadata()
        md.set("qudt:hasUnit", ["unit:M"], self.DEPTH)
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "temp", ("sheet", "Summary")))
        md.set("qudt:hasUnit", ["unit:FT"], ("column", "depth", ("sheet", "Readings")))
        graph = rdflib.Graph().parse(data=export.to_turtle(md), format="turtle",
                                     publicID="file:///book.xlsx")
        csvw = rdflib.Namespace(KNOWN_PREFIXES["csvw"])
        qudt = rdflib.Namespace(KNOWN_PREFIXES["qudt"])
        tables = {str(graph.value(table, rdflib.RDFS.label)): table
                  for table in graph.objects(rdflib.URIRef("file:///book.xlsx"), csvw.table)}
        self.assertEqual(sorted(tables), ["Readings", "Summary"])
        schema = graph.value(tables["Summary"], csvw.tableSchema)
        columns = list(Collection(graph, graph.value(schema, csvw.column)))
        self.assertEqual([str(graph.value(column, csvw.name)) for column in columns],
                         ["depth", "temp"])
        self.assertEqual(graph.value(columns[0], qudt.hasUnit),
                         rdflib.URIRef(KNOWN_PREFIXES["unit"] + "M"))

    def test_sheets_and_headings_of_the_fixtures(self):
        for name in self.WORKBOOKS:
            with self.subTest(file=name):
                path = self.copy(name)
                before = sha(path)
                self.assertTrue(metacrud.is_table(path))
                self.assertEqual(metacrud.sheet_names(path), [each for each, _ in self.SHEETS])
                for sheet, header in self.SHEETS:
                    self.assertEqual(metacrud.column_names(path, sheet), header)
                self.assertEqual(sha(path), before)
                self.refused(lambda: metacrud.column_names(path),
                             "%s: no sheet named (sheets: Summary, Readings, Empty)" % path)
                self.refused(lambda: metacrud.column_names(path, "Sumary"),
                             "%s: no sheet Sumary; did you mean Summary?" % path)
                self.refused(lambda: metacrud.column_names(path, "zzzzzz"),
                             "%s: no sheet zzzzzz (sheets: Summary, Readings, Empty)" % path)
        for name in ("sample.xlsx", "sample.ods"):
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(metacrud.sheet_names(path), ["Sheet"])
                # With one sheet there is nothing to name.
                self.assertEqual(metacrud.column_names(path), ["a", "b"])
        for name in ("sample.docx", "sample.odt", "sample.csv", "sample.xls", "sample.png"):
            with self.subTest(file=name):
                self.assertEqual(metacrud.sheet_names(self.copy(name)), [])
        table = self.copy("sample.csv")
        self.refused(lambda: metacrud.column_names(table, "Summary"),
                     "%s: not a workbook" % table)

    def test_cells_of_every_kind_are_headings(self):
        path = self.package("made.xlsx", self.WORKBOOK_PARTS)
        self.assertEqual(metacrud.sheet_names(path), ["Inline", "Chart", "Rich"])
        self.assertEqual(metacrud.column_names(path, "Inline"), ["name", "made", "7", "1"])
        # A sheet that is a chart has no cells.
        self.assertEqual(metacrud.column_names(path, "Chart"), [])
        # A string in several runs is one heading; its phonetic reading is no part of it.
        self.assertEqual(metacrud.column_names(path, "Rich"), ["rich", "plain"])

    def test_a_workbook_that_cannot_be_read_is_refused(self):
        parts = [(name, text.replace("</sheets>", "") if name == "xl/workbook.xml" else text)
                 for name, text in self.WORKBOOK_PARTS]
        path = self.package("broken.xlsx", parts)
        self.refused(lambda: metacrud.column_names(path, "Inline"),
                     "%s: the sheets cannot be read" % path)
        self.assertFalse(metacrud.is_table(path))

    def test_column_command_on_a_workbook(self):
        for name in self.WORKBOOKS:
            with self.subTest(file=name):
                path = self.copy(name)
                self.assertEqual(self.run_cli("column", path, "depth", "unit=M",
                                              "desc=Below datum", "--sheet", "Summary"),
                                 (0, "", ""))
                self.assertEqual(self.run_cli("column", path, "depth", "unit=FT",
                                              "--sheet", "Readings"), (0, "", ""))
                md = metacrud.read(path)
                self.assertEqual(md.get("qudt:hasUnit", self.DEPTH), ["unit:M"])
                self.assertEqual(
                    md.get("qudt:hasUnit", ("column", "depth", ("sheet", "Readings"))),
                    ["unit:FT"])
                self.assertEqual(self.run_cli("column", path, "depth", "--sheet", "Summary"),
                                 (0, "sheet[Summary].column[depth]\n"
                                     "  qudt:hasUnit    unit:M\n"
                                     "  dc:description  Below datum\n", ""))
                self.assertEqual(
                    self.run_cli("column", path, "dept", "unit=M", "--sheet", "Summary"),
                    (0, "", "metacrud: note: dept is not a column in the header row; "
                            "did you mean depth?\n"))
                before = sha(path)
                self.assertEqual(self.run_cli("column", path, "depth", "unit=M"),
                                 (2, "", "metacrud: %s: no sheet named "
                                         "(sheets: Summary, Readings, Empty)\n" % path))
                self.assertEqual(
                    self.run_cli("column", path, "depth", "unit=M", "--sheet", "Nope"),
                    (2, "", "metacrud: %s: no sheet Nope "
                            "(sheets: Summary, Readings, Empty)\n" % path))
                self.assertEqual(sha(path), before)
        one = self.copy("sample.xlsx")
        self.assertEqual(self.run_cli("column", one, "a", "unit=M"), (0, "", ""))
        self.assertEqual(metacrud.read(one).get("qudt:hasUnit",
                                                ("column", "a", ("sheet", "Sheet"))), ["unit:M"])
        table = self.copy("sample.csv")
        self.assertEqual(self.run_cli("column", table, "air_temp", "unit=K", "--sheet", "x"),
                         (2, "", "metacrud: %s: not a workbook\n" % table))

    def test_columns_command_on_a_workbook(self):
        path = self.copy("sample_sheets.xlsx")
        self.run_cli("column", path, "depth", "unit=M", "--sheet", "Summary")
        self.run_cli("set", path, "sheet[Gone].column[x].dc:description=Lost")
        before = sha(path)
        code, out, err = self.run_cli("columns", path)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join([
            "sheet[Summary]",
            "Column  Unit    Kind  Type  Description",
            "site",
            "depth   unit:M",
            "temp ]",
            "",
            "sheet[Readings]",
            "Column  Unit  Kind  Type  Description",
            "time",
            "depth",
            "2024",
            "",
            "sheet[Empty]",
            "(no columns)",
            "",
            "sheet[Gone] (not in the workbook)",
            "Column                 Unit  Kind  Type  Description",
            "x (not in the header)                    Lost",
            "",
        ]))
        code, out, err = self.run_cli("columns", path, "--sheet", "Readings")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "sheet[Readings]\nColumn  Unit  Kind  Type  Description\n"
                              "time\ndepth\n2024\n")
        document = json.loads(self.run_cli("columns", path, "--json")[1])
        self.assertEqual([(sheet["name"], sheet["in_workbook"]) for sheet in document["sheets"]],
                         [("Summary", True), ("Readings", True), ("Empty", True),
                          ("Gone", False)])
        self.assertEqual(document["sheets"][0]["columns"][1], {
            "name": "depth", "in_header": True, "fields": {"unit": ["unit:M"]},
            "other_keys": []})
        self.assertEqual(sha(path), before)

    def test_check_compares_each_sheet_with_its_header(self):
        path = self.copy("sample_sheets.ods")
        self.run_cli("set", path, "sheet[Summary].column[depth].qudt:hasUnit=unit:M",
                     "sheet[Summary].column[time].dc:description=On another sheet",
                     "sheet[Readings].column[tim].dc:description=A slip",
                     "sheet[Sumary].column[depth].dc:description=No such sheet",
                     "sheet[Summary].local:reviewed=yes")
        code, out, err = self.run_cli("check", path, "--no-default")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines(), [
            "%s: sheet[Sumary]: error: not a sheet in the workbook; did you mean Summary?" % path,
            "%s: sheet[Summary].column[time]: error: not a column in the header" % path,
            "%s: sheet[Readings].column[tim]: error: not a column in the header; "
            "did you mean time?" % path,
        ])
        finding = metacrud.check(path, include_default=False)[0]
        about = [format_key(entry.scope, entry.key) for entry in metacrud.read(path).entries
                 if finding.is_about(entry)]
        self.assertEqual(about, ["sheet[Sumary].column[depth].dc:description"])

    def test_completion_offers_the_columns_of_every_sheet(self):
        path = self.copy("sample_sheets.xlsx")
        self.run_cli("set", path, "sheet[Gone].column[lost].dc:description=x")
        found = completion.complete_words(["column", path, ""], build_parser())
        self.assertEqual(found, ["site", "depth", "time", "2024", "lost"])

    def test_window_logic_shows_one_sheet_at_a_time(self):
        for name in self.WORKBOOKS:
            with self.subTest(file=name):
                path = self.copy(name)
                self.run_cli("column", path, "depth", "unit=FT", "--sheet", "Readings")
                editor = gui.MetadataEditor()
                editor.load(path)
                self.assertTrue(editor.tabular)
                self.assertEqual(editor.sheet_names(), ["Summary", "Readings", "Empty"])
                self.assertEqual((editor.sheet, editor.header),
                                 ("Summary", ["site", "depth", "temp ]"]))
                self.assertEqual(editor.views(), gui.VIEWS)
                self.assertEqual([column.name for column in editor.columns()], editor.header)
                self.assertEqual(editor.column_key_start("depth"),
                                 "sheet[Summary].column[depth].")
                editor.set_column_value("depth", "qudt:hasUnit", "M")
                editor.set_column_value("nowhere", "dc:description", "A slip")
                self.assertEqual(editor.md.get("qudt:hasUnit", self.DEPTH), ["unit:M"])
                self.assertEqual(editor.unset_key("unset:0:csvw:datatype"),
                                 "sheet[Summary].column[site].csvw:datatype")
                self.assertEqual(editor.column_notes(),
                                 ["nowhere is not a column in the header row"
                                  " (to list them: metacrud columns FILE)"])
                self.assertEqual([finding.subject() for finding in editor.findings()],
                                 ["sheet[Summary].column[nowhere]"])
                self.assertIn("column:3", editor.row_findings())
                editor.choose_sheet("Readings")
                self.assertEqual((editor.sheet, editor.header),
                                 ("Readings", ["time", "depth", "2024"]))
                self.assertEqual(editor.columns()[1].text("unit"), "unit:FT")
                self.assertEqual(editor.column_notes(), [])
                editor.choose_sheet("Empty")
                self.assertEqual(editor.columns(), [])
                with self.assertRaises(MetacrudError):
                    editor.choose_sheet("Nope")
                editor.save()
                self.assertEqual(metacrud.read(path).get("qudt:hasUnit", self.DEPTH), ["unit:M"])
        editor = gui.MetadataEditor()
        editor.load(self.copy("sample.csv"))
        self.assertEqual((editor.sheet_names(), editor.sheet), ([], None))
        editor.load(self.copy("sample.docx"))
        self.assertEqual((editor.tabular, editor.sheet_names()), (False, []))

    def workbook_window(self, view):
        """The window on the sheets sample in a column view; skips without Tkinter
        or a display."""
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path = self.copy("sample_sheets.xlsx")
        self.run_cli("column", path, "depth", "unit=FT", "--sheet", "Readings")
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template(), view=view)
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update_idletasks()
        return app

    def test_window_has_a_chooser_for_the_sheet(self):
        app = self.workbook_window("outline")
        self.assertTrue(app.sheet_bar.winfo_manager())
        self.assertEqual(list(app.sheet_box.cget("values")), ["Summary", "Readings", "Empty"])
        self.assertEqual(app.sheet.get(), "Summary")
        self.assertEqual([column.name for column in app.editor.columns()],
                         ["site", "depth", "temp ]"])
        app.sheet.set("Readings")
        app.show_sheet()
        app.update_idletasks()
        self.assertEqual(app.editor.sheet, "Readings")
        self.assertEqual(len(app.outline.tree.get_children()), 3)
        app.load(self.copy("sample.csv"))
        app.update_idletasks()
        self.assertFalse(app.sheet_bar.winfo_manager())

    def test_the_chooser_is_a_row_of_its_own_with_its_label(self):
        app = self.workbook_window("outline")
        # Under the view bar and above the views, whatever the window's width.
        rows = [widget for widget in app.pack_slaves()
                if widget in (app.view_bar, app.sheet_bar, app.body)]
        self.assertEqual(rows, [app.view_bar, app.sheet_bar, app.body])
        self.assertEqual(app.sheet_bar.pack_slaves(), [app.sheet_label, app.sheet_box])
        self.assertEqual(app.sheet_label.cget("text"), "Sheet:")
        # Showing the window again, as every change does, keeps the row where it is.
        app.show_sheet()
        app.update_idletasks()
        rows = [widget for widget in app.pack_slaves()
                if widget in (app.view_bar, app.sheet_bar, app.body)]
        self.assertEqual(rows, [app.view_bar, app.sheet_bar, app.body])

    def test_choosing_a_sheet_changes_it_in_both_column_views(self):
        for view in ("outline", "form"):
            with self.subTest(view=view):
                app = self.workbook_window(view)
                self.assertEqual(app.shown_view, view)
                for sheet, columns in [("Readings", ["time", "depth", "2024"]),
                                       ("Empty", []),
                                       ("Summary", ["site", "depth", "temp ]"])]:
                    # As the box does when a name is picked in it.
                    app.sheet.set(sheet)
                    app.show_sheet()
                    app.update_idletasks()
                    self.assertEqual(app.editor.sheet, sheet)
                    self.assertEqual(app.sheet.get(), sheet)
                    self.assertEqual([column.name for column in app.editor.columns()], columns)
                    shown = app.views[view].tree.get_children()
                    self.assertEqual(len(shown), len(columns))

    def test_text_typed_in_the_form_is_kept_for_the_sheet_it_was_typed_on(self):
        app = self.workbook_window("form")
        form = app.views["form"]
        self.assertEqual(form.selected_column(), "site")
        typed = [box for box in form.boxes if box.key == "dc:description"][0]
        typed.text.set("Where the reading was taken")
        app.sheet.set("Readings")
        app.show_sheet()
        app.update_idletasks()
        self.assertEqual(app.editor.sheet, "Readings")
        self.assertEqual(form.selected_column(), "time")
        self.assertEqual(
            app.editor.md.get("dc:description", ("column", "site", ("sheet", "Summary"))),
            ["Where the reading was taken"])
        self.assertEqual(
            app.editor.md.get("dc:description", ("column", "time", ("sheet", "Readings"))),
            [])


class ConfigTests(Base):
    """metacrud.conf: where it is read from, which file wins, and what it changes."""

    def write(self, *parts, text=""):
        path = os.path.join(self.dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return path

    def environ(self, **more):
        """An environment whose user file is under the test folder."""
        home = os.path.join(self.dir, "home")
        values = {"XDG_CONFIG_HOME": home, "APPDATA": home,
                  "PROGRAMDATA": os.path.join(self.dir, "system")}
        values.update(more)
        return values

    def user_file(self, text):
        return self.write("home", "metacrud", "metacrud.conf", text=text)

    def project_file(self, text):
        return self.write("project", "metacrud.conf", text=text)

    def data_file(self):
        return self.write("project", "data", "deep", "a.txt", text="hello\n")

    def standard_folders(self, config, name, levels=("user", "system")):
        """The folders of this name beside the configuration files of the levels."""
        return tuple(os.path.join(os.path.dirname(file.path), name)
                     for file in config.files if file.level in levels)

    def test_nothing_configured_gives_the_built_in_behavior(self):
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.libraries, self.standard_folders(config, "templates"))
        self.assertEqual(config.vocabulary_folders,
                         self.standard_folders(config, "vocabularies"))
        self.assertEqual(config.default_templates, ())
        self.assertFalse(config.short_names)
        self.assertEqual(config.view, "sectioned")
        self.assertEqual(config.sections, "expanded")
        self.assertIsNone(config.split)
        self.assertEqual([file.level for file in config.files], ["user", "project", "system"])
        self.assertEqual([file.found for file in config.files], [False, False, False])
        self.assertEqual(config.files[0].path,
                         os.path.join(self.dir, "home", "metacrud", "metacrud.conf"))

    def test_project_file_is_the_nearest_one_above_the_file(self):
        project = self.project_file("[templates]\ndefault = report\n[window]\n"
                                    "short names = yes\n[values]\nsplit = ;\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_templates, ("report",))
        self.assertTrue(config.short_names)
        self.assertEqual(config.split, ";")
        self.assertEqual(config.files[1], metacrud.ConfigFile("project", project, True))
        nearer = self.write("project", "data", "metacrud.conf",
                            text="[templates]\ndefault = nearer\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_templates, ("nearer",))
        self.assertEqual(config.files[1].path, nearer)
        # The nearest file is the project's; one further up is not read as well.
        self.assertFalse(config.short_names)

    def test_how_the_sections_start_is_a_setting(self):
        for written, expected in [("collapsed", "collapsed"), ("Expanded", "expanded")]:
            with self.subTest(written=written):
                self.project_file("[window]\nsections = %s\n" % written)
                config = metacrud.load_config(self.data_file(), self.environ())
                self.assertEqual(config.sections, expected)

    def test_the_view_the_window_opens_with_is_a_setting(self):
        for written, expected in [("all entries", "all entries"), ("Column  Outline", "column outline"),
                                  ("sectioned", "sectioned")]:
            with self.subTest(written=written):
                self.project_file("[window]\nview = %s\n" % written)
                config = metacrud.load_config(self.data_file(), self.environ())
                self.assertEqual(config.view, expected)
                self.assertIn(gui.view_named(config.view), [name for name, _ in gui.VIEWS])

    def test_user_wins_over_project(self):
        self.project_file("[templates]\ndefault = report\n[values]\nsplit = ;\n")
        self.user_file("[templates]\ndefault = mine\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_templates, ("mine",))
        self.assertEqual(config.split, ";")

    @unittest.skipIf(os.name == "nt", "the system file is under PROGRAMDATA on Windows")
    def test_system_file_is_in_etc(self):
        files = metacrud.config.config_files(self.data_file(), self.environ())
        self.assertEqual(files[2].path, "/etc/metacrud/metacrud.conf")

    def test_libraries_of_every_level_are_searched_the_users_first(self):
        self.project_file("[templates]\nlibrary =\n    shared\n    other one\n")
        self.user_file("[templates]\nlibrary = mine\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.libraries, (
            os.path.join(self.dir, "home", "metacrud", "mine"),
            os.path.join(self.dir, "project", "shared"),
            os.path.join(self.dir, "project", "other one"))
            + self.standard_folders(config, "templates", ("user", "project", "system")))

    def test_standard_folders_are_searched_after_the_listed_ones(self):
        self.project_file("[vocabularies]\nlibrary = shared\n")
        self.user_file("[vocabularies]\nlibrary = mine\n")
        first = os.path.join(self.dir, "first")
        config = metacrud.load_config(self.data_file(),
                                      self.environ(METACRUD_VOCABULARIES=first))
        self.assertEqual(config.vocabulary_folders, (
            first,
            os.path.join(self.dir, "home", "metacrud", "mine"),
            os.path.join(self.dir, "project", "shared"),
            os.path.join(self.dir, "home", "metacrud", "vocabularies"),
            os.path.join(self.dir, "project", "vocabularies"),
            os.path.dirname(config.files[2].path) + os.sep + "vocabularies"))
        self.assertEqual(config.libraries, (
            os.path.join(self.dir, "home", "metacrud", "templates"),
            os.path.join(self.dir, "project", "templates"),
            os.path.dirname(config.files[2].path) + os.sep + "templates"))

    def test_a_template_in_a_standard_folder_is_found_by_name(self):
        self.write("home", "metacrud", "templates", "mine.template", text="dc:title\n")
        self.write("project", "metacrud.conf", text="")
        self.write("project", "templates", "ours.template", text="dc:creator\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual([field.key for field in metacrud.load_template("mine", config).fields],
                         ["dc:title"])
        self.assertEqual([field.key for field in metacrud.load_template("ours", config).fields],
                         ["dc:creator"])
        self.assertEqual([source.name for source in metacrud.available_templates(config)],
                         ["mine", "ours", "dublin-core"])

    def test_no_standard_folder_is_searched_when_one_file_is_named(self):
        named = self.write("named", "metacrud.conf", text="")
        self.write("named", "templates", "mine.template", text="dc:title\n")
        config = metacrud.load_config(self.data_file(), self.environ(METACRUD_CONFIG=named))
        self.assertEqual((config.libraries, config.vocabulary_folders), ((), ()))

    def test_environment_names_one_file_and_extra_libraries(self):
        self.project_file("[templates]\ndefault = report\n")
        named = self.write("named.conf", text="[values]\nsplit = \" \"\n")
        first = os.path.join(self.dir, "first")
        environ = self.environ(METACRUD_CONFIG=named, METACRUD_TEMPLATES=first)
        config = metacrud.load_config(self.data_file(), environ)
        self.assertEqual(config.files, (metacrud.ConfigFile("METACRUD_CONFIG", named, True),))
        self.assertEqual(config.default_templates, ())
        self.assertEqual(config.split, " ")
        self.assertEqual(config.libraries, (first,))
        with self.assertRaises(MetacrudError) as caught:
            metacrud.load_config(None, self.environ(METACRUD_CONFIG=named + ".gone"))
        self.assertIn("does not exist", str(caught.exception))

    def test_slips_in_a_file_are_errors_that_name_it(self):
        for text, expected in [
            ("[template]\ndefault = x\n", "there is no section [template]"),
            ("[templates]\nlibary = x\n", "there is no setting 'libary' in [templates]"),
            ("[window]\nshort names = perhaps\n", "write yes or no"),
            ("[window]\nview = grid\n", "view in [window] is 'grid'; write one of: sectioned, "
                                        "all entries, column outline, column form"),
            ("[window]\nsections = folded\n", "sections in [window] is 'folded'; write one of: "
                                              "expanded, collapsed"),
            ("default = x\n", "configuration file"),
            ("[DEFAULT]\ndefault = x\n", "[DEFAULT]"),
        ]:
            with self.subTest(text=text):
                path = self.project_file(text)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.load_config(self.data_file(), self.environ())
                self.assertIn(expected, str(caught.exception))
                self.assertIn(path, str(caught.exception))

    def library(self):
        """A configuration with one library holding two templates, one named as the built-in."""
        folder = os.path.join(self.dir, "library")
        self.write("library", "report.template", text="dc:title\ndc:publisher = Acme\n")
        self.write("library", "dublin-core.template", text="dc:title\n")
        self.write("library", "notes.txt", text="not a template\n")
        return folder, metacrud.Config(libraries=(folder, os.path.join(self.dir, "absent")))

    def test_library_templates_are_used_by_name_and_hide_a_built_in(self):
        folder, config = self.library()
        self.assertEqual(metacrud.available_templates(config), [
            metacrud.TemplateSource("dublin-core", folder),
            metacrud.TemplateSource("report", folder),
            metacrud.TemplateSource("dublin-core", "built-in", hidden_by=folder),
        ])
        self.assertEqual(metacrud.template_names(config), ["dublin-core", "report"])
        report = load_template("report", config)
        self.assertEqual(report.name, "report")
        self.assertEqual([field.key for field in report.fields], ["dc:title", "dc:publisher"])
        self.assertEqual(len(load_template("dublin-core", config).fields), 1)
        self.assertEqual(len(load_template(None, config).fields), 1)
        self.assertEqual(len(load_template("dublin-core", metacrud.Config()).fields), 15)
        # A path is still a path.
        by_path = load_template(os.path.join(folder, "report.template"), config)
        self.assertEqual(by_path.name, "report.template")
        with self.assertRaises(MetacrudError) as caught:
            load_template("nosuch", config)
        self.assertIn("dublin-core, report", str(caught.exception))

    def test_default_template_comes_from_the_configuration(self):
        folder, config = self.library()
        config = metacrud.Config(libraries=config.libraries, default_templates=("report",))
        self.assertEqual(load_template(None, config).name, "report")
        self.assertEqual(load_template("dublin-core", config).name, "dublin-core")

    def test_a_default_template_that_does_not_exist_names_the_file_that_set_it(self):
        self.library()
        project = self.project_file("[templates]\nlibrary = ../library\ndefault = team\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_template_file, project)
        with self.assertRaises(MetacrudError) as caught:
            load_template(None, config)
        self.assertEqual(str(caught.exception),
                         "%s: default template 'team' not found" % project)
        # A name asked for directly did not come from the file, so the file is not blamed.
        with self.assertRaises(MetacrudError) as caught:
            load_template("nosuch", config)
        self.assertNotIn(project, str(caught.exception))
        self.assertEqual(load_template("report", config).name, "report")
        # The user's file wins, so it is the one named.
        user = self.user_file("[templates]\ndefault = mine\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_template_file, user)
        self.assertIsNone(metacrud.Config(default_templates=("x",)).default_template_file)

    def test_default_can_name_several_templates(self):
        self.library()
        self.write("library", "extra.template", text="@title Extras\ndc:language = en\n")
        project = self.project_file("[templates]\nlibrary = ../library\n"
                                    "default =\n    report\n    extra\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_templates, ("report", "extra"))
        self.assertEqual(config.default_template_file, project)
        default = load_template(None, config)
        self.assertEqual([part.title for part in default.parts], ["report", "Extras"])
        self.assertEqual([field.key for field in default.fields],
                         ["dc:title", "dc:publisher", "dc:language"])
        more = metacrud.load_templates(["dublin-core"], config)
        self.assertEqual([part.name for part in more.parts],
                         ["report", "extra", "dublin-core"])
        only = metacrud.load_templates(["extra"], config, include_default=False)
        self.assertEqual([part.name for part in only.parts], ["extra"])
        # The whole list comes from the file that wins; the lists are not joined.
        self.user_file("[templates]\ndefault = extra\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.default_templates, ("extra",))

    def test_commands_combine_the_default_templates_with_those_named(self):
        self.configured("[templates]\nlibrary = library\ndefault =\n    report\n"
                        "    dublin-core\n")
        path = self.copy("sample.txt")
        code, out, _ = self.run_cli("config")
        self.assertIn("  default templates   report\n                      dublin-core\n", out)
        self.assertEqual(json.loads(self.run_cli("config", "--json")[1])["default_templates"],
                         ["report", "dublin-core"])
        code, out, _ = self.run_cli("list", path, "--template")
        # The library's dublin-core has one field, which report lists first.
        self.assertEqual(out.split("\n\n", 1)[1],
                         "Not set (template report):\n  dc:title\n"
                         "  dc:publisher  (suggested: Acme)\n")

    def configured(self, text):
        """Make the test folder a project with this configuration and a library; patch the
        environment so the commands read it."""
        self.library()
        named = self.write("metacrud.conf", text=text)
        patch = mock.patch.dict(os.environ, {"METACRUD_CONFIG": named})
        patch.start()
        self.addCleanup(patch.stop)
        return named

    def test_commands_use_the_library_and_the_default_template(self):
        self.configured("[templates]\nlibrary = library\ndefault = report\n")
        path = self.copy("sample.txt")
        code, out, _ = self.run_cli("list", path, "--template")
        self.assertEqual(code, 0)
        self.assertIn("Not set (template report):", out)
        code, out, _ = self.run_cli("list", path, "--template", "dublin-core", "--no-default")
        self.assertIn("Not set (template dublin-core):\n  dc:title\n", out)
        self.assertNotIn("dc:creator", out)
        self.assertNotIn("template report", out)
        code, out, _ = self.run_cli("apply", path)
        self.assertEqual((code, out), (0, "dc:publisher = Acme\n"))
        self.assertEqual(completion.complete_words(["apply", path, "--template", ""],
                                                   build_parser()), ["dublin-core", "report"])

    def test_templates_command_lists_names_and_where_they_come_from(self):
        self.configured("[templates]\nlibrary = library\n")
        folder = os.path.join(self.dir, "library")
        code, out, _ = self.run_cli("templates")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "dublin-core  " + folder,
            "report       " + folder,
            "dublin-core  built-in  (not used: %s has one of this name)" % folder,
        ])
        code, out, _ = self.run_cli("templates", "--json")
        self.assertEqual(json.loads(out)[2], {"name": "dublin-core", "location": "built-in",
                                              "hidden_by": folder})

    def test_templates_command_with_nothing_configured(self):
        code, out, _ = self.run_cli("templates")
        self.assertEqual((code, out), (0, "dublin-core  built-in\n"))

    def test_config_command_shows_files_and_settings(self):
        named = self.configured("[templates]\nlibrary = library\n[values]\nsplit = ;\n")
        code, out, _ = self.run_cli("config")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "Configuration files, the first to set a value wins:",
            "  METACRUD_CONFIG " + named,
            "",
            "Settings in force:",
            "  template libraries  " + os.path.join(self.dir, "library"),
            "  vocabulary folders  (none)",
            "  default templates   dublin-core",
            "  short names         no",
            "  view                sectioned",
            "  sections            expanded",
            "  split values at     ';'",
            "  compact PDFs        yes",
            "  JSON form           json-ld",
            "  XMP form            plain",
            "  column fields       unit = qudt:hasUnit",
            "                      kind = qudt:hasQuantityKind",
            "                      type = csvw:datatype",
            "                      desc = dc:description",
        ])
        code, out, _ = self.run_cli("config", "--json")
        doc = json.loads(out)
        self.assertEqual(doc["split"], ";")
        self.assertEqual(doc["files"], [{"level": "METACRUD_CONFIG", "path": named,
                                         "found": True}])

    def test_config_command_with_nothing_configured(self):
        code, out, _ = self.run_cli("config", "--json")
        doc = json.loads(out)
        self.assertEqual((doc["template_libraries"], doc["default_templates"],
                          doc["short_names"], doc["split"]),
                         ([], ["dublin-core"], False, None))
        code, out, _ = self.run_cli("config")
        self.assertIn("  template libraries  (none)\n", out)
        self.assertIn("  split values at     (never)\n", out)

    def test_configured_separator_splits_unless_the_command_says_otherwise(self):
        self.configured("[values]\nsplit = ;\n")
        path = self.copy("sample.txt")
        self.run_cli("set", path, "keywords=a; b", "title=One; whole")
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:subject"), ["a", "b"])
        self.assertEqual(md.get("dc:title"), ["One; whole"])
        self.run_cli("set", "--no-split", path, "keywords=a; b")
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["a; b"])
        self.run_cli("set", "--split", ",", path, "keywords=a; b,c")
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["a; b", "c"])

    def fields_in_force(self, config):
        return [(field.name, field.key) for field in metacrud.column_fields(config)]

    def test_column_fields_are_the_built_in_four_unless_configured(self):
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.column_fields, ())
        self.assertEqual(metacrud.column_fields(config), metacrud.COLUMN_FIELDS)
        self.assertEqual(metacrud.column_fields(metacrud.Config()), metacrud.COLUMN_FIELDS)

    def test_column_fields_are_added_before_the_description_and_taken_away(self):
        self.project_file("[column fields]\nsource = dcterms:source\ntype =\n"
                          "Doc-Type = dc:type\nowner = acme:owner\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(config.column_fields, (
            ("source", "dcterms:source"), ("type", ""), ("doc-type", "dc:type"),
            ("owner", "acme:owner")))
        self.assertEqual(self.fields_in_force(config), [
            ("unit", "qudt:hasUnit"), ("kind", "qudt:hasQuantityKind"),
            ("source", "dcterms:source"), ("doc-type", "dc:type"), ("owner", "acme:owner"),
            ("desc", "dc:description")])
        source, doc_type, owner = metacrud.column_fields(config)[2:5]
        # The label is the vocabulary's; a key from none goes by its short name.
        self.assertEqual((source.label, source.value_prefix), ("Source", ""))
        self.assertEqual(owner.label, "owner")
        # A key whose values are bundled terms stores them with their prefix.
        self.assertEqual(doc_type.stored("Dataset"), "dcmitype:Dataset")
        self.assertEqual(doc_type.shown("dcmitype:Dataset"), "Dataset")

    def test_a_short_name_for_a_built_in_key_renames_the_field(self):
        cases = [
            ("u = qudt:hasUnit\n", ["u", "kind", "type", "desc"]),
            ("unit =\nu = qudt:hasUnit\n", ["u", "kind", "type", "desc"]),
            ("description = dc:description\nnote = dcterms:source\n",
             ["unit", "kind", "type", "note", "description"]),
            ("unit = qudt:hasUnit\n", ["unit", "kind", "type", "desc"]),
            ("desc =\nnote = dcterms:source\n", ["unit", "kind", "type", "note"]),
            ("unit =\nkind =\ntype =\ndesc =\n", []),
        ]
        for text, names in cases:
            with self.subTest(text=text):
                self.project_file("[column fields]\n" + text)
                config = metacrud.load_config(self.data_file(), self.environ())
                fields = metacrud.column_fields(config)
                self.assertEqual([field.name for field in fields], names)
                unit = [field for field in fields if field.key == "qudt:hasUnit"]
                self.assertEqual([(field.label, field.value_prefix) for field in unit],
                                 [("Unit", "unit")] * len(unit))
        # A short name given to another key no longer stands for the built-in one.
        self.project_file("[column fields]\nunit = dcterms:source\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(self.fields_in_force(config), [
            ("kind", "qudt:hasQuantityKind"), ("type", "csvw:datatype"),
            ("unit", "dcterms:source"), ("desc", "dc:description")])

    def test_column_fields_of_every_level_are_joined_and_the_users_win(self):
        self.project_file("[column fields]\nsource = dcterms:source\n"
                          "method = dcterms:conformsTo\nkind =\nseen = dcterms:date\n")
        self.user_file("[column fields]\nmine = dcterms:audience\nmethod =\n"
                       "kind = qudt:hasQuantityKind\nwhen = dcterms:date\n")
        config = metacrud.load_config(self.data_file(), self.environ())
        self.assertEqual(self.fields_in_force(config), [
            ("unit", "qudt:hasUnit"), ("kind", "qudt:hasQuantityKind"),
            ("type", "csvw:datatype"), ("mine", "dcterms:audience"),
            ("when", "dcterms:date"), ("source", "dcterms:source"),
            ("desc", "dc:description")])

    def test_slips_in_the_column_fields_are_errors_that_name_the_file(self):
        for text, expected in [
            ("my field = dcterms:source\n", "'my field' in [column fields] cannot be a short name"),
            ("9th = dcterms:source\n", "cannot be a short name"),
            ("source = dcterms:so urce\n", "source in [column fields]: invalid key"),
            ("source = dcterms:source\norigin = dcterms:source\n",
             "source and origin in [column fields] are both names for dcterms:source"),
        ]:
            with self.subTest(text=text):
                path = self.project_file("[column fields]\n" + text)
                with self.assertRaises(MetacrudError) as caught:
                    metacrud.load_config(self.data_file(), self.environ())
                self.assertIn(expected, str(caught.exception))
                self.assertIn(path, str(caught.exception))

    def test_commands_know_the_configured_column_fields(self):
        self.configured("[column fields]\nsource = dcterms:source\ntype =\n")
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("column", path, "pressure", "source=Station log",
                                    "unit=HectoPA")
        self.assertEqual((code, err), (0, ""))
        md = metacrud.read(path)
        self.assertEqual(md.get("dcterms:source", ("column", "pressure")), ["Station log"])
        self.assertEqual(md.get("qudt:hasUnit", ("column", "pressure")), ["unit:HectoPA"])
        # A short name that was taken away is not known; the key still is.
        code, _, err = self.run_cli("column", path, "pressure", "type=decimal")
        self.assertEqual(code, 2)
        self.assertIn("use one of unit, kind, source, desc, or a full key", err)
        self.assertEqual(self.run_cli("column", path, "pressure", "csvw:datatype=decimal")[0], 0)
        code, out, _ = self.run_cli("columns", path)
        lines = out.splitlines()
        self.assertEqual(lines[0].split(), ["Column", "Unit", "Kind", "Source", "Description"])
        pressure = [line for line in lines if line.startswith("pressure")]
        self.assertEqual([line.split(None, 1)[1] for line in pressure],
                         ["unit:HectoPA        Station log"])
        self.assertEqual(lines[-1],
                         "Also described with other keys (see metacrud list): pressure")
        code, out, _ = self.run_cli("columns", path, "--json")
        described = {column["name"]: column for column in json.loads(out)["columns"]}
        self.assertEqual(described["pressure"]["fields"],
                         {"unit": ["unit:HectoPA"], "source": ["Station log"]})
        self.assertEqual(described["pressure"]["other_keys"], ["csvw:datatype"])

    def test_config_command_and_completion_show_the_configured_column_fields(self):
        self.configured("[column fields]\nsource = dcterms:source\ntype =\n")
        path = self.copy("sample.csv")
        code, out, _ = self.run_cli("config")
        self.assertEqual(out.splitlines()[-4:], [
            "  column fields       unit = qudt:hasUnit",
            "                      kind = qudt:hasQuantityKind",
            "                      source = dcterms:source",
            "                      desc = dc:description",
        ])
        doc = json.loads(self.run_cli("config", "--json")[1])
        self.assertEqual(doc["column_fields"][2], {"name": "source", "key": "dcterms:source"})
        self.assertEqual(len(doc["column_fields"]), 4)
        parser = build_parser()
        self.assertEqual(completion.complete_words(["column", path, "pressure", ""], parser),
                         ["unit=", "kind=", "source=", "desc="])
        # After an added field the values are as stored; it takes any text, so none here.
        self.assertEqual(
            completion.complete_words(["column", path, "pressure", "unit=HectoP"], parser)[0],
            "unit=HectoPA")
        self.assertEqual(
            completion.complete_words(["column", path, "pressure", "source=St"], parser), [])

    def test_config_command_with_every_column_field_taken_away(self):
        self.configured("[column fields]\nunit =\nkind =\ntype =\ndesc =\n")
        code, out, _ = self.run_cli("config")
        self.assertEqual(out.splitlines()[-1], "  column fields       (none)")
        path = self.copy("sample.csv")
        code, out, _ = self.run_cli("columns", path)
        self.assertEqual(out.splitlines()[0], "Column")

    def test_window_logic_lists_the_configured_column_fields(self):
        config = metacrud.Config(column_fields=(("source", "dcterms:source"), ("type", "")))
        editor = gui.MetadataEditor(usual=metacrud.column_fields(config))
        editor.load(self.copy("sample.csv"))
        pressure = [column for column in editor.columns() if column.name == "pressure"][0]
        self.assertEqual([prop.key for prop in pressure.properties()],
                         ["qudt:hasUnit", "qudt:hasQuantityKind", "dcterms:source",
                          "dc:description"])
        self.assertEqual([prop.name(True) for prop in pressure.properties()],
                         ["Unit", "Kind", "Source", "Description"])
        editor.set_column_value("pressure", "dcterms:source", " Station log ")
        editor.set_column_value("pressure", "qudt:hasUnit", "HectoPA")
        self.assertEqual(editor.md.get("dcterms:source", ("column", "pressure")),
                         ["Station log"])
        self.assertEqual(editor.md.get("qudt:hasUnit", ("column", "pressure")),
                         ["unit:HectoPA"])
        # A field that was taken away is still shown when a file has it, as another key.
        editor.add_in_columns("column[pressure].csvw:datatype", "decimal")
        pressure = [column for column in editor.columns() if column.name == "pressure"][0]
        self.assertEqual(pressure.other_keys, ("csvw:datatype",))
        outline = dict((column.name, rows) for column, rows in editor.outline())
        self.assertEqual([row.prop.key for row in outline["wind_speed"]][2], "dcterms:source")

    def test_a_broken_configuration_is_reported_not_raised(self):
        named = self.configured("[nosuch]\nx = 1\n")
        path = self.copy("sample.txt")
        code, _, err = self.run_cli("list", path, "--template")
        self.assertEqual(code, 2)
        self.assertIn(named, err)
        # Completion stays quiet for someone in the middle of typing.
        self.assertEqual(completion.complete_words(["apply", path, "--template", ""],
                                                   build_parser()), [])

    def test_window_starts_with_short_names_as_configured(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path = self.copy("sample.csv")
        for wanted in (True, False):
            with self.subTest(short_names=wanted):
                try:
                    app = gui_window.App(path, gui.StepTimer(False), load_template(), wanted)
                except tkinter.TclError as exc:
                    self.skipTest("no display: %s" % exc)
                self.addCleanup(app.destroy)
                self.assertEqual(app.short.get(), wanted)


class TemplateTests(Base):
    """Templates say which fields a file should have; blanks are never stored."""

    TEAM = [
        "# Fields every dataset should have",
        "@prefix acme = http://acme.example/ns/",
        "",
        "dc:title",
        "publisher = Acme Ltd",
        "dc:rights = Line one\\nLine two",
        "acme:reviewed = no",
        "column[air_temp].qudt:hasUnit = unit:DEG_C",
        "dc:source =",
    ]

    def team_file(self, lines=None):
        path = os.path.join(self.dir, "team.template")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("\r\n".join(lines or self.TEAM) + "\r\n")
        return path

    def test_default_template_is_the_dublin_core_elements(self):
        template = load_template()
        self.assertEqual(template.name, "dublin-core")
        self.assertEqual(
            [field.key for field in template.fields],
            ["dc:" + name for name in (
                "title creator subject description publisher contributor date type format "
                "identifier source language relation coverage rights").split()])
        self.assertTrue(all(field.scope is None and field.suggestion == ""
                            for field in template.fields))
        self.assertEqual(load_template("dublin-core").fields, template.fields)

    def test_template_file_is_parsed(self):
        template = load_template(self.team_file())
        self.assertEqual(template.name, "team.template")
        self.assertEqual(template.prefixes, {"acme": "http://acme.example/ns/"})
        self.assertEqual(template.fields, [
            TemplateField(None, "dc:title"),
            TemplateField(None, "dc:publisher", "Acme Ltd"),
            TemplateField(None, "dc:rights", "Line one\nLine two"),
            TemplateField(None, "acme:reviewed", "no"),
            TemplateField(("column", "air_temp"), "qudt:hasUnit", "unit:DEG_C"),
            TemplateField(None, "dc:source"),
        ])
        self.assertEqual(template.fields[4].label(), "column[air_temp].qudt:hasUnit")

    def test_scope_names_may_contain_an_equals_sign(self):
        template = Template.from_lines("t", ["column[a=b].qudt:hasUnit",
                                             "column[c=d].qudt:hasUnit = unit:M"])
        self.assertEqual(template.fields, [
            TemplateField(("column", "a=b"), "qudt:hasUnit"),
            TemplateField(("column", "c=d"), "qudt:hasUnit", "unit:M"),
        ])

    def test_bad_templates_are_refused_with_the_line_number(self):
        for lines, line, reason in [
            (["dc:title", "", "title"], 3, "listed twice"),
            (["dc:title", "acme:code"], 2, "unknown prefix"),
            (["# note", "not a key!"], 2, "invalid key"),
            (["@prefix xml = http://example.org/"], 1, "reserved"),
            (["@prefix acme ="], 1, "invalid namespace"),
            (["dc:title", "= value"], 2, "invalid key"),
        ]:
            with self.subTest(lines=lines):
                with self.assertRaises(MetacrudError) as caught:
                    Template.from_lines("team", lines)
                self.assertIn("template team, line %d:" % line, str(caught.exception))
                self.assertIn(reason, str(caught.exception))

    def test_a_prefix_may_be_declared_after_it_is_used(self):
        template = Template.from_lines("t", ["acme:code", "@prefix acme = http://acme.example/"])
        self.assertEqual(template.prefixes, {"acme": "http://acme.example/"})

    def test_unreadable_template_files_are_reported(self):
        with self.assertRaises(MetacrudError) as caught:
            load_template(os.path.join(self.dir, "nothing.template"))
        self.assertIn("dublin-core", str(caught.exception))
        bad = os.path.join(self.dir, "binary.template")
        wb(bad, b"dc:title\n\xff\xfe\n")
        with self.assertRaises(MetacrudError):
            load_template(bad)
        code, _, err = self.run_cli("list", self.copy("sample.csv"), "--template",
                                    os.path.join(self.dir, "nothing.template"))
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("metacrud:"))

    def test_missing_fields_and_stored_blanks(self):
        template = load_template()
        md = Metadata()
        self.assertEqual(template.missing(md), template.fields)
        md.set("dc:title", ["A title"])
        md.set("dc:rights", [""])
        missing = [field.key for field in template.missing(md)]
        self.assertEqual(len(missing), 13)
        self.assertNotIn("dc:title", missing)
        self.assertNotIn("dc:rights", missing)

    def test_list_reports_missing_fields_without_changing_any_file(self):
        team = self.team_file()
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                code, _, err = self.run_cli("set", path, "title=A title", "project=Apollo")
                self.assertEqual(code, 0, err)
                before = sha(path)
                _, plain, _ = self.run_cli("list", path)
                self.assertNotIn("Not set", plain)
                code, out, err = self.run_cli("list", path, "--template")
                self.assertEqual(code, 0, err)
                self.assertTrue(out.startswith(plain))
                stored = metacrud.read(path)
                unset = [field.key for field in load_template().fields
                         if not stored.get(field.key)]
                self.assertNotIn("dc:title", unset)
                self.assertIn("dc:coverage", unset)
                self.assertEqual(out[len(plain):].splitlines(),
                                 ["", "Not set (template dublin-core):"]
                                 + ["  " + key for key in unset])
                code, out, _ = self.run_cli("list", path, "--template", team, "--no-default")
                self.assertEqual(out[len(plain):].splitlines(), [
                    "", "Not set (template team):",
                    "  dc:publisher  (suggested: Acme Ltd)",
                    "  dc:rights  (suggested: Line one\\nLine two)",
                    "  acme:reviewed  (suggested: no)",
                    "  column[air_temp].qudt:hasUnit  (suggested: unit:DEG_C)",
                    "  dc:source",
                ])
                self.assertEqual(sha(path), before)

    def test_list_says_when_nothing_is_missing(self):
        path = self.copy("sample.csv")
        self.run_cli("set", path, "title=A title")
        code, out, _ = self.run_cli("list", path, "--template", self.team_file(["dc:title"]),
                                    "--no-default")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-1], "Every field of template team is set.")

    def test_list_json_with_template(self):
        import json
        path = self.copy("sample.csv")
        self.run_cli("set", path, "title=A title")
        _, plain, _ = self.run_cli("list", path, "--json")
        self.assertNotIn("template", json.loads(plain))
        _, out, _ = self.run_cli("list", path, "--json", "--template", self.team_file(),
                                 "--no-default")
        doc = json.loads(out)
        self.assertEqual(doc["entries"], json.loads(plain)["entries"])
        self.assertEqual(doc["templates"], [{"title": "team",
                                             "missing": doc["template"]["missing"]}])
        self.assertEqual(doc["template"]["name"], "team.template")
        self.assertEqual(doc["template"]["missing"][0],
                         {"scope": None, "key": "dc:publisher", "suggestion": "Acme Ltd"})
        self.assertEqual(doc["template"]["missing"][3],
                         {"scope": {"type": "column", "name": "air_temp"},
                          "key": "qudt:hasUnit", "suggestion": "unit:DEG_C"})
        self.assertEqual(doc["template"]["missing"][4],
                         {"scope": None, "key": "dc:source", "suggestion": None})

    def test_apply_writes_only_suggestions_the_file_lacks(self):
        team = self.team_file()
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                code, _, err = self.run_cli("set", path, "title=A title", "publisher=Kept Ltd")
                self.assertEqual(code, 0, err)
                code, out, err = self.run_cli("apply", path, "--template", team)
                self.assertEqual(code, 0, err)
                self.assertEqual(out.splitlines(), [
                    "dc:rights = Line one\\nLine two",
                    "acme:reviewed = no",
                    "column[air_temp].qudt:hasUnit = unit:DEG_C",
                ])
                got = metacrud.read(path)
                self.assertEqual(got.get("dc:title"), ["A title"])
                self.assertEqual(got.get("dc:publisher"), ["Kept Ltd"])
                self.assertEqual(got.get("dc:rights"), ["Line one\nLine two"])
                self.assertEqual(got.get("acme:reviewed"), ["no"])
                self.assertEqual(got.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])
                self.assertEqual(got.get("dc:source"), [])
                self.assertEqual(got.used_prefixes()["acme"], "http://acme.example/ns/")
                after = sha(path)
                code, out, _ = self.run_cli("apply", path, "--template", team)
                self.assertEqual(code, 0)
                self.assertIn("Nothing to apply", out)
                self.assertEqual(sha(path), after)

    def test_apply_with_the_default_template_changes_nothing(self):
        path = self.copy("sample.png")
        before = sha(path)
        code, out, _ = self.run_cli("apply", path)
        self.assertEqual(code, 0)
        self.assertIn("Nothing to apply", out)
        self.assertEqual(sha(path), before)

    def test_apply_keeps_a_backup_when_asked(self):
        path = self.copy("sample.csv")
        before = sha(path)
        code, _, err = self.run_cli("apply", path, "--template", self.team_file(), "--backup")
        self.assertEqual(code, 0, err)
        self.assertEqual(sha(path + ".bak"), before)

    def test_a_prefix_that_means_something_else_in_the_file_is_refused(self):
        path = self.copy("sample.csv")
        self.run_cli("prefix", path, "acme=http://other.example/ns/")
        before = sha(path)
        code, _, err = self.run_cli("apply", path, "--template", self.team_file())
        self.assertEqual(code, 2)
        self.assertIn("prefix 'acme' means", err)
        self.assertEqual(sha(path), before)

    def test_templates_through_the_python_api(self):
        path = self.copy("sample.pdf")
        template = metacrud.load_template(self.team_file())
        md = metacrud.read(path)
        applied = template.apply_suggestions(md)
        self.assertEqual([field.key for field in applied],
                         ["dc:publisher", "dc:rights", "acme:reviewed", "qudt:hasUnit"])
        title = template.fields[0]
        template.fill(md, title, "Filled in")
        metacrud.write(path, md)
        self.assertEqual([field.key for field in template.missing(metacrud.read(path))],
                         ["dc:source"])
        self.assertEqual(metacrud.read(path).get("dc:title"), ["Filled in"])

    def lab(self):
        """Two templates that overlap: a default-like one and one for a laboratory."""
        first = Template.from_lines("house.template", [
            "@title House rules", "dc:title", "dc:publisher = Acme Ltd", "dc:rights"])
        second = Template.from_lines("lab", [
            "@prefix lab = http://lab.example/ns/", "dc:publisher = Acme Laboratories",
            "lab:bench", "dc:rights", "lab:method = titration"])
        return first, second

    def test_a_template_has_a_title_for_its_heading(self):
        first, second = self.lab()
        self.assertEqual((first.name, first.title), ("house.template", "House rules"))
        self.assertEqual((second.name, second.title), ("lab", "lab"))
        self.assertEqual(load_template(self.team_file()).title, "team")
        self.assertEqual(load_template().title, "dublin-core")
        self.assertEqual(first.parts, (first,))
        self.assertEqual(first.sections(), [("House rules", first.fields)])
        for lines, expected in [(["@title"], "line 1: @title needs a heading"),
                                (["@title A", "dc:title", "@title B"],
                                 "line 3: @title is given twice")]:
            with self.subTest(lines=lines):
                with self.assertRaises(MetacrudError) as caught:
                    Template.from_lines("bad", lines)
                self.assertIn(expected, str(caught.exception))

    def test_templates_combine_in_order_and_the_last_suggestion_wins(self):
        first, second = self.lab()
        both = metacrud.combine_templates([first, second])
        self.assertEqual((both.name, both.title), ("house.template, lab", "House rules, lab"))
        self.assertEqual(both.parts, (first, second))
        self.assertEqual([(field.key, field.suggestion) for field in both.fields], [
            ("dc:title", ""), ("dc:publisher", "Acme Laboratories"), ("dc:rights", ""),
            ("lab:bench", ""), ("lab:method", "titration")])
        self.assertEqual(both.prefixes, {"lab": "http://lab.example/ns/"})
        self.assertEqual(
            [(title, [field.key for field in fields]) for title, fields in both.sections()],
            [("House rules", ["dc:title", "dc:publisher", "dc:rights"]),
             ("lab", ["lab:bench", "lab:method"])])
        # A later template that suggests nothing leaves an earlier suggestion standing.
        swapped = metacrud.combine_templates([second, first])
        self.assertEqual(swapped.fields[0], TemplateField(None, "dc:publisher", "Acme Ltd"))
        # One template is itself; a combined one can be combined again.
        self.assertIs(metacrud.combine_templates([first]), first)
        again = metacrud.combine_templates([both, load_template()])
        self.assertEqual([part.name for part in again.parts],
                         ["house.template", "lab", "dublin-core"])
        # A template all of whose fields come earlier has no section of its own.
        self.assertEqual([title for title, _ in
                          metacrud.combine_templates([load_template(), first]).sections()],
                         ["dublin-core"])

    def test_combined_templates_fill_and_apply_as_one(self):
        both = metacrud.combine_templates(self.lab())
        md = Metadata()
        md.set("dc:title", ["A title"])
        self.assertEqual([field.key for field in both.missing(md)],
                         ["dc:publisher", "dc:rights", "lab:bench", "lab:method"])
        applied = both.apply_suggestions(md)
        self.assertEqual([field.key for field in applied], ["dc:publisher", "lab:method"])
        self.assertEqual(md.get("dc:publisher"), ["Acme Laboratories"])
        self.assertEqual(md.prefixes["lab"], "http://lab.example/ns/")

    def test_templates_that_disagree_on_a_prefix_cannot_be_combined(self):
        first, second = self.lab()
        other = Template.from_lines("other", ["@prefix lab = http://elsewhere.example/",
                                              "lab:bench"])
        with self.assertRaises(MetacrudError) as caught:
            metacrud.combine_templates([first, second, other])
        self.assertEqual(str(caught.exception), "templates lab and other: prefix 'lab' differs")
        with self.assertRaises(MetacrudError) as caught:
            metacrud.combine_templates([])
        self.assertEqual(str(caught.exception), "no template to use")

    def test_load_templates_puts_the_default_first_unless_told_not_to(self):
        team = self.team_file()
        both = metacrud.load_templates([team])
        self.assertEqual([part.name for part in both.parts], ["dublin-core", "team.template"])
        self.assertEqual(both.fields[:15], [
            TemplateField(None, field.key, "Acme Ltd" if field.key == "dc:publisher" else
                          "Line one\nLine two" if field.key == "dc:rights" else "")
            for field in load_template().fields])
        only = metacrud.load_templates([team], include_default=False)
        self.assertEqual(only.fields, load_template(team).fields)
        # Named twice, or named when it is the default already, a template is used once.
        again = metacrud.load_templates(["dublin-core", team, team])
        self.assertEqual([part.name for part in again.parts], ["dublin-core", "team.template"])
        self.assertEqual(metacrud.load_templates().fields, load_template().fields)
        with self.assertRaises(MetacrudError):
            metacrud.load_templates([], include_default=False)

    def test_list_shows_what_each_template_lacks(self):
        team = self.team_file()
        path = self.copy("sample.csv")
        self.run_cli("set", path, "title=A title", "dc:source=Somewhere")
        _, plain, _ = self.run_cli("list", path)
        code, out, err = self.run_cli("list", path, "--template", team)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith(plain))
        lines = out[len(plain):].splitlines()
        self.assertEqual(lines[:4], ["", "Not set (template dublin-core):", "  dc:creator",
                                     "  dc:subject"])
        self.assertIn("  dc:publisher  (suggested: Acme Ltd)", lines)
        self.assertEqual(lines[lines.index("Not set (template team):") - 1:], [
            "", "Not set (template team):", "  acme:reviewed  (suggested: no)",
            "  column[air_temp].qudt:hasUnit  (suggested: unit:DEG_C)"])
        # Naming the default as well changes nothing; a bare --template is the default alone.
        self.assertEqual(self.run_cli("list", path, "--template", team, "--template",
                                      "dublin-core", "--template")[1], out)
        self.assertNotIn("template team", self.run_cli("list", path, "--template")[1])
        code, out, _ = self.run_cli("list", path, "--json", "--template", team)
        doc = json.loads(out)
        self.assertEqual(doc["template"]["name"], "dublin-core, team.template")
        self.assertEqual([part["title"] for part in doc["templates"]], ["dublin-core", "team"])
        self.assertEqual([field["key"] for field in doc["templates"][1]["missing"]],
                         ["acme:reviewed", "qudt:hasUnit"])
        self.assertEqual(sum(len(part["missing"]) for part in doc["templates"]),
                         len(doc["template"]["missing"]))

    def test_list_says_when_no_template_lacks_anything(self):
        path = self.copy("sample.txt")
        self.run_cli("set", path, "title=A title", "creator=Me")
        first = self.team_file(["dc:title"])
        second = os.path.join(self.dir, "second.template")
        with open(second, "w", encoding="utf-8", newline="") as handle:
            handle.write("@title Second one\ndc:creator\n")
        code, out, _ = self.run_cli("list", path, "--no-default", "--template", first,
                                    "--template", second)
        self.assertEqual(out.splitlines()[-1],
                         "Every field of templates team, Second one is set.")
        code, _, err = self.run_cli("list", path, "--no-default", "--template")
        self.assertEqual((code, err), (2, "metacrud: no template to use\n"))

    def test_apply_writes_the_suggestions_of_every_template(self):
        path = self.copy("sample.csv")
        lab = os.path.join(self.dir, "lab.template")
        with open(lab, "w", encoding="utf-8", newline="") as handle:
            handle.write("dc:publisher = Acme Laboratories\ndc:language = en\n")
        code, out, err = self.run_cli("apply", path, "--template", self.team_file(),
                                      "--template", lab)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[:2], ["dc:publisher = Acme Laboratories",
                                                "dc:language = en"])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:publisher"), ["Acme Laboratories"])
        self.assertEqual(md.get("acme:reviewed"), ["no"])
        other = self.copy("sample.txt")
        code, out, _ = self.run_cli("apply", other, "--template", lab, "--no-default")
        self.assertEqual(out.splitlines(), ["dc:publisher = Acme Laboratories",
                                            "dc:language = en"])

    def test_known_keys_are_grouped_by_vocabulary_never_by_template(self):
        both = metacrud.load_templates([self.team_file()])
        choices = metacrud.known_keys(both)
        groups = {choice.key: choice.group for choice in choices}
        self.assertEqual(groups["dc:title"], metacrud.load_vocabulary("dc").title)
        self.assertEqual(groups["acme:reviewed"], "Your own keys")
        self.assertEqual([group for group in groups.values() if "emplate" in group], [])
        # What the templates expect is still offered first.
        self.assertEqual([choice.key for choice in choices][:len(both.fields)],
                         [field.label() for field in both.fields])


DUBLIN_CORE_SAMPLE = """
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dcam: <http://purl.org/dc/dcam/> .
@prefix dcterms: <http://purl.org/dc/terms/> .

dcterms:created a rdf:Property ;
    rdfs:label "Erstellt"@de, "Date Created"@en ;
    rdfs:comment "Date of creation\\n    of the resource."@en ;
    rdfs:range rdfs:Literal ;
    rdfs:subPropertyOf dcterms:date .
dcterms:license a rdf:Property ;
    rdfs:label "License"@en ;
    rdfs:comment "A legal document giving official permission."@en ;
    dcam:rangeIncludes dcterms:LicenseDocument .
dcterms:subject a rdf:Property ;
    rdfs:label "Subject"@en ;
    rdfs:comment "A topic of the resource."@en .
dcterms:title a rdf:Property ;
    rdfs:label "Title"@en ;
    rdfs:comment "A name given to the resource."@en ;
    rdfs:range rdfs:Literal .
dcterms:LicenseDocument a rdfs:Class ;
    rdfs:label "License Document"@en .
"""

QUDT_UNIT_SAMPLE = """
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix qudt: <http://qudt.org/schema/qudt/> .
@prefix unit: <http://qudt.org/vocab/unit/> .
@prefix quantitykind: <http://qudt.org/vocab/quantitykind/> .

<http://qudt.org/%s/vocab/unit> a owl:Ontology ;
    owl:versionIRI <http://qudt.org/%s/vocab/unit> .
unit:DEG_C a qudt:Unit, qudt:DerivedUnit ;
    rdfs:label "Degree Celsius", "Degree Celsius"@en, "Grad Celsius"@de ;
    qudt:symbol "°C" ;
    qudt:ucumCode "Cel" ;
    qudt:hasQuantityKind quantitykind:Temperature, quantitykind:BoilingPoint .
unit:NUM a qudt:Unit ;
    rdfs:label "Number"@en .
unit:OLD a qudt:Unit ;
    rdfs:label "Old unit"@en ;
    qudt:deprecated true .
"""

CSVW_SAMPLE = """
@prefix csvw: <http://www.w3.org/ns/csvw#> .
@prefix dc: <http://purl.org/dc/terms/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

csvw: a owl:Ontology ;
    dc:date "%s"^^xsd:date .
csvw:Column a rdfs:Class ;
    rdfs:label "Column"@en .
csvw:name a rdf:Property ;
    rdfs:label "name"@en ;
    rdfs:comment "An atomic property that gives a single canonical name."@en .
csvw:url a rdf:Property ;
    rdfs:label "url"@en ;
    rdfs:comment \"\"\"For a Table: the file the table is held in.

For a Transformation: the file the script is held in.\"\"\"@en .
"""

LICENSES = {
    "csvw": ("W3C Document License (2023)", "https://www.w3.org/copyright/document-license-2023/"),
    "dc": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "dcmitype": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "dcterms": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "quantitykind": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "unit": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
}


class VocabularyTests(Base):
    def test_every_bundled_vocabulary_records_its_source_and_license(self):
        self.assertEqual(metacrud.vocabulary_names(), sorted(LICENSES))
        for prefix in metacrud.vocabulary_names():
            with self.subTest(prefix=prefix):
                vocabulary = metacrud.load_vocabulary(prefix)
                self.assertEqual(vocabulary.prefix, prefix)
                self.assertEqual(vocabulary.namespace, KNOWN_PREFIXES[prefix])
                self.assertTrue(vocabulary.source.startswith("https://"))
                self.assertTrue(vocabulary.version)
                self.assertTrue(vocabulary.title)
                self.assertEqual((vocabulary.license, vocabulary.license_url), LICENSES[prefix])
                self.assertIn(vocabulary.license_url, vocabulary.attribution)
                names = [term.name for term in vocabulary.terms]
                self.assertEqual(names, sorted(names))
                self.assertEqual(len(names), len(set(names)))
                for term in vocabulary.terms:
                    self.assertTrue(term.name and term.label, term)
                    self.assertEqual(term.prefix, prefix)

    def test_attribution_names_the_publisher_and_the_version(self):
        self.assertIn("Copyright © 2011 DCMI", metacrud.load_vocabulary("dc").attribution)
        # Each notice begins by naming what it covers.
        for prefix, label in [("dc", "Dublin Core - Portions of this software"),
                              ("dcterms", "Dublin Core - Portions of this software"),
                              ("dcmitype", "Dublin Core - Portions of this software"),
                              ("csvw", "CSVW - Copyright © 2017 W3C®"),
                              ("quantitykind", "QUDT — Quantities, Units"),
                              ("unit", "QUDT — Quantities, Units")]:
            with self.subTest(prefix=prefix):
                self.assertTrue(metacrud.load_vocabulary(prefix).attribution.startswith(label))
        self.assertIn("\n\nUCUM - The UCUM code", metacrud.load_vocabulary("unit").attribution)
        for prefix in ("dcterms", "dcmitype"):
            self.assertEqual(metacrud.load_vocabulary("dc").attribution,
                             metacrud.load_vocabulary(prefix).attribution)
        for prefix in ("unit", "quantitykind"):
            with self.subTest(prefix=prefix):
                vocabulary = metacrud.load_vocabulary(prefix)
                self.assertIn("QUDT.org", vocabulary.attribution)
                self.assertIn("release " + vocabulary.version, vocabulary.attribution)
                self.assertIn("/%s/" % vocabulary.version, vocabulary.source)

    def test_csv_on_the_web_carries_the_notices_its_license_requires(self):
        vocabulary = metacrud.load_vocabulary("csvw")
        for required in (
                "https://www.w3.org/ns/csvw",
                "Copyright © 2017 W3C® (MIT, ERCIM, Keio, Beihang).",
                "Copyright © 2023 W3C®. This software or document includes material copied "
                "from or derived from CSVW Namespace Vocabulary Terms",
                "This document is merely a W3C-internal document."):
            with self.subTest(required=required):
                self.assertIn(required, vocabulary.attribution)
        self.assertEqual((vocabulary.version, vocabulary.source),
                         ("2017-06-06", "https://www.w3.org/ns/csvw.ttl"))

    def test_csv_on_the_web_properties_are_described(self):
        self.assertEqual(len(metacrud.load_vocabulary("csvw").terms), 62)
        for key in ("csvw:name", "csvw:datatype", "csvw:title", "csvw:propertyUrl"):
            with self.subTest(key=key):
                term = metacrud.find_term(key)
                self.assertEqual(term.key(), key)
                self.assertTrue(term.label and term.definition)
                self.assertEqual((term.value, term.symbol, term.quantity_kinds), ("", "", ()))
        self.assertEqual(metacrud.find_term("csvw:decimalChar").definition,
                         "A string whose value is used to represent a decimal point within "
                         "the number.")
        # Classes such as csvw:Column describe structure; they are not keys.
        self.assertIsNone(metacrud.find_term("csvw:Column"))

    def test_dublin_core_elements_match_the_default_template(self):
        elements = metacrud.load_vocabulary("dc")
        template_keys = [field.key for field in load_template().fields]
        self.assertEqual(sorted(term.key() for term in elements.terms), sorted(template_keys))
        for key in template_keys:
            with self.subTest(key=key):
                term = metacrud.find_term(key)
                self.assertEqual(term.key(), key)
                self.assertTrue(term.definition.endswith("."), term.definition)
                self.assertNotIn("\n", term.definition)

    def test_dublin_core_terms_say_what_value_they_expect(self):
        for key, value in [("dc:title", ""), ("dc:date", "date"), ("dcterms:created", "date"),
                           ("dcterms:modified", "date"), ("dcterms:date", "date"),
                           ("dcterms:title", "text"), ("dcterms:identifier", "text"),
                           ("dcterms:license", "resource"), ("dcterms:publisher", "resource"),
                           ("dcterms:subject", "")]:
            with self.subTest(key=key):
                self.assertEqual(metacrud.find_term(key).value, value)
        self.assertEqual(metacrud.find_term("dcterms:license").label, "License")
        # Classes such as dcterms:Agent describe values; they are not keys.
        self.assertIsNone(metacrud.find_term("dcterms:Agent"))
        self.assertEqual(len(metacrud.load_vocabulary("dcterms").terms), 55)

    def test_units_have_symbols_and_known_quantity_kinds(self):
        celsius = metacrud.find_term("unit:DEG_C")
        self.assertEqual((celsius.label, celsius.symbol), ("Degree Celsius", "°C"))
        self.assertIn("Temperature", celsius.quantity_kinds)
        speed = metacrud.find_term("unit:M-PER-SEC")
        self.assertEqual((speed.label, speed.symbol), ("Metre per Second", "m/s"))
        self.assertIn("Velocity", speed.quantity_kinds)
        self.assertEqual(metacrud.find_term("quantitykind:Velocity").symbol, "v")
        self.assertEqual(metacrud.find_term("quantitykind:Temperature").label, "Temperature")
        kinds = metacrud.load_vocabulary("quantitykind")
        units = metacrud.load_vocabulary("unit")
        self.assertGreater(len(units.terms), 2000)
        self.assertGreater(len(kinds.terms), 1000)
        for unit in units.terms:
            self.assertTrue(unit.quantity_kinds, unit.key())
            for kind in unit.quantity_kinds:
                self.assertIsNotNone(kinds.term(kind), "%s -> %s" % (unit.key(), kind))

    def test_units_carry_their_ucum_codes(self):
        for key, codes in [("unit:DEG_C", ("Cel",)), ("unit:M-PER-SEC", ("m.s-1",)),
                           ("unit:HectoPA", ("hPa",)), ("unit:NUM", ("{#}",))]:
            with self.subTest(key=key):
                self.assertEqual(metacrud.find_term(key).ucum_codes, codes)
        units = metacrud.load_vocabulary("unit").terms
        self.assertGreater(len([unit for unit in units if unit.ucum_codes]), 2000)
        # Not every unit has a code, and nothing but a unit has one.
        self.assertTrue([unit for unit in units if not unit.ucum_codes])
        for prefix in ("quantitykind", "dc", "csvw"):
            with self.subTest(prefix=prefix):
                self.assertEqual([term.key() for term in metacrud.load_vocabulary(prefix).terms
                                  if term.ucum_codes], [])
        path = os.path.join(ROOT, "metacrud", "vocabularies", "quantitykind.json")
        self.assertNotIn(b"ucum", rb(path).lower())

    def test_ucum_codes_carry_the_notices_their_license_requires(self):
        attribution = metacrud.load_vocabulary("unit").attribution
        for required in (
                "\n\nUCUM - The UCUM code of each unit is given exactly as QUDT gives it. UCUM "
                "Copyright 1999-2024 Regenstrief Institute, Inc. All rights reserved.",
                "Licensed under the UCUM License, Version 1.1; you may not "
                "use this file except in compliance with the License.",
                "You may obtain a copy of the License at https://unitsofmeasure.org/license.",
                "distributed on an “AS IS” BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND",
                '(The long form of the UCUM License is printed, as stored, by running '
                '"metacrud terms --ucum-license".)'):
            with self.subTest(required=required):
                self.assertIn(required, attribution)
        self.assertNotIn("UCUM", metacrud.load_vocabulary("quantitykind").attribution)

    def test_an_index_with_the_older_spelling_of_license_is_still_read(self):
        document = {"prefix": "old", "namespace": "http://example.org/old/", "title": "Old",
                    "licence": "CC BY 4.0", "licence_url": "http://example.org/by",
                    "other_licences": [{"covers": "codes", "licence": "Codes License",
                                        "licence_url": "http://example.org/codes"}],
                    "terms": []}
        vocabulary = metacrud.Vocabulary(document)
        self.assertEqual((vocabulary.license, vocabulary.license_url),
                         ("CC BY 4.0", "http://example.org/by"))
        self.assertEqual(vocabulary.other_licenses, [metacrud.PartLicense(
            "codes", "Codes License", "http://example.org/codes")])

    def test_ucum_license_is_named_wherever_licenses_are_shown(self):
        ucum = metacrud.PartLicense("UCUM codes", "UCUM License 1.1", "https://unitsofmeasure.org/license")
        for prefix in metacrud.vocabulary_names():
            with self.subTest(prefix=prefix):
                self.assertEqual(metacrud.load_vocabulary(prefix).other_licenses,
                                 [ucum] if prefix == "unit" else [])
        code, out, _ = self.run_cli("terms")
        line = [l for l in out.splitlines() if l.startswith("unit ")][0]
        self.assertTrue(line.endswith("terms  CC BY 4.0; UCUM codes: UCUM License 1.1"), line)
        code, out, _ = self.run_cli("help", "licenses")
        self.assertIn("License: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)\n\n"
                      "License of the UCUM codes: UCUM License 1.1\n"
                      "(https://unitsofmeasure.org/license)\n", out)
        self.assertIn('running "metacrud terms --ucum-license".)\n', out)
        self.assertEqual(out.count("UCUM License, Version 1.1"), 1)
        code, out, _ = self.run_cli("terms", "unit", "--json")
        self.assertEqual(json.loads(out)["other_licenses"], [
            {"covers": "UCUM codes", "license": "UCUM License 1.1",
             "license_url": "https://unitsofmeasure.org/license"}])
        code, out, _ = self.run_cli("terms", "--json")
        self.assertEqual([v["other_licenses"] for v in json.loads(out)["vocabularies"]
                          if v["prefix"] != "unit"], [[], [], [], [], []])

    def test_license_topic_holds_every_notice_word_for_word(self):
        plain = " ".join(metacrud.help_text("licenses").split())
        source = " ".join(metacrud.help_text("licenses", markdown=True).split())
        for prefix in ("csvw", "dc", "dcmitype", "dcterms", "quantitykind", "unit"):
            vocabulary = metacrud.load_vocabulary(prefix)
            with self.subTest(prefix=prefix):
                for text in (vocabulary.title, vocabulary.version, vocabulary.source,
                             vocabulary.license, vocabulary.license_url,
                             " ".join(vocabulary.attribution.split())):
                    self.assertIn(text, plain)
                    self.assertIn(text, source)
        for line in metacrud.help_text("licenses").splitlines():
            if " " in line:
                self.assertLessEqual(len(line), 78, line)

    def test_license_topic_is_of_the_bundled_vocabularies_whatever_is_configured(self):
        folder = os.path.join(self.dir, "vocabularies", "dc")
        os.makedirs(folder)
        with open(os.path.join(folder, "dc.vocabulary"), "w", encoding="utf-8") as handle:
            handle.write("title\n")
        conf = os.path.join(self.dir, "metacrud.conf")
        with open(conf, "w", encoding="utf-8") as handle:
            handle.write("[vocabularies]\nlibrary = %s\n" % os.path.join(self.dir, "vocabularies"))
        before = metacrud.help_text("licenses")
        with mock.patch.dict(os.environ, {"METACRUD_CONFIG": conf}):
            self.assertEqual(metacrud.help_text("licenses"), before)
        self.assertIn("Copyright © 2011 DCMI", " ".join(before.split()))

    def test_full_ucum_license_is_bundled(self):
        text = metacrud.ucum_license_text()
        self.assertTrue(text.startswith("# UCUM Copyright Notice and License\n\n"
                                        "Version 1.1, June 2024\n"))
        for section in ("Section 1. Definitions.", "Section 2. License Grant.",
                        "Section 3. License Conditions.", "Section 7. Disclaimer of Warranty.",
                        "Section 12. Interpretation.", "END OF TERMS AND CONDITIONS",
                        "APPENDIX: How to apply the UCUM License to your work."):
            with self.subTest(section=section):
                self.assertIn(section, text)
        code, out, err = self.run_cli("terms", "--ucum-license")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, text)

    def test_lookups_that_find_nothing(self):
        for key in ("dc:nosuchterm", "unit:NoSuchUnit", "schema:name", "acme:code", "title", ""):
            with self.subTest(key=key):
                self.assertIsNone(metacrud.find_term(key))
        self.assertIsNone(metacrud.load_vocabulary("dc").term("nosuchterm"))
        with self.assertRaises(MetacrudError) as caught:
            metacrud.load_vocabulary("schema")
        self.assertIn("not bundled", str(caught.exception))
        self.assertIn(KNOWN_PREFIXES["schema"], str(caught.exception))
        with self.assertRaises(MetacrudError) as caught:
            metacrud.load_vocabulary("acme")
        self.assertIn("csvw, dc, dcmitype, dcterms, quantitykind, unit", str(caught.exception))
        self.assertEqual(metacrud.load_vocabulary("dc:").prefix, "dc")

    def test_terms_command_lists_the_vocabularies(self):
        code, out, err = self.run_cli("terms")
        self.assertEqual((code, err), (0, ""))
        for prefix in metacrud.vocabulary_names():
            with self.subTest(prefix=prefix):
                vocabulary = metacrud.load_vocabulary(prefix)
                line = [l for l in out.splitlines() if l.split(" ")[0] == prefix][0]
                self.assertIn(vocabulary.version, line)
                self.assertIn("%d terms" % len(vocabulary.terms), line)
                self.assertIn(vocabulary.license, line)
        # One line for each and nothing else: the notices are a help topic.
        self.assertEqual(len(out.splitlines()), len(metacrud.vocabulary_names()))
        code, out, _ = self.run_cli("terms", "--json")
        doc = json.loads(out)
        self.assertEqual([v["prefix"] for v in doc["vocabularies"]], metacrud.vocabulary_names())
        self.assertEqual({v["prefix"]: v["term_count"] for v in doc["vocabularies"]}["dc"], 15)

    def test_terms_command_lists_one_vocabulary(self):
        for prefix in metacrud.vocabulary_names():
            with self.subTest(prefix=prefix):
                vocabulary = metacrud.load_vocabulary(prefix)
                code, out, err = self.run_cli("terms", prefix)
                self.assertEqual((code, err), (0, ""))
                # The terms and nothing else.
                listed = [l.split(" ")[0] for l in out.splitlines()]
                self.assertEqual(listed, [term.key() for term in vocabulary.terms])
        code, out, _ = self.run_cli("terms", "dc")
        self.assertIn("dc:title        Title: A name given to the resource.\n", out)
        self.assertIn("dc:date         Date: A point or period of time associated with an "
                      "event in the lifecycle of the resource. (date)\n", out)
        code, out, _ = self.run_cli("terms", "unit")
        self.assertIn("Metre per Second [m/s], UCUM m.s-1 (", out)
        code, out, _ = self.run_cli("terms", "csvw")
        self.assertIn("decimal character: A string whose value is used to represent a decimal "
                      "point within the number.\n", out)

    def test_terms_command_json_matches_the_api(self):
        code, out, _ = self.run_cli("terms", "unit", "--json")
        self.assertEqual(code, 0)
        doc = json.loads(out)
        units = metacrud.load_vocabulary("unit")
        self.assertEqual(doc["term_count"], len(units.terms))
        self.assertEqual((doc["version"], doc["source"], doc["license"]),
                         (units.version, units.source, units.license))
        celsius = [t for t in doc["terms"] if t["key"] == "unit:DEG_C"][0]
        self.assertEqual(celsius, {
            "key": "unit:DEG_C", "label": "Degree Celsius", "definition": None, "value": None,
            "symbol": "°C",
            "quantity_kinds": list(metacrud.find_term("unit:DEG_C").quantity_kinds),
            "ucum_codes": ["Cel"]})
        code, out, _ = self.run_cli("terms", "dcterms", "--json")
        created = [t for t in json.loads(out)["terms"] if t["key"] == "dcterms:created"][0]
        self.assertEqual((created["label"], created["value"]), ("Date Created", "date"))

    def test_terms_command_searches_names_labels_symbols_and_codes(self):
        for argv, first in [(["unit", "hPa"], "unit:HectoPA "),
                            (["unit", "m/s"], "unit:M-PER-SEC "),
                            (["unit", "°C"], "unit:DEG_C "),
                            (["unit", "Cel"], "unit:DEG_C "),
                            (["unit", "deg_c"], "unit:DEG_C "),
                            (["unit", "unit:DEG_C"], "unit:DEG_C "),
                            (["unit", "celsius"], "unit:DEG_C "),
                            (["quantitykind", "atmosphericpress"],
                             "quantitykind:AtmosphericPressure "),
                            (["dcmitype", "data"], "dcmitype:Dataset "),
                            (["dc", "creat"], "dc:creator ")]:
            with self.subTest(argv=argv):
                code, out, err = self.run_cli("terms", *argv)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith(first), out[:80])
                self.assertNotIn("License", out)

    def test_terms_command_shows_the_units_of_a_quantity_kind(self):
        code, out, err = self.run_cli("terms", "unit", "--kind", "Temperature")
        self.assertEqual((code, err), (0, ""))
        keys = [line.split()[0] for line in out.splitlines()]
        self.assertIn("unit:DEG_C", keys)
        self.assertIn("unit:K", keys)
        self.assertNotIn("unit:M", keys)
        self.assertEqual(keys, [unit.key() for unit in metacrud.load_vocabulary("unit").terms
                                if "Temperature" in unit.quantity_kinds])
        code, out, _ = self.run_cli("terms", "unit", "fahr", "--kind", "quantitykind:Temperature")
        self.assertEqual([line.split()[0] for line in out.splitlines()], ["unit:DEG_F"])
        code, out, _ = self.run_cli("terms", "unit", "fahr", "--kind", "Temperature", "--json")
        self.assertEqual([term["key"] for term in json.loads(out)["terms"]], ["unit:DEG_F"])

    def test_terms_command_says_when_a_search_finds_nothing(self):
        code, out, err = self.run_cli("terms", "unit", "no-such-unit-anywhere")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("nothing in unit matches", err)
        code, out, err = self.run_cli("terms", "unit", "--kind", "Temprature")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("did you mean Temperature?", err)
        for argv in (["dc", "--kind", "Temperature"], ["--kind", "Temperature"]):
            with self.subTest(argv=argv):
                code, out, err = self.run_cli("terms", *argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("metacrud terms unit --kind Temperature", err)

    def test_document_types_are_bundled_as_values(self):
        vocabulary = metacrud.load_vocabulary("dcmitype")
        self.assertEqual(len(vocabulary.terms), 12)
        term = metacrud.find_term("dcmitype:Dataset")
        self.assertEqual((term.label, term.definition),
                         ("Dataset", "Data encoded in a defined structure."))
        # They are values of dc:type, not keys to offer.
        self.assertNotIn("dcmitype:Dataset", [choice.key for choice in metacrud.known_keys()])
        md = Metadata()
        md.set("dc:type", ["dcmitype:Dataset"])
        self.assertEqual(md.prefixes["dcmitype"], "http://purl.org/dc/dcmitype/")

    def test_terms_command_refuses_what_is_not_bundled(self):
        code, out, err = self.run_cli("terms", "schema")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("not bundled", err)
        self.assertIn("https://schema.org/", err)
        code, _, err = self.run_cli("terms", "acme")
        self.assertEqual(code, 2)
        self.assertIn("no vocabulary 'acme'", err)

    def test_single_file_build_carries_the_license_and_the_notice(self):
        target = build.build(os.path.join(self.dir, "out", "metacrud.pyz"))
        with zipfile.ZipFile(target) as archive:
            for name in ("LICENSE", "NOTICE"):
                with self.subTest(name=name):
                    self.assertEqual(archive.read(name), rb(os.path.join(ROOT, name)))

    def test_single_file_build_leaves_out_what_an_editor_left(self):
        source = os.path.join(self.dir, "source")
        shutil.copytree(os.path.join(ROOT, "metacrud"), os.path.join(source, "metacrud"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("LICENSE", "NOTICE"):
            shutil.copy(os.path.join(ROOT, name), os.path.join(source, name))
        leave_strays(os.path.join(source, "metacrud"))
        target = build.build(os.path.join(self.dir, "out", "metacrud.pyz"), source)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
        self.assertIn("metacrud/help/guide.md", names)
        self.assertEqual(strays_among(names), [])

    def test_the_committed_single_file_build_holds_no_stray_file(self):
        with zipfile.ZipFile(os.path.join(ROOT, "dist", "metacrud.pyz")) as archive:
            self.assertEqual(strays_among(archive.namelist()), [])

    def test_single_file_build_carries_the_vocabularies(self):
        target = build.build(os.path.join(self.dir, "out", "metacrud.pyz"))
        for argv, expected in ((["terms", "dc"], "dc:title"), (["terms", "unit"], "unit:DEG_C"),
                               (["terms", "--ucum-license"], "UCUM Copyright Notice and License"),
                               (["help", "syntax"], "THE METACRUD GUIDE\n==================\n"),
                               (["help", "syntax", "--markdown"], "# The metacrud guide\n"),
                               (["help", "template"], "dc:title"),
                               (["completion", "zsh"], "#compdef metacrud"),
                               (["complete", "--", "set", "f.csv", "dcterms:lic"],
                                "dcterms:license=\n")):
            with self.subTest(argv=argv):
                # Read as text: on Windows a program's lines end as Windows ends them.
                result = subprocess.run([sys.executable, target] + argv, cwd=self.dir,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        universal_newlines=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_generator_reads_dublin_core(self):
        generator = importlib.import_module("tools.build_vocabularies")
        rdflib = importlib.import_module("rdflib")
        graph = rdflib.Graph()
        graph.parse(data=DUBLIN_CORE_SAMPLE, format="turtle")
        document = generator.build_document(generator.source_for("dcterms"), graph)
        self.assertEqual(document["terms"], [
            {"name": "created", "label": "Date Created",
             "definition": "Date of creation of the resource.", "value": "date"},
            {"name": "license", "label": "License",
             "definition": "A legal document giving official permission.", "value": "resource"},
            {"name": "subject", "label": "Subject", "definition": "A topic of the resource."},
            {"name": "title", "label": "Title", "definition": "A name given to the resource.",
             "value": "text"},
        ])
        bundled = metacrud.load_vocabulary("dcterms")
        self.assertEqual(
            {key: document[key] for key in document if key != "terms"},
            {"prefix": "dcterms", "namespace": bundled.namespace, "title": bundled.title,
             "version": bundled.version, "source": bundled.source, "license": bundled.license,
             "license_url": bundled.license_url, "attribution": bundled.attribution})
        rendered = generator.render(document)
        self.assertEqual(json.loads(rendered), document)
        self.assertEqual(len(rendered.splitlines()), len(document) + 3 + len(document["terms"]))

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_generator_trims_qudt_and_checks_the_release(self):
        generator = importlib.import_module("tools.build_vocabularies")
        rdflib = importlib.import_module("rdflib")
        source = generator.source_for("unit")
        graph = rdflib.Graph()
        graph.parse(data=QUDT_UNIT_SAMPLE % (source.version, source.version), format="turtle")
        document = generator.build_document(source, graph)
        self.assertEqual(document["terms"], [
            {"name": "DEG_C", "label": "Degree Celsius", "symbol": "°C",
             "quantity_kinds": ["BoilingPoint", "Temperature"], "ucum_codes": ["Cel"]},
            {"name": "NUM", "label": "Number"},
        ])
        self.assertEqual(document["attribution"], metacrud.load_vocabulary("unit").attribution)
        # Quantity kinds are read the same way but never carry UCUM codes.
        kind_terms = generator.qudt_terms(graph, source, generator.QUDT.Unit)
        self.assertEqual([term for term in kind_terms if "ucum_codes" in term], [])
        kinds = {"prefix": "quantitykind", "terms": [{"name": "Temperature", "label": "T"}]}
        with self.assertRaises(SystemExit) as caught:
            generator.check_quantity_kinds({"unit": document, "quantitykind": kinds})
        self.assertIn("unit:DEG_C", str(caught.exception))
        self.assertIn("BoilingPoint", str(caught.exception))
        kinds["terms"].append({"name": "BoilingPoint", "label": "B"})
        generator.check_quantity_kinds({"unit": document, "quantitykind": kinds})
        other_release = rdflib.Graph()
        other_release.parse(data=QUDT_UNIT_SAMPLE % ("0.0.1", "0.0.1"), format="turtle")
        with self.assertRaises(SystemExit) as caught:
            generator.build_document(source, other_release)
        self.assertIn("expected QUDT release " + source.version, str(caught.exception))

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_generator_keeps_csv_on_the_web_wording_and_checks_the_date(self):
        generator = importlib.import_module("tools.build_vocabularies")
        rdflib = importlib.import_module("rdflib")
        source = generator.source_for("csvw")
        graph = rdflib.Graph()
        graph.parse(data=CSVW_SAMPLE % source.version, format="turtle")
        document = generator.build_document(source, graph)
        self.assertEqual(document["terms"], [
            {"name": "name", "label": "name",
             "definition": "An atomic property that gives a single canonical name."},
            {"name": "url", "label": "url",
             "definition": "For a Table: the file the table is held in. "
                           "For a Transformation: the file the script is held in."},
        ])
        self.assertEqual(document["attribution"], metacrud.load_vocabulary("csvw").attribution)
        other_date = rdflib.Graph()
        other_date.parse(data=CSVW_SAMPLE % "2001-01-01", format="turtle")
        with self.assertRaises(SystemExit) as caught:
            generator.build_document(source, other_date)
        self.assertIn("dated " + source.version, str(caught.exception))
        self.assertIn("2001-01-01", str(caught.exception))


WEATHER_TTL = """\
@prefix wx: <http://example.org/weather/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .

<http://example.org/weather/> a owl:Ontology ; rdfs:label "Weather terms" .
wx:station a rdf:Property ; rdfs:label "Station"@de, "station"@en ;
    rdfs:comment "The station that  made the measurements." .
wx:sensorType a owl:ObjectProperty ; rdfs:range wx:SensorType .
wx:secret a rdf:Property .
wx:SensorType a rdfs:Class .
wx:Instrument a rdfs:Class .
wx:SensorType rdfs:subClassOf wx:Instrument .
wx:Anemometer a wx:SensorType ; rdfs:label "Anemometer" .
wx:Barometer a wx:SensorType .
wx:Phenomenon a skos:Concept .
wx:Precipitation a skos:Concept ; skos:broader wx:Phenomenon .
wx:Rain a skos:Concept ; skos:broader wx:Precipitation .
wx:Phenomenon skos:narrower wx:Fog .
wx:Fog a skos:Concept .
"""

WEATHER_JSONLD = {
    "@context": {
        "wx": "http://example.org/weather/",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
        "id": "@id", "type": "@type",
        "label": {"@id": "rdfs:label", "@container": "@language"},
        "range": {"@id": "rdfs:range", "@type": "@id"},
    },
    "@graph": [
        {"id": "wx:station", "type": "rdf:Property",
         "label": {"en": "station", "de": "Station"},
         "rdfs:comment": {"@value": "The station.", "@language": "en"}},
        {"id": "wx:sensorType", "type": "rdf:Property", "range": "wx:SensorType"},
        {"id": "wx:Anemometer", "type": ["wx:SensorType"], "rdfs:label": "Anemometer"},
    ],
}

TURTLE_SYNTAX = """\
@prefix ex: <http://example.org/> .
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
@base <http://example.org/base/> .
# a comment
ex:a a ex:Kind ; ex:p "plain", 'single'@en-GB, \"\"\"long
"quoted" text\\twith a tab\"\"\"^^xsd:string ; .
ex:a ex:n 5, -2.5, 1e3, true ; ex:ref <rel>, <http://a/b#c> .
ex:with.dot ex:list ( 1 "two" ex:three ) ; ex:blank [ ex:p "x" ; ex:deep [ a ex:T ] ] .
[] ex:p "anon" .
_:b1 ex:p "typed"^^ex:dt .
ex:end\\-x ex:p ex:q.
"""


def comparable(node):
    """A node of one of this project's triples in a form that can be compared with rdflib's."""
    if isinstance(node, rdfterms.Literal):
        return ("literal", node.text, node.language, node.datatype)
    return "blank" if node.startswith("_:") else node


def rdflib_comparable(node):
    import rdflib
    if isinstance(node, rdflib.Literal):
        return ("literal", str(node), node.language or "", str(node.datatype or ""))
    return "blank" if isinstance(node, rdflib.BNode) else str(node)


def rdflib_triples(text, form):
    """What rdflib reads from a text, each statement in the comparable form, sorted."""
    import rdflib
    graph = rdflib.Graph()
    with warnings.catch_warnings():
        # rdflib's JSON-LD reader warns about a class of its own that it still uses.
        warnings.simplefilter("ignore", DeprecationWarning)
        graph.parse(data=text, format=form)
    return sorted(repr((rdflib_comparable(s), str(p), rdflib_comparable(o)))
                  for s, p, o in graph)


class RdfReaderTests(unittest.TestCase):
    """The Turtle and JSON-LD readers that local vocabularies are read with."""

    def triples(self, document):
        return sorted(repr((comparable(s), p, comparable(o))) for s, p, o in document.triples)

    def test_turtle_statements(self):
        document = read_turtle('@prefix ex: <http://example.org/> .\n'
                               'ex:a a ex:Kind ; ex:label "A"@en , "plain" ; ex:n 5 .\n',
                               "t.ttl")
        ex = "http://example.org/"
        self.assertEqual(list(document.triples), [
            (ex + "a", rdfterms.TYPE, ex + "Kind"),
            (ex + "a", ex + "label", rdfterms.Literal("A", language="en")),
            (ex + "a", ex + "label", rdfterms.Literal("plain")),
            (ex + "a", ex + "n", rdfterms.Literal("5", datatype=rdfterms.XSD + "integer")),
        ])
        self.assertEqual(document.prefixes, (("ex", ex),))
        self.assertEqual(document.namespace("ex"), ex)
        self.assertEqual(document.namespace("other"), "")

    def test_turtle_errors_name_the_file_and_the_line(self):
        for text, message in [
                ('@prefix ex: <http://e/> .\nex:a ex:p "x"\nex:b ex:p "y" .\n',
                 "t.ttl:3: expected '.', found 'ex:b'"),
                ("ex:a ex:p ex:b .\n", "t.ttl:1: prefix 'ex' is not declared"),
                ("@prefix ex: <http://e/> .\n\nex:a ex:p {\n", "t.ttl:3: unexpected '{'"),
                ('@prefix ex: <http://e/> .\nex:a ex:p "x\\q" .\n', "t.ttl:2: bad escape '\\\\q'"),
                ("@prefix ex: <http://e/> .\nex:a ex:p", "t.ttl:2: expected a value, "
                                                         "found end of file"),
                ("@prefix ex <http://e/> .\n", "t.ttl:1: expected a prefix such as 'ex:', "
                                               "found 'ex'")]:
            with self.subTest(message=message):
                with self.assertRaises(MetacrudError) as caught:
                    read_turtle(text, "t.ttl")
                self.assertEqual(str(caught.exception), message)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_turtle_reader_agrees_with_rdflib(self):
        for name, text in (("syntax", TURTLE_SYNTAX), ("weather", WEATHER_TTL)):
            with self.subTest(text=name):
                theirs = rdflib_triples(text, "turtle")
                # rdflib rewrites 1e3 as 1000.0; the number is the same.
                ours = [line.replace("'1e3'", "'1000.0'")
                        for line in self.triples(read_turtle(text, "t.ttl"))]
                self.assertEqual(sorted(ours), theirs)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_the_example_vocabulary_reads_as_rdflib_reads_it(self):
        text = dict(metacrud.example_files())["vocabularies/weather/weather.ttl"]
        self.assertEqual(self.triples(read_turtle(text, "weather.ttl")),
                         rdflib_triples(text, "turtle"))

    def test_jsonld_statements(self):
        document = read_jsonld(json.dumps(WEATHER_JSONLD), "w.jsonld")
        wx, rdfs = "http://example.org/weather/", rdfterms.RDFS
        self.assertIn((wx + "station", rdfterms.TYPE, rdfterms.RDF + "Property"),
                      document.triples)
        self.assertIn((wx + "station", rdfs + "label",
                       rdfterms.Literal("Station", language="de")), document.triples)
        self.assertIn((wx + "station", rdfs + "comment",
                       rdfterms.Literal("The station.", language="en")), document.triples)
        self.assertIn((wx + "sensorType", rdfs + "range", wx + "SensorType"), document.triples)
        self.assertIn((wx + "Anemometer", rdfterms.TYPE, wx + "SensorType"), document.triples)
        self.assertEqual(document.namespace("wx"), wx)

    @unittest.skipUnless(have("rdflib"), "rdflib not installed")
    def test_jsonld_reader_agrees_with_rdflib(self):
        more = dict(WEATHER_JSONLD)
        more["@context"] = dict(more["@context"], **{
            "@vocab": "http://example.org/v/", "xsd": rdfterms.XSD,
            "n": {"@id": "wx:n", "@type": "xsd:integer"},
            "items": {"@id": "wx:items", "@container": "@list"}})
        more["@graph"] = more["@graph"] + [
            {"id": "wx:more", "n": "5", "plain": "text", "items": ["a", 2],
             "wx:nested": {"type": "Thing", "wx:flag": True}, "wx:f": 1.5,
             "wx:set": {"@set": ["p", "q"]}}]
        text = json.dumps(more)
        self.assertEqual(self.triples(read_jsonld(text, "w.jsonld")),
                         rdflib_triples(text, "json-ld"))

    def test_jsonld_fetches_nothing_and_says_what_it_cannot_read(self):
        for data, message in [
                ({"@context": "https://example.org/context.jsonld", "@id": "x"},
                 "w.jsonld: context https://example.org/context.jsonld is an address, "
                 "and nothing is fetched"),
                ({"@context": {"ex": "http://e/"}, "@id": "ex:a",
                  "@reverse": {"ex:p": {"@id": "ex:b"}}}, "w.jsonld: @reverse is not read")]:
            with self.subTest(message=message):
                with self.assertRaises(MetacrudError) as caught:
                    read_jsonld(json.dumps(data), "w.jsonld")
                self.assertEqual(str(caught.exception), message)
        with self.assertRaises(MetacrudError) as caught:
            read_jsonld("{not json", "w.jsonld")
        self.assertTrue(str(caught.exception).startswith("w.jsonld: not JSON: "))


class LocalVocabularyTests(Base):
    """Vocabularies kept in folders: the four file formats, vocabulary.conf, and their use."""

    def write(self, *parts, text=""):
        path = os.path.join(self.dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return path

    def config(self, *folders):
        """A configuration whose vocabulary folders are these of the test folder."""
        return metacrud.Config(vocabulary_folders=tuple(
            os.path.join(self.dir, folder) for folder in folders or ("vocabularies",)))

    def weather(self, settings=None, folder="wx"):
        """The weather vocabulary in Turtle, with a vocabulary.conf when settings are given."""
        path = self.write("vocabularies", folder, "weather.ttl", text=WEATHER_TTL)
        if settings is not None:
            self.write("vocabularies", folder, "vocabulary.conf", text=settings)
        return path

    def loaded(self, prefix="wx"):
        return metacrud.load_vocabulary(prefix, self.config())

    def names(self, terms):
        return [term.name for term in terms]

    def in_force(self):
        """Have the commands read a configuration that lists the test's vocabulary folder."""
        named = self.write("metacrud.conf", text="[vocabularies]\nlibrary = vocabularies\n"
                                                 "[templates]\nlibrary = templates\n")
        patch = mock.patch.dict(os.environ, {"METACRUD_CONFIG": named})
        patch.start()
        self.addCleanup(patch.stop)

    # -- what is offered ------------------------------------------------------
    def test_without_settings_keys_and_values_are_worked_out(self):
        path = self.weather()
        vocabulary = self.loaded()
        self.assertEqual((vocabulary.prefix, vocabulary.namespace, vocabulary.title,
                          vocabulary.path),
                         ("wx", "http://example.org/weather/", "Weather terms", path))
        self.assertEqual(self.names(vocabulary.keys()), ["secret", "sensorType", "station"])
        self.assertEqual(vocabulary.value_keys(), ["wx:sensorType"])
        self.assertEqual(self.names(vocabulary.values_of("wx:sensorType")),
                         ["Anemometer", "Barometer"])
        self.assertEqual(self.names(vocabulary.values_of("dc:subject")), [])
        # Every term of the vocabulary is listed, offered or not.
        self.assertIn("Rain", self.names(vocabulary.terms))
        station = vocabulary.term("station")
        self.assertEqual((station.label, station.definition),
                         ("station", "The station that made the measurements."))
        self.assertEqual(vocabulary.term("Barometer").label, "Barometer")

    def test_settings_replace_what_was_worked_out(self):
        self.weather("[vocabulary]\nprefix = wx\ntitle = Weather team\n"
                     "[keys]\nterms =\n    station\n    wx:sensorType\n"
                     "[values of wx:sensorType]\ntype = wx:Instrument\nexcept = Barometer\n"
                     "[values of subject]\nunder = wx:Phenomenon\nexcept = Precipitation\n",
                     folder="weather")
        vocabulary = self.loaded()
        self.assertEqual(vocabulary.title, "Weather team")
        self.assertEqual(self.names(vocabulary.keys()), ["sensorType", "station"])
        self.assertEqual(self.names(vocabulary.values_of("wx:sensorType")), ["Anemometer"])
        self.assertEqual(self.names(vocabulary.values_of("dc:subject")), ["Fog", "Rain"])
        # Only what is named is there at all.
        self.assertEqual(self.names(vocabulary.terms),
                         ["Anemometer", "Fog", "Rain", "sensorType", "station"])
        self.assertFalse(vocabulary.is_key("secret"))

    def test_settings_that_choose_only_values_offer_no_keys(self):
        self.weather("[values of dc:subject]\nterms =\n    Rain\n    Fog\n")
        vocabulary = self.loaded()
        self.assertEqual(self.names(vocabulary.keys()), [])
        self.assertEqual(self.names(vocabulary.values_of("dc:subject")), ["Fog", "Rain"])

    def test_keys_with_only_except_are_the_properties_but_those(self):
        self.weather("[keys]\nexcept = secret\n")
        self.assertEqual(self.names(self.loaded().keys()), ["sensorType", "station"])

    def test_settings_without_a_choice_keep_what_is_worked_out(self):
        self.weather("[vocabulary]\ntitle = Renamed\n")
        vocabulary = self.loaded()
        self.assertEqual(vocabulary.title, "Renamed")
        self.assertEqual(self.names(vocabulary.keys()), ["secret", "sensorType", "station"])

    def test_settings_errors_name_the_file(self):
        conf = os.path.join(self.dir, "vocabularies", "wx", "vocabulary.conf")
        for settings, message in [
                ("[keys]\nterms = nosuch\n", "%s: [keys]: no term nosuch in weather.ttl"),
                ("[keys]\nonly = station\n", "%s: unknown setting 'only' in [keys]"),
                ("[key]\nterms = station\n", "%s: unknown section [key]"),
                ("[values of dc:subject]\nexcept = Rain\n",
                 "%s: [values of dc:subject] needs terms, type or under"),
                ("[values of dc:subject]\ntype = nope:Thing\n",
                 "%s: [values of dc:subject]: unknown prefix 'nope'"),
                ("[values of dc:subject]\nunder = wx:Nowhere\n",
                 "%s: [values of dc:subject]: no term wx:Nowhere in weather.ttl"),
                ("[vocabulary]\ncolor = red\n", "%s: unknown setting 'color' in [vocabulary]")]:
            with self.subTest(settings=settings):
                self.weather(settings)
                with self.assertRaises(MetacrudError) as caught:
                    self.loaded()
                self.assertEqual(str(caught.exception), message % conf)

    def test_a_changed_file_is_read_again(self):
        path = self.weather()
        self.assertIn("station", self.names(self.loaded().keys()))
        self.write("vocabularies", "wx", "weather.ttl",
                   text=WEATHER_TTL + "wx:added a rdf:Property .\n")
        self.assertIn("added", self.names(self.loaded().keys()))
        self.write("vocabularies", "wx", "vocabulary.conf", text="[keys]\nterms = added\n")
        self.assertEqual(self.names(self.loaded().keys()), ["added"])
        self.assertEqual(self.loaded().path, path)

    def test_prefix_is_the_folder_name_unless_the_settings_say(self):
        self.weather(folder="weather")
        with self.assertRaises(MetacrudError) as caught:
            self.loaded("weather")
        self.assertEqual(str(caught.exception),
                         "%s: no address for prefix 'weather'"
                         % os.path.join(self.dir, "vocabularies", "weather", "weather.ttl"))
        self.weather("[vocabulary]\nnamespace = http://example.org/weather/\n",
                     folder="weather")
        self.assertEqual(self.names(self.loaded("weather").keys()),
                         ["secret", "sensorType", "station"])
        self.weather("[vocabulary]\nprefix = wx\n", folder="weather")
        self.assertEqual(metacrud.vocabulary_names(self.config())[0], "wx")

    def test_a_folder_must_hold_one_vocabulary_file_or_name_it(self):
        self.weather()
        self.write("vocabularies", "wx", "other.ttl", text=WEATHER_TTL)
        with self.assertRaises(MetacrudError) as caught:
            self.loaded()
        self.assertEqual(str(caught.exception), "%s: several vocabulary files "
                         "(other.ttl, weather.ttl)" % os.path.join(self.dir, "vocabularies", "wx"))
        self.write("vocabularies", "wx", "vocabulary.conf",
                   text="[vocabulary]\nfile = weather.ttl\n")
        self.assertEqual(self.loaded().title, "Weather terms")
        # A folder with nothing to read is not a vocabulary.
        os.makedirs(os.path.join(self.dir, "vocabularies", "notes"))
        self.write("vocabularies", "notes", "readme.txt", text="notes\n")
        self.assertEqual([source.prefix for source in
                          metacrud.local_vocabularies(self.config())], ["wx"])

    # -- the other formats ----------------------------------------------------
    def test_jsonld_vocabulary(self):
        self.write("vocabularies", "wx", "weather.jsonld", text=json.dumps(WEATHER_JSONLD))
        vocabulary = self.loaded()
        self.assertEqual(self.names(vocabulary.keys()), ["sensorType", "station"])
        self.assertEqual(self.names(vocabulary.values_of("wx:sensorType")), ["Anemometer"])
        self.assertEqual(vocabulary.term("station").definition, "The station.")

    def test_hand_written_vocabulary(self):
        path = self.write("vocabularies", "lab", "lab.vocabulary", text=(
            "# The lab's own terms.\n"
            "@namespace http://example.org/lab/\n"
            "@title Lab terms\n\n"
            "key batch = The batch a sample belongs to\n"
            "key method\n"
            "value Titration = Measured by titration\n"
            "value Gravimetric\n"
            "values of lab:method = Titration, Gravimetric\n"
            "values of dc:type = Titration\n"))
        vocabulary = self.loaded("lab")
        self.assertEqual((vocabulary.title, vocabulary.namespace),
                         ("Lab terms", "http://example.org/lab/"))
        self.assertEqual(self.names(vocabulary.keys()), ["batch", "method"])
        self.assertEqual(vocabulary.term("batch").definition, "The batch a sample belongs to")
        self.assertEqual(self.names(vocabulary.values_of("lab:method")),
                         ["Gravimetric", "Titration"])
        self.assertEqual(self.names(vocabulary.values_of("dc:type")), ["Titration"])
        for line, message in [("value Titration\n", "%s:11: Titration is listed twice"),
                              ("values of lab:method = Nosuch\n",
                               "%s:11: Nosuch is not listed as a value"),
                              ("keys batch\n", "%s:11: expected @namespace, @title, key, "
                                               "value or values of")]:
            with self.subTest(line=line):
                with open(path, encoding="utf-8") as handle:
                    good = "".join(handle.readlines()[:10])
                self.write("vocabularies", "lab", "lab.vocabulary", text=good + line)
                with self.assertRaises(MetacrudError) as caught:
                    self.loaded("lab")
                self.assertEqual(str(caught.exception), message % path)

    def test_hand_written_vocabulary_takes_no_choosing(self):
        self.write("vocabularies", "lab", "lab.vocabulary",
                   text="@namespace http://example.org/lab/\nkey batch\n")
        conf = self.write("vocabularies", "lab", "vocabulary.conf",
                          text="[keys]\nterms = batch\n")
        with self.assertRaises(MetacrudError) as caught:
            self.loaded("lab")
        self.assertEqual(str(caught.exception), "%s: [keys] is for Turtle and JSON-LD; "
                         "lab.vocabulary says its own keys and values" % conf)

    def test_json_index_vocabulary(self):
        self.write("vocabularies", "lab", "lab.json", text=json.dumps({
            "namespace": "http://example.org/lab/", "title": "Lab terms",
            "terms": [{"name": "batch", "label": "Batch", "definition": "A batch."},
                      {"name": "Titration"}],
            "keys": ["batch"], "values": {"dc:type": ["Titration"]}}))
        vocabulary = self.loaded("lab")
        self.assertEqual(self.names(vocabulary.keys()), ["batch"])
        self.assertEqual(self.names(vocabulary.values_of("dc:type")), ["Titration"])
        self.assertEqual(vocabulary.term("Titration").label, "Titration")
        # An index that does not say: every term is a key.
        self.write("vocabularies", "lab", "lab.json", text=json.dumps({
            "namespace": "http://example.org/lab/", "terms": [{"name": "batch"}]}))
        self.assertEqual(self.names(self.loaded("lab").keys()), ["batch"])
        self.assertEqual(self.loaded("lab").title, "lab")
        self.write("vocabularies", "lab", "lab.json", text="[]")
        with self.assertRaises(MetacrudError) as caught:
            self.loaded("lab")
        self.assertIn("not a vocabulary index", str(caught.exception))

    def test_a_local_vocabulary_replaces_the_bundled_one_of_its_prefix(self):
        with open(os.path.join(ROOT, "metacrud", "vocabularies", "unit.json"),
                  encoding="utf-8") as handle:
            index = json.load(handle)
        index["terms"] = [term for term in index["terms"] if term["name"] in ("DEG_C", "K")]
        index["title"] = "Team units"
        self.write("vocabularies", "unit", "unit.json", text=json.dumps(index))
        config = self.config()
        self.assertEqual(metacrud.load_vocabulary("unit", config).title, "Team units")
        self.assertEqual(metacrud.vocabulary_names(config),
                         ["unit", "csvw", "dc", "dcmitype", "dcterms", "quantitykind"])
        # It takes the bundled one's place as the values of qudt:hasUnit.
        self.assertEqual([choice.value for choice in
                          metacrud.value_choices("qudt:hasUnit", config=config)],
                         ["unit:DEG_C", "unit:K"])
        self.assertIsNone(metacrud.find_term("unit:M", config))
        self.assertIsNotNone(metacrud.find_term("unit:M", metacrud.Config()))

    def test_the_first_folder_wins_and_the_other_is_reported(self):
        self.weather()
        self.write("more", "wx", "wx.vocabulary",
                   text="@namespace http://example.org/other/\nkey other\n")
        config = self.config("vocabularies", "more", "absent")
        self.assertEqual(metacrud.local_vocabularies(config), [
            metacrud.VocabularySource("wx", os.path.join(self.dir, "vocabularies", "wx")),
            metacrud.VocabularySource("wx", os.path.join(self.dir, "more", "wx"),
                                      os.path.join(self.dir, "vocabularies", "wx"))])
        self.assertIn("station",
                      [term.name for term in metacrud.load_vocabulary("wx", config).keys()])

    # -- where the terms are used ---------------------------------------------
    def test_keys_are_offered_and_described_under_the_vocabulary(self):
        self.weather("[vocabulary]\ntitle = Weather team\n[keys]\nterms =\n    station\n"
                     "    sensorType\n[values of dc:subject]\nunder = wx:Phenomenon\n")
        config = self.config()
        choices = {choice.key: choice for choice in metacrud.known_keys(config=config)}
        self.assertEqual((choices["wx:station"].group, choices["wx:station"].label),
                         ("Weather team", "station"))
        self.assertNotIn("wx:secret", choices)
        self.assertNotIn("wx:Rain", choices)
        self.assertNotIn("wx:station", [choice.key for choice in metacrud.known_keys(
            config=metacrud.Config())])
        self.assertEqual(metacrud.describe_key("column[a].wx:station", config).definition,
                         "The station that made the measurements.")
        self.assertIsNone(metacrud.describe_key("wx:secret", config))
        self.assertEqual(keys.key_group("wx:station", config), "Weather team")
        self.assertEqual(metacrud.suggest_key("wx:staton", config), "wx:station")
        self.assertEqual(keys.near_miss_note("wx:staton", config),
                         "wx:staton is not a wx term; did you mean wx:station?")
        self.assertIsNone(keys.near_miss_note("wx:station", config))
        self.assertEqual(keys.value_note("wx:Precipitaton", config),
                         "wx:Precipitaton is not a wx term; did you mean wx:Precipitation?")
        self.assertEqual(keys.value_note("wx:Snow", config),
                         "wx:Snow is not a wx term (to list them: metacrud terms wx)")
        self.assertIsNone(keys.value_note("wx:Rain", config))

    def test_values_are_offered_for_the_keys_that_take_them(self):
        self.weather("[values of wx:sensorType]\ntype = wx:SensorType\n"
                     "[values of dc:type]\nterms = Rain\n")
        config = self.config()
        self.assertEqual([choice.value for choice in
                          metacrud.value_choices("wx:sensorType", config=config)],
                         ["wx:Anemometer", "wx:Barometer"])
        offered = [choice.value for choice in metacrud.value_choices("dc:type", config=config)]
        self.assertEqual(offered[:2], ["wx:Rain", "dcmitype:Collection"])
        self.assertEqual(metacrud.value_choices("wx:station", config=config), [])
        self.assertEqual(values.term_prefix("wx:sensorType", config), "wx")
        self.assertEqual(values.term_prefix("dc:type", config), "")

    def test_the_prefix_needs_no_declaring(self):
        self.weather()
        self.in_force()
        path = self.copy("sample.csv")
        code, _, err = self.run_cli("set", path, "wx:station=KSEA", "wx:sensorType=wx:Anemomter",
                                    "wx:staton=x", "column[air_temp].wx:station=A1")
        self.assertEqual(code, 0)
        self.assertEqual(err.splitlines(), [
            "metacrud: note: wx:staton is not a wx term; did you mean wx:station?",
            "metacrud: note: wx:Anemomter is not a wx term; did you mean wx:Anemometer?"])
        md = metacrud.read(path)
        self.assertEqual(md.prefixes["wx"], "http://example.org/weather/")
        self.assertEqual(md.get("wx:station"), ["KSEA"])
        self.assertEqual(md.get("wx:station", ("column", "air_temp")), ["A1"])
        # A prefix no vocabulary has is still an error, and the local ones are hinted at.
        code, _, err = self.run_cli("set", path, "wxx:station=KSEA")
        self.assertEqual(code, 2)
        self.assertIn("did you mean wx:station?", err)
        self.assertEqual(self.run_cli("column", path, "air_temp", "wx:sensorType=wx:Barometer")[0],
                         0)

    def test_a_value_with_a_local_prefix_declares_it(self):
        self.weather()
        md = metacrud.Metadata()
        md.offered = metacrud.vocabulary.local_prefixes(self.config())
        md.set("dc:subject", ["wx:Rain"])
        self.assertEqual(md.prefixes, {"dc": KNOWN_PREFIXES["dc"],
                                       "wx": "http://example.org/weather/"})
        with self.assertRaises(MetacrudError):
            metacrud.Metadata().set("wx:station", ["KSEA"])

    def test_a_template_may_use_the_prefix_undeclared(self):
        self.weather()
        self.in_force()
        self.write("templates", "weather.template",
                   text="@title Weather\nwx:station = KSEA\nwx:sensorType\n")
        path = self.copy("sample.csv")
        code, out, _ = self.run_cli("list", path, "--template", "weather", "--no-default")
        self.assertEqual(code, 0)
        self.assertIn("Not set (template Weather):\n  wx:station  (suggested: KSEA)\n"
                      "  wx:sensorType\n", out)
        self.assertEqual(self.run_cli("apply", path, "--template", "weather", "--no-default")[0],
                         0)
        self.assertEqual(metacrud.read(path).prefixes["wx"], "http://example.org/weather/")
        with self.assertRaises(MetacrudError) as caught:
            metacrud.Template.from_lines("t", ["wx:station"])
        self.assertIn("unknown prefix 'wx'", str(caught.exception))

    def test_terms_command_lists_local_vocabularies_and_their_roles(self):
        path = self.weather("[keys]\nterms = station\n"
                            "[values of dc:subject]\nterms =\n    Rain\n    Fog\n")
        self.in_force()
        code, out, _ = self.run_cli("terms")
        self.assertEqual(code, 0)
        first = out.splitlines()[0]
        self.assertEqual(first.split()[:5], ["wx", "Weather", "terms", "3", "terms"])
        self.assertTrue(first.endswith("  " + path))
        self.assertEqual(out.splitlines()[1].split()[0], "csvw")
        code, out, _ = self.run_cli("terms", "wx")
        self.assertEqual(out.splitlines(), [
            "Weather terms (wx: = http://example.org/weather/)",
            "From " + path,
            "",
            "Keys:",
            "wx:station  station: The station that made the measurements.",
            "",
            "Values of dc:subject:",
            "wx:Fog   Fog",
            "wx:Rain  Rain"])
        code, out, _ = self.run_cli("terms", "wx", "ra")
        self.assertEqual((code, out), (0, "wx:Rain  Rain\n"))
        document = json.loads(self.run_cli("terms", "wx", "--json")[1])
        self.assertEqual((document["path"], document["term_count"]), (path, 3))
        code, _, err = self.run_cli("terms", "nosuch")
        self.assertEqual(code, 2)
        self.assertIn("no vocabulary 'nosuch' (vocabularies: wx, csvw, ", err)

    def test_terms_command_shows_what_is_offered_nowhere(self):
        self.weather()
        self.in_force()
        out = self.run_cli("terms", "wx")[1]
        self.assertIn("\nValues of wx:sensorType:\nwx:Anemometer  Anemometer\n", out)
        self.assertIn("\nOffered nowhere:\nwx:Fog", out)

    def test_config_command_shows_the_vocabulary_folders(self):
        self.in_force()
        code, out, _ = self.run_cli("config")
        self.assertIn("  vocabulary folders  %s\n" % os.path.join(self.dir, "vocabularies"), out)
        document = json.loads(self.run_cli("config", "--json")[1])
        self.assertEqual(document["vocabulary_folders"],
                         [os.path.join(self.dir, "vocabularies")])

    def test_completion_offers_local_keys_values_and_prefixes(self):
        self.weather("[keys]\nterms = station\n[values of dc:subject]\nterms =\n    Rain\n"
                     "    Fog\n")
        self.in_force()
        path = self.copy("sample.csv")
        parser = build_parser()
        self.assertEqual(completion.complete_words(["set", path, "wx:"], parser),
                         ["wx:station="])
        self.assertEqual(completion.complete_words(["set", path, "dc:subject=wx:"], parser),
                         ["dc:subject=wx:Fog", "dc:subject=wx:Rain"])
        self.assertEqual(completion.complete_words(["terms", "w"], parser), ["wx"])

    def test_completion_says_nothing_when_a_vocabulary_cannot_be_read(self):
        self.weather("[keys]\nterms = nosuch\n")
        self.in_force()
        path = self.copy("sample.csv")
        self.assertEqual(self.run_cli("complete", "--", "set", path, "wx:"), (0, "", ""))
        code, _, err = self.run_cli("set", path, "dc:title=x")
        self.assertEqual(code, 2)
        self.assertIn("vocabulary.conf: [keys]: no term nosuch in weather.ttl", err)

    def test_editor_shows_local_keys_and_values(self):
        self.weather("[vocabulary]\ntitle = Weather team\n[keys]\nterms = station\n"
                     "[values of dc:subject]\nterms =\n    Rain\n    Fog\n")
        editor = gui.MetadataEditor(config=self.config())
        editor.load(self.copy("sample.txt"))
        editor.add("wx:station", "KSEA")
        editor.add("local:mine", "x")
        self.assertEqual(editor.md.prefixes["wx"], "http://example.org/weather/")
        headings = [heading for heading, _ in editor.sections()]
        self.assertEqual(headings[-2:], ["Weather team", "Your own keys"])
        self.assertEqual(editor.row_description("0").split("  ")[0], "station")
        self.assertIn("wx:station", [choice.key for choice in editor.key_choices()])
        self.assertEqual([choice.value for choice in editor.value_choices("dc:subject")],
                         ["wx:Fog", "wx:Rain"])
        self.assertEqual(gui.key_description("wx:station", config=editor.config),
                         editor.row_description("0"))


class ExampleSetTests(Base):
    """The commented example configuration, template and vocabulary that ship with the tool."""

    FILES = ["metacrud.conf", "templates/weather.template",
             "vocabularies/weather/vocabulary.conf", "vocabularies/weather/weather.ttl"]

    def written(self):
        """Write the set into the test folder and have the commands read its configuration."""
        folder = os.path.join(self.dir, "examples")
        paths = metacrud.write_examples(folder)
        patch = mock.patch.dict(os.environ,
                                {"METACRUD_CONFIG": os.path.join(folder, "metacrud.conf")})
        patch.start()
        self.addCleanup(patch.stop)
        return folder, paths

    def test_the_set_is_written_as_it_is_shipped_and_never_over_a_file(self):
        self.assertEqual([name for name, _ in metacrud.example_files()], self.FILES)
        folder = os.path.join(self.dir, "new", "examples")
        self.assertEqual(self.run_cli("config", "--example", folder), (0, "", ""))
        for name, text in metacrud.example_files():
            with self.subTest(name=name):
                self.assertEqual(rb(os.path.join(folder, *name.split("/"))).decode("utf-8"),
                                 text)
                self.assertNotIn("\r", text)
        wb(os.path.join(folder, "templates", "weather.template"), b"mine\n")
        os.remove(os.path.join(folder, "metacrud.conf"))
        code, out, err = self.run_cli("config", "--example", folder)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "metacrud: %s: file exists\n"
                         % os.path.join(folder, "templates", "weather.template"))
        self.assertFalse(os.path.exists(os.path.join(folder, "metacrud.conf")))
        self.assertEqual(rb(os.path.join(folder, "templates", "weather.template")), b"mine\n")

    def test_help_prints_the_example_configuration_and_vocabulary_settings(self):
        files = dict(metacrud.example_files())
        self.assertEqual(metacrud.help_text("config"), files["metacrud.conf"])
        self.assertEqual(metacrud.help_text("vocabulary"),
                         files["vocabularies/weather/vocabulary.conf"])

    def test_every_file_explains_itself_in_comments(self):
        for name, text in metacrud.example_files():
            lines = text.splitlines()
            with self.subTest(name=name):
                self.assertTrue(lines[0].startswith("# %s - " % name.rsplit("/", 1)[-1]))
                self.assertGreater(sum(line.startswith("#") for line in lines), 8)
                self.assertLessEqual(max(len(line) for line in lines), 78)

    def test_the_example_configuration_names_every_setting(self):
        text = dict(metacrud.example_files())["metacrud.conf"]
        for section, names in metacrud.config._SETTINGS.items():
            self.assertIn("[%s]\n" % section, text)
            for name in names:
                with self.subTest(section=section, name=name):
                    self.assertRegex(text, r"(?m)^#?%s =" % re.escape(name))
        self.assertIn("[column fields]\n", text)
        settings = dict(metacrud.example_files())["vocabularies/weather/vocabulary.conf"]
        for name in ("file", "prefix", "title", "namespace", "terms", "type", "under", "except"):
            with self.subTest(name=name):
                self.assertRegex(settings, r"(?m)^#?%s =" % name)

    def test_the_example_configuration_changes_nothing_but_the_folders(self):
        folder, _ = self.written()
        config = metacrud.load_config()
        plain = metacrud.Config()
        self.assertEqual((config.libraries, config.vocabulary_folders),
                         ((os.path.join(folder, "templates"),),
                          (os.path.join(folder, "vocabularies"),)))
        self.assertEqual((config.default_templates, config.short_names, config.split,
                          config.column_fields),
                         (plain.default_templates, plain.short_names, plain.split,
                          plain.column_fields))

    def test_the_example_set_offers_what_its_comments_say(self):
        self.written()
        vocabulary = metacrud.load_vocabulary("wx")
        self.assertEqual(vocabulary.title, "Weather example vocabulary")
        self.assertEqual([term.name for term in vocabulary.keys()],
                         ["elevation", "sensorType", "station"])
        self.assertEqual([term.name for term in vocabulary.values_of("wx:sensorType")],
                         ["Anemometer", "Barometer", "Thermometer"])
        self.assertEqual([term.name for term in vocabulary.values_of("dc:subject")],
                         ["Fog", "Hail", "Precipitation", "Rain", "Wind"])
        template = metacrud.load_template("weather")
        self.assertEqual(template.title, "Weather data")
        self.assertEqual([field.label() for field in template.fields],
                         ["dc:title", "dc:creator", "wx:station", "wx:sensorType", "dc:subject",
                          "column[air_temp].qudt:hasUnit"])
        path = self.copy("sample.csv")
        self.assertEqual(self.run_cli("apply", path, "--template", "weather")[0], 0)
        self.assertEqual(metacrud.read(path).get("dc:subject"), ["wx:Rain"])

    def test_without_its_settings_the_example_vocabulary_is_worked_out(self):
        folder, _ = self.written()
        os.remove(os.path.join(folder, "vocabularies", "weather", "vocabulary.conf"))
        os.rename(os.path.join(folder, "vocabularies", "weather"),
                  os.path.join(folder, "vocabularies", "wx"))
        vocabulary = metacrud.load_vocabulary("wx")
        self.assertEqual([term.name for term in vocabulary.keys()],
                         ["calibrationCode", "elevation", "sensorType", "station"])
        self.assertEqual([term.name for term in vocabulary.values_of("wx:sensorType")],
                         ["Anemometer", "Barometer", "Prototype", "Thermometer"])
        self.assertEqual(vocabulary.value_keys(), ["wx:sensorType"])


def console_blocks(text):
    """The console blocks of a help document: a list of (command, expected output) pairs.

    A console block is fenced with ```console.  A line starting with "$ " is a
    command; the lines after it, up to the next command, are its output.
    """
    pairs, inside = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            inside = line == "```console"
        elif inside and line.startswith("$ "):
            pairs.append((line[2:], ""))
        elif inside:
            command, output = pairs[-1]
            pairs[-1] = (command, output + line + "\n")
    return pairs


def markdown_headings(text):
    """The headings of a Markdown document, in order, leaving out code blocks."""
    headings, inside = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            inside = not inside
        elif not inside and line.startswith("#"):
            headings.append(line.lstrip("#").strip())
    return headings


def split_command(command):
    """Split a documented command into (metacrud arguments, grep text, file to write).

    The documents use two pieces of shell: `| grep -F TEXT` keeps the lines
    containing TEXT, and `> NAME` saves the output in a file.
    """
    words = shlex.split(command)
    target = None
    if ">" in words:
        at = words.index(">")
        (target,) = words[at + 1:]
        words = words[:at]
    wanted = None
    if "|" in words:
        at = words.index("|")
        grep, flag, wanted = words[at + 1:]
        if (grep, flag) != ("grep", "-F"):
            raise ValueError("only `| grep -F TEXT` is understood: %s" % command)
        words = words[:at]
    if words[0] != "metacrud":
        raise ValueError("not a metacrud command: %s" % command)
    return words[1:], wanted, target


class GuideTests(Base):
    """The built-in help, and that every command it shows does what it says."""

    DOCUMENTS = ("syntax", "examples")
    EXAMPLE_FILES = ("report.docx", "weather.csv", "ingest.py", "photo.jpg")

    def example_folder(self):
        """A temporary folder holding the starting files the documents work on."""
        folder = os.path.join(self.dir, "examples")
        shutil.copytree(os.path.join(EXAMPLES, "before"), folder)
        shutil.copyfile(os.path.join(EXAMPLES, "team.template"),
                        os.path.join(folder, "team.template"))
        return folder

    def run_documented(self, folder, command):
        """Run one documented command on the files in folder; return what it prints."""
        argv, wanted, target = split_command(command)
        argv = [os.path.join(folder, word) if os.path.exists(os.path.join(folder, word))
                else word for word in argv]
        _, out, err = self.run_cli(*argv)
        if wanted is not None:
            out = "".join(line for line in out.splitlines(True) if wanted in line)
        if target is not None:
            with open(os.path.join(folder, target), "w", encoding="utf-8", newline="") as fh:
                fh.write(out)
            out = ""
        return out + err

    def run_document(self, topic):
        """Run every command of one help document, checking each output; return the folder."""
        folder = self.example_folder()
        pairs = console_blocks(metacrud.help_text(topic, markdown=True))
        self.assertTrue(pairs, "%s shows no commands" % topic)
        for command, expected in pairs:
            with self.subTest(topic=topic, command=command):
                self.assertEqual(self.run_documented(folder, command), expected)
        return folder

    def test_every_command_in_the_guide_does_what_it_shows(self):
        self.run_document("syntax")

    def test_the_examples_turn_the_before_files_into_the_after_files(self):
        folder = self.run_document("examples")
        for name in self.EXAMPLE_FILES:
            with self.subTest(name=name):
                made = os.path.join(folder, name)
                kept = os.path.join(EXAMPLES, "after", name)
                self.assertEqual(metacrud.read(made).lines(), metacrud.read(kept).lines())
                self.assertNotEqual(sha(made), sha(os.path.join(EXAMPLES, "before", name)))
        for name in ("weather.csv", "ingest.py"):
            with self.subTest(name=name, check="bytes"):
                self.assertEqual(rb(os.path.join(folder, name)),
                                 rb(os.path.join(EXAMPLES, "after", name)))

    # The guide shows these on purpose: a half-typed key, a misspelled one and a
    # unit with the wrong capital letter.
    SHOWN_AS_NOT_TERMS = {"dc:cre", "dc:creater", "unit:HectoPa"}

    def test_terms_named_in_the_help_exist(self):
        bundled = "|".join(metacrud.vocabulary_names())
        for topic, _ in metacrud.help_topics():
            named = set(re.findall(r"\b(?:%s):[A-Za-z][A-Za-z0-9_-]*" % bundled,
                                   metacrud.help_text(topic)))
            # The licenses are about whole vocabularies and name no term.
            self.assertEqual(bool(named), topic != "licenses", topic)
            for key in sorted(named - self.SHOWN_AS_NOT_TERMS):
                with self.subTest(topic=topic, key=key):
                    self.assertIsNotNone(metacrud.find_term(key))

    def test_help_topics_and_text(self):
        self.assertEqual([name for name, _ in metacrud.help_topics()],
                         ["syntax", "examples", "template", "config", "vocabulary", "licenses"])
        for name, description in metacrud.help_topics():
            with self.subTest(topic=name):
                self.assertTrue(description)
                for markdown, argv in ((False, ["help", name]),
                                       (True, ["help", name, "--markdown"])):
                    text = metacrud.help_text(name, markdown=markdown)
                    self.assertTrue(text.endswith("\n"))
                    self.assertNotIn("\r", text)
                    self.assertEqual(self.run_cli(*argv), (0, text, ""))
        self.assertEqual(metacrud.help_text("template"),
                         metacrud.help_text("template", markdown=True))
        with self.assertRaises(MetacrudError) as caught:
            metacrud.help_text("nosuch")
        self.assertIn("syntax, examples, template, config, vocabulary, licenses",
                      str(caught.exception))

    def test_help_is_plain_text_unless_markdown_is_asked_for(self):
        for topic in self.DOCUMENTS:
            source = metacrud.help_text(topic, markdown=True)
            plain = metacrud.help_text(topic)
            with self.subTest(topic=topic):
                self.assertIn("```console\n", source)
                self.assertTrue(source.startswith("# "))
                for mark in ("```", "**", "|---", "\n#", "]("):
                    self.assertNotIn(mark, plain, mark)
                self.assertNotIn("\x1b", plain)
                # Every command and every line of its output is there, indented.
                for command, output in console_blocks(source):
                    shown = "".join("    " + line if line.strip() else line
                                    for line in ("$ " + command + "\n" + output).splitlines(True))
                    self.assertIn(shown, plain)
                # Prose and tables fit an 80-column terminal; only command output may be wider.
                wide = [line for line in plain.splitlines()
                        if len(line) > 78 and not line.startswith("    ")]
                self.assertEqual(wide, [])

    def test_plain_text_and_markdown_help_have_the_same_sections(self):
        # The plain text is made from the Markdown, so a section added to one
        # is in the other.
        for topic in self.DOCUMENTS:
            headings = markdown_headings(metacrud.help_text(topic, markdown=True))
            plain = metacrud.help_text(topic).splitlines()
            underlined = [plain[at - 1] for at, line in enumerate(plain)
                          if at and line and set(line) <= set("=-~")
                          and len(line) == len(plain[at - 1])]
            with self.subTest(topic=topic):
                self.assertGreater(len(headings), 4)
                self.assertEqual([heading.lower() for heading in underlined],
                                 [heading.lower() for heading in headings])

    def test_plain_text_lays_out_headings_code_and_tables(self):
        from_markdown = metacrud.guide.plain_text("\n".join([
            "# The title", "", "## A **bold** section", "", "### Detail", "",
            "See [the guide](help/guide.md), and `code` stays.", "",
            "```text", "kept  as | typed **here**", "```", "",
            "| Key | Means |", "|---|---|", "| `a` | first |", "| `bb` | second |", "",
            "| Kind | Where it is kept |", "|---|---|",
            "| Photos | " + "a long explanation " * 5 + "|", "| PDF | short |", ""]))
        self.assertEqual(from_markdown, "\n".join([
            "THE TITLE", "=========", "", "A bold section", "--------------", "",
            "Detail", "~~~~~~", "",
            "See the guide, and `code` stays.", "",
            "    kept  as | typed **here**", "",
            "Key   Means", "----  ------", "`a`   first", "`bb`  second", "",
            "Photos",
            "    Where it is kept: a long explanation a long explanation a long explanation",
            "      a long explanation a long explanation",
            "",
            "PDF",
            "    Where it is kept: short", ""]))

    def test_help_command_lists_topics_and_refuses_unknown_ones(self):
        code, out, err = self.run_cli("help")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([line.split()[:3] for line in out.splitlines()],
                         [["metacrud", "help", name] for name, _ in metacrud.help_topics()])
        code, out, err = self.run_cli("help", "nosuch")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no help topic 'nosuch'", err)

    def test_starter_template_is_a_valid_template(self):
        path = os.path.join(self.dir, "starter.template")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(metacrud.help_text("template"))
        template = load_template(path)
        self.assertEqual([field.label() for field in template.fields],
                         ["dc:title", "dc:creator", "dc:description", "dc:date"])
        self.assertEqual([field.suggestion for field in template.fields], ["", "", "", ""])
        # Every commented-out example line is valid once its "# " is removed.
        lines = metacrud.help_text("template").splitlines()
        examples = [line[2:] for line in lines
                    if re.match(r"# (@prefix |[A-Za-z\[\]_.]+:[A-Za-z]+ = )", line)]
        self.assertEqual(len(examples), 6)
        uncommented = Template.from_lines("starter", examples)
        self.assertEqual(len(uncommented.fields), 5)
        self.assertEqual(uncommented.prefixes, {"acme": "http://acme.example/ns/"})


# The characters bash splits words at unless a user has changed them.
BASH_WORD_BREAKS = " \t\n\"'><=;|&(:"


# PEP 440's pattern for a canonical public version (its appendix B).
CANONICAL_VERSION = re.compile(
    r"^([1-9][0-9]*!)?(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*((a|b|rc)(0|[1-9][0-9]*))?"
    r"(\.post(0|[1-9][0-9]*))?(\.dev(0|[1-9][0-9]*))?$")


def public_members(cls):
    """The public methods and properties a class defines itself, by name:
    each as the function that holds its docstring, and whether it is a
    property."""
    found = {}
    for name, member in vars(cls).items():
        if name.startswith("_"):
            continue
        if isinstance(member, property):
            found[name] = (member.fget, True)
        elif isinstance(member, (classmethod, staticmethod)):
            found[name] = (member.__func__, False)
        elif inspect.isfunction(member):
            found[name] = (member, False)
    return found


def documented_callables():
    """Everything the package exports that is called or made, and the public
    members of its classes: (name as written, the object, is it a property)."""
    found = []
    for name in metacrud.__all__:
        exported = getattr(metacrud, name)
        if inspect.isclass(exported):
            found.append((name, exported, False))
            found.extend(("%s.%s" % (name, member), function, is_property)
                         for member, (function, is_property)
                         in public_members(exported).items())
        elif callable(exported):
            found.append((name, exported, False))
    return found


def section(docstring, heading):
    """The lines of one section of a docstring in Google style ("Args:"),
    None when it has no such section."""
    lines = inspect.cleandoc(docstring).splitlines()
    if heading not in lines:
        return None
    rest = lines[lines.index(heading) + 1:]
    end = [number for number, line in enumerate(rest) if line and not line.startswith(" ")]
    return rest[:end[0]] if end else rest


class DocstringFormTests(unittest.TestCase):
    """Every name the package exports, and every public method of the
    classes among them, says what it is for, what each argument is, what
    comes back, and shows an example."""

    def test_everything_exported_is_there_and_named_once(self):
        self.assertEqual(len(metacrud.__all__), len(set(metacrud.__all__)))
        for name in metacrud.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(metacrud, name))

    def test_the_package_lists_everything_it_exports(self):
        listed = metacrud.__doc__[metacrud.__doc__.index("What there is"):]
        words = set(re.findall(r"[A-Za-z_]+", listed))
        self.assertEqual([name for name in metacrud.__all__
                          if name != "__version__" and name not in words], [])

    def test_each_has_a_summary_line_and_an_example(self):
        for name, documented, _ in documented_callables():
            with self.subTest(name=name):
                docstring = documented.__doc__
                self.assertTrue(docstring, "no docstring")
                lines = inspect.cleandoc(docstring).splitlines()
                self.assertTrue(lines[0].endswith("."), lines[0])
                if len(lines) > 1:
                    self.assertEqual(lines[1], "", "the summary is one line")
                example = section(docstring, "Example:")
                self.assertIsNotNone(example, "no Example: section")
                self.assertTrue([line for line in example if line.strip().startswith(">>>")])

    def test_each_argument_is_described(self):
        for name, documented, is_property in documented_callables():
            if is_property or inspect.isclass(documented):
                continue
            with self.subTest(name=name):
                parameters = [parameter for parameter in
                              inspect.signature(documented).parameters
                              if parameter not in ("self", "cls")]
                described = section(documented.__doc__, "Args:")
                if not parameters:
                    self.assertIsNone(described, "Args: for something that takes none")
                    continue
                self.assertIsNotNone(described, "no Args: section")
                named = [line.strip().partition(":")[0] for line in described
                         if line.startswith("    ") and not line.startswith("     ")]
                self.assertEqual(named, parameters)

    def test_what_comes_back_is_described(self):
        for name, documented, is_property in documented_callables():
            if is_property or inspect.isclass(documented):
                continue
            with self.subTest(name=name):
                returned = inspect.signature(documented).return_annotation
                self.assertIsNot(returned, inspect.Signature.empty, "no return annotation")
                described = section(documented.__doc__, "Returns:")
                if returned in (None, "None"):
                    self.assertIsNone(described, "Returns: for something that returns nothing")
                    continue
                self.assertTrue(described, "no Returns: section")
                # What is before a colon in its first line is taken for a type
                # by the documentation's reference; a link to a name is not one.
                self.assertNotIn(":", re.sub(r":[a-z]+:`[^`]*`", "", described[0]))

    def test_the_fields_of_each_class_are_described(self):
        classes = [exported for exported in (getattr(metacrud, name) for name in metacrud.__all__)
                   if inspect.isclass(exported) and dataclasses.is_dataclass(exported)]
        self.assertIn(metacrud.Entry, classes)
        fields = [(cls, [field.name for field in dataclasses.fields(cls)]) for cls in classes]
        # The classes that are not records: what an object of each holds.
        for made in (Metadata(), Template("team", [], {}), metacrud.load_vocabulary("dc")):
            fields.append((type(made), [name for name in vars(made)
                                         if not name.startswith("_")]))
        for cls, names in fields:
            with self.subTest(name=cls.__name__):
                described = section(cls.__doc__, "Attributes:")
                self.assertIsNotNone(described, "no Attributes: section")
                named = [line.strip().partition(":")[0] for line in described
                         if line.startswith("    ") and not line.startswith("     ")]
                self.assertEqual(named, names)

    def test_only_errors_that_exist_are_said_to_be_raised(self):
        for name, documented, _ in documented_callables():
            raised = section(documented.__doc__, "Raises:") or []
            for line in raised:
                if line.startswith("    ") and not line.startswith("     "):
                    with self.subTest(name=name, line=line.strip()):
                        self.assertIn(line.strip().partition(":")[0],
                                      ("MetacrudError", "OSError"))


class DocstringExampleTests(Base):
    """The examples in the docstrings are run, so that they stay true."""

    def setUp(self):
        super().setUp()
        # Files the examples make go where this test's files go, and no
        # configuration of the machine changes what they print.
        self.addCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = self.dir
        patch = mock.patch.dict(os.environ, {"METACRUD_CONFIG": os.devnull})
        patch.start()
        self.addCleanup(patch.stop)

    def run_examples(self, name, documented):
        """Run the examples of one exported name, and of the members of a
        class; return how many docstrings had some and what failed."""
        finder = doctest.DocTestFinder(exclude_empty=True)
        said = io.StringIO()
        runner = doctest.DocTestRunner(verbose=False, optionflags=doctest.ELLIPSIS)
        module = documented if inspect.ismodule(documented) else sys.modules[
            documented.__module__]
        # Of a module, only its own docstring: what it holds is looked at by name.
        tests = [test for test in finder.find(documented, name, module=module,
                                              globs={"metacrud": metacrud})
                 if test.examples and (test.name == name or not inspect.ismodule(documented))]
        for test in tests:
            runner.run(test, out=said.write)
        return [test.name for test in tests], said.getvalue()

    def test_every_example_gives_what_it_says(self):
        ran = []
        for name in metacrud.__all__:
            exported = getattr(metacrud, name)
            if not inspect.isclass(exported) and not callable(exported):
                continue
            with self.subTest(name=name):
                names, failures = self.run_examples(name, exported)
                self.assertEqual(failures, "")
                ran.extend(names)
        with self.subTest(name="the package"):
            names, failures = self.run_examples("metacrud", metacrud)
            self.assertEqual((names, failures), (["metacrud"], ""))
        # Nothing with an example was passed over by the finder.
        self.assertEqual(sorted(set(name for name, _, _ in documented_callables())
                                - set(ran)), [])


class DocumentationSiteTests(Base):
    """The documentation site in docs/site/, which tools/build_docs.py builds
    with Sphinx."""

    SITE = os.path.join(ROOT, "docs", "site")

    def page(self, name):
        with open(os.path.join(self.SITE, name), encoding="utf-8") as handle:
            return handle.read()

    def test_the_guide_and_examples_are_the_help_files_themselves(self):
        for page, source in [("guide.md", "guide.md"), ("examples.md", "examples.md")]:
            with self.subTest(page=page):
                self.assertEqual(
                    self.page(page),
                    "```{include} ../../metacrud/help/%s\n```\n" % source)
                self.assertTrue(os.path.exists(os.path.join(ROOT, "metacrud", "help", source)))

    def test_the_reference_has_everything_the_package_exports(self):
        described = re.findall(r"^\.\. auto(?:function|class|exception|data):: (\w+)$",
                               self.page("api.md"), re.M)
        self.assertEqual(sorted(described),
                         sorted(name for name in metacrud.__all__ if name != "__version__"))

    def test_the_formats_page_lists_what_the_command_lists(self):
        code, listed, _ = self.run_cli("formats")
        self.assertEqual(code, 0)
        self.assertIn("```text\n%s```\n" % listed, self.page("formats.md"))

    def test_the_sections_taken_from_the_readme_are_there(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
            readme = handle.read()
        for page in ("principles.md", "license.md"):
            for mark in re.findall(r'^:(?:start-after|end-before): "(.+)"$',
                                   self.page(page), re.M):
                with self.subTest(page=page, mark=mark):
                    self.assertEqual(readme.count("\n%s\n" % mark), 1)

    def test_every_page_is_in_the_contents(self):
        pages = sorted(name[:-3] for name in os.listdir(self.SITE)
                       if name.endswith(".md") and name != "index.md")
        listed = [line for line in self.page("index.md").splitlines() if line in pages]
        self.assertEqual(sorted(listed), pages)

    def test_the_site_builds_without_warnings(self):
        builder = importlib.import_module("tools.build_docs")
        if builder.missing_modules():
            self.skipTest("Sphinx, MyST or the theme is not installed")
        result = builder.build(os.path.join(self.dir, "html"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        with open(os.path.join(self.dir, "html", "api.html"), encoding="utf-8") as handle:
            reference = handle.read()
        for name in metacrud.__all__:
            if name != "__version__":
                with self.subTest(name=name):
                    self.assertIn('id="metacrud.%s"' % name, reference)
        with open(os.path.join(self.dir, "html", "guide.html"), encoding="utf-8") as handle:
            self.assertIn("The metacrud guide", handle.read())

    def test_the_build_tool_says_what_is_not_installed(self):
        builder = importlib.import_module("tools.build_docs")
        with mock.patch.object(builder, "REQUIRED_MODULES", ("sphinx_that_is_not_there",)):
            with contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(builder.main([]), 1)
        self.assertEqual(said.getvalue(), "build_docs: not installed: sphinx_that_is_not_there\n")


def setuptools_release():
    """The first number of the installed setuptools' version, 0 when there is none."""
    try:
        from importlib import metadata
        return int(metadata.version("setuptools").split(".")[0])
    except (ImportError, ValueError, LookupError):
        return 0


# Files an editor, a merge tool or the system leaves behind.  Each names
# the person or the machine that made it, so none may reach a build.
STRAY_FILES = (".cli.py.swp", ".guide.md.swo", "cli.py~", "guide.md.orig", "guide.md.rej",
               "cli.py.bak", ".DS_Store")


def leave_strays(package):
    """Put one of each stray file in the package folder and in its data folders."""
    for folder in (package, os.path.join(package, "help"),
                   os.path.join(package, "example", "templates")):
        for name in STRAY_FILES:
            with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                fh.write("left behind\n")


def strays_among(names):
    """Those of the archive member names that no build should hold."""
    patterns = tuple(build.LEFT_OUT) + STRAY_FILES
    return [name for name in names
            if any(fnmatch.fnmatch(part, pattern)
                   for part in name.strip("/").split("/") for pattern in patterns)]


class PackageTests(unittest.TestCase):
    """The package for pip: the wheel and the source package that
    pyproject.toml and MANIFEST.in describe."""

    # What a build starts from; everything else in the repository is left
    # behind, so a build leaves nothing in the working folder.
    FILES = ("pyproject.toml", "MANIFEST.in", "README.md", "CHANGELOG.md", "LICENSE", "NOTICE",
             "build.py")
    FOLDERS = ("metacrud", "tests", "tools", "integration", os.path.join("docs", "site"))
    LEFT_BEHIND = ("__pycache__", "fixtures", "_build", "*.egg-info", "*.pyc")
    DATA_FOLDERS = ("help", "shell", "vocabularies", "example")

    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("build") is None or setuptools_release() < 77:
            raise unittest.SkipTest("build or setuptools 77 is not installed")
        cls.folder = tempfile.mkdtemp(prefix="metacrud-package-")
        try:
            cls.build_packages()
        except BaseException:
            shutil.rmtree(cls.folder, ignore_errors=True)
            raise

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    @classmethod
    def build_packages(cls):
        source = os.path.join(cls.folder, "source")
        os.makedirs(source)
        for name in cls.FILES:
            shutil.copy(os.path.join(ROOT, name), os.path.join(source, name))
        for name in cls.FOLDERS:
            shutil.copytree(os.path.join(ROOT, name), os.path.join(source, name),
                            ignore=shutil.ignore_patterns(*cls.LEFT_BEHIND))
        leave_strays(os.path.join(source, "metacrud"))
        cls.built = os.path.join(cls.folder, "built")
        # Started outside the repository: in its root "-m build" would be
        # the repository's own build.py, not the packaging tool.
        result = subprocess.run(
            [sys.executable, "-m", "build", "--no-isolation", "--outdir", cls.built, source],
            cwd=cls.folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            universal_newlines=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise AssertionError("the package did not build:\n" + result.stdout)
        cls.wheel = os.path.join(
            cls.built, "metacrud-%s-py3-none-any.whl" % metacrud.__version__)
        cls.sdist = os.path.join(cls.built, "metacrud-%s.tar.gz" % metacrud.__version__)

    def wheel_names(self):
        with zipfile.ZipFile(self.wheel) as archive:
            return archive.namelist()

    def wheel_file(self, name):
        with zipfile.ZipFile(self.wheel) as archive:
            return archive.read(name)

    def info(self, name):
        return "metacrud-%s.dist-info/%s" % (metacrud.__version__, name)

    def package_files(self):
        """Every file the installed package needs, as the wheel names them:
        the modules, the data folders whole, and the typing marker."""
        package = os.path.join(ROOT, "metacrud")
        wanted = ["metacrud/py.typed"]
        for where, folders, names in os.walk(package):
            folders[:] = [name for name in folders if name != "__pycache__"]
            inside = os.path.relpath(where, package).replace(os.sep, "/")
            in_data = inside.split("/")[0] in self.DATA_FOLDERS
            wanted.extend(("metacrud/%s/%s" % (inside, name)).replace("/./", "/")
                          for name in names if name.endswith(".py") or in_data)
        return sorted(wanted)

    def test_both_packages_are_built(self):
        self.assertEqual(sorted(os.listdir(self.built)),
                         [os.path.basename(self.wheel), os.path.basename(self.sdist)])

    def test_the_wheel_holds_the_package_and_nothing_else(self):
        names = self.wheel_names()
        ours = sorted(name for name in names if name.startswith("metacrud/"))
        self.assertEqual(ours, self.package_files())
        self.assertGreater(len(ours), 80)
        self.assertEqual([name for name in names
                          if not name.startswith(("metacrud/", self.info("")))], [])

    def test_the_wheel_files_are_those_of_the_repository(self):
        for name in self.package_files():
            with self.subTest(file=name):
                self.assertEqual(self.wheel_file(name), rb(os.path.join(ROOT, *name.split("/"))))

    def test_the_packages_leave_out_what_an_editor_left(self):
        with tarfile.open(self.sdist) as archive:
            source_names = archive.getnames()
        for kind, names in (("wheel", self.wheel_names()), ("sdist", source_names)):
            with self.subTest(kind=kind):
                self.assertEqual(strays_among(names), [])

    def test_the_source_package_does_not_name_who_built_it(self):
        with tarfile.open(self.sdist) as archive:
            owners = {(member.uname, member.gname, member.uid, member.gid)
                      for member in archive.getmembers()}
            self.assertEqual(archive.pax_headers, {})
        self.assertEqual(owners, {("root", "root", 0, 0)})

    def test_the_packages_pass_the_check_made_before_an_upload(self):
        checker = importlib.import_module("tools.check_packages")
        for path in (self.wheel, self.sdist):
            with self.subTest(package=os.path.basename(path)):
                self.assertEqual(checker.problems_of(path), [])

    def test_the_wheel_carries_the_license_and_the_credit(self):
        for name in ("LICENSE", "NOTICE"):
            with self.subTest(file=name):
                self.assertEqual(self.wheel_file(self.info("licenses/" + name)),
                                 rb(os.path.join(ROOT, name)))
        self.assertEqual(
            self.wheel_file(self.info("licenses/metacrud/vocabularies/UCUM-LICENSE.md")),
            rb(os.path.join(ROOT, "metacrud", "vocabularies", "UCUM-LICENSE.md")))

    def test_what_the_wheel_says_of_itself(self):
        # A wheel built on Windows ends these lines as Windows does.
        said = unix_lines(self.wheel_file(self.info("METADATA"))).decode("utf-8")
        head = said.split("\n\n")[0].splitlines()
        for line in ("Name: metacrud",
                     "Version: %s" % metacrud.__version__,
                     "Summary: Embed metadata inside files that survives transfer",
                     "License-Expression: Apache-2.0",
                     "Requires-Python: >=3.8",
                     "Description-Content-Type: text/markdown"):
            with self.subTest(line=line):
                self.assertIn(line, head)
        # Nothing is needed to run it; h5py comes only when asked for.
        self.assertEqual([line for line in head if line.startswith("Requires-Dist:")],
                         ['Requires-Dist: h5py; extra == "hdf5"'])
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
            self.assertIn(handle.read().strip(), said)
        self.assertEqual(
            self.wheel_file(self.info("entry_points.txt")).decode("utf-8").split(),
            ["[console_scripts]", "mcrud", "=", "metacrud.cli:main",
             "metacrud", "=", "metacrud.cli:main"])

    def test_the_source_package_holds_what_a_build_needs_and_no_more(self):
        with tarfile.open(self.sdist) as archive:
            names = [name.split("/", 1)[1] for name in archive.getnames() if "/" in name]
        self.assertEqual(sorted(set(name.split("/")[0] for name in names)),
                         ["CHANGELOG.md", "LICENSE", "MANIFEST.in", "NOTICE", "PKG-INFO",
                          "README.md", "metacrud", "metacrud.egg-info", "pyproject.toml",
                          "setup.cfg"])
        for name in self.package_files():
            with self.subTest(file=name):
                self.assertIn(name, names)

    def test_an_installed_copy_runs_and_finds_its_files(self):
        home = os.path.join(self.folder, "installed")
        subprocess.run([sys.executable, "-m", "venv", home], check=True)
        programs = os.path.join(home, "Scripts" if os.name == "nt" else "bin")
        python = os.path.join(programs, "python")
        installed = subprocess.run(
            [python, "-m", "pip", "install", "--quiet", "--no-index", "--no-deps",
             "--disable-pip-version-check", self.wheel],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(installed.returncode, 0, installed.stdout)
        # Started in another folder with no path of ours, so that the
        # installed copy is the one that runs.
        env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        env["METACRUD_CONFIG"] = os.devnull
        for command, wanted in [
                (["metacrud", "--version"], "metacrud %s\n" % metacrud.__version__),
                (["mcrud", "--version"], "metacrud %s\n" % metacrud.__version__)]:
            with self.subTest(command=command):
                program = shutil.which(command[0], path=programs)
                self.assertTrue(program)
                ran = subprocess.run([program] + command[1:], cwd=self.folder, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     universal_newlines=True)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, wanted, ""))
        asked = ("import os, metacrud; "
                 "print(os.path.dirname(os.path.dirname(os.path.abspath(metacrud.__file__)))); "
                 "print(len(metacrud.help_text('syntax')) > 1000, "
                 "metacrud.find_term('unit:M').label, "
                 "len(metacrud.completion_script('bash')) > 100, "
                 "len(metacrud.example_files()), "
                 "os.path.exists(os.path.join(os.path.dirname(metacrud.__file__), 'py.typed')))")
        ran = subprocess.run([python, "-c", asked], cwd=self.folder, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        where, found = ran.stdout.splitlines()
        self.assertTrue(os.path.realpath(where).startswith(os.path.realpath(home)), where)
        self.assertEqual(found, "True Metre True %d True" % len(metacrud.example_files()))

    def test_the_packages_pass_the_index_check(self):
        if importlib.util.find_spec("twine") is None:
            self.skipTest("twine not installed")
        ran = subprocess.run([sys.executable, "-m", "twine", "check", "--strict",
                              self.wheel, self.sdist],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             universal_newlines=True, encoding="utf-8", errors="replace")
        self.assertEqual(ran.returncode, 0, ran.stdout)


class ChangelogTests(unittest.TestCase):
    """CHANGELOG.md, which says what changed from one version to the next."""

    HEADING = re.compile(r"^## \[([^\]]+)\](?: - (.+))?$", re.M)
    SECTIONS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")

    def text(self):
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as handle:
            return handle.read()

    def release(self, version):
        """The release number of a version: (0, 1, 0) for 0.1.0a1."""
        return tuple(int(part) for part in re.match(r"\d+(?:\.\d+)*", version).group().split("."))

    def test_unreleased_comes_first_then_versions_newest_first(self):
        headings = self.HEADING.findall(self.text())
        self.assertEqual(headings[0], ("Unreleased", ""))
        versions = [name for name, _ in headings[1:]]
        self.assertTrue(versions)
        for name, when in headings[1:]:
            with self.subTest(version=name):
                self.assertRegex(name, CANONICAL_VERSION)
                self.assertRegex(when, r"^(\d{4}-\d{2}-\d{2}|not yet released)$")
        releases = [self.release(name) for name in versions]
        self.assertEqual(releases, sorted(releases, reverse=True))

    def test_the_version_being_worked_toward_has_an_entry(self):
        newest = self.HEADING.findall(self.text())[1][0]
        self.assertGreaterEqual(self.release(newest), self.release(metacrud.__version__))

    def test_sections_are_those_of_the_form(self):
        for name in re.findall(r"^### (.+)$", self.text(), re.M):
            with self.subTest(section=name):
                self.assertIn(name, self.SECTIONS)

    def test_the_readme_points_to_it(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
            self.assertIn(
                "(https://github.com/mccloudy/metacrud/blob/main/CHANGELOG.md)", handle.read())

    def test_every_link_in_the_readme_is_a_full_address(self):
        # The package index shows a copy of the README, where a link
        # relative to the repository leads nowhere.  A link to a heading of
        # the README itself stays as it is.
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
            targets = re.findall(r"\]\(([^)\s]+)\)", handle.read())
        self.assertGreater(len(targets), 20)
        self.assertEqual([target for target in targets
                          if not target.startswith(("https://", "http://", "#"))], [])


class VersionTests(unittest.TestCase):
    """The program's version number, which is not the stored format's."""

    def test_the_version_is_canonical_and_before_the_first_release(self):
        self.assertRegex(metacrud.__version__, CANONICAL_VERSION)
        self.assertEqual(metacrud.__version__.split(".")[0], "0")

    def test_the_version_option_prints_it(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            cli(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(out.getvalue(), "metacrud %s\n" % metacrud.__version__)


class ManualPageTests(Base):
    """The manual pages for Linux: generated from the parser and the help documents."""

    PAGES = ("metacrud.1", "metacrud-guide.7", "metacrud-examples.7", "metacrud-licenses.7")
    # The page of the command's short name, which only points to the command's.
    SHORT = "mcrud.1"

    def written(self):
        """The pages built into a folder that are pages in full."""
        return [path for path in build.build_manual(os.path.join(self.dir, "man"))
                if os.path.basename(path) != self.SHORT]

    def pages(self):
        return manpage.manual_pages(build_parser())

    def subcommands(self):
        """Each command of the command line: (name, its parser)."""
        return sorted(completion._commands(build_parser()).items())

    def test_there_is_a_page_for_the_commands_and_one_for_each_help_document(self):
        pages = self.pages()
        self.assertEqual(sorted(pages), sorted(self.PAGES + (self.SHORT,)))
        self.assertEqual(pages[self.SHORT], ".so man1/metacrud.1\n")
        for filename, summary in [
                ("metacrud.1", "embed metadata inside files that survives transfer"),
                ("metacrud-guide.7", "the metacrud guide: keys, prefixes, vocabularies, scopes "
                                     "and templates"),
                ("metacrud-examples.7", "worked examples for metacrud, as commands with their "
                                        "output"),
                ("metacrud-licenses.7", "the licenses and notices of the vocabularies bundled "
                                        "with metacrud")]:
            with self.subTest(filename=filename):
                name, section = filename.rsplit(".", 1)
                lines = pages[filename].splitlines()
                self.assertEqual(lines[0], '.TH "%s" %s "" "metacrud %s" "metacrud manual"'
                                 % (name.upper().replace("-", "\\-"), section,
                                    metacrud.__version__))
                # whatis and apropos need NAME as "name \- description" on one line.
                self.assertEqual(lines[1:3], [".SH NAME", "%s \\- %s"
                                              % (name.replace("-", "\\-"), summary)])
                self.assertTrue(pages[filename].endswith("\n"))

    def test_command_page_lists_every_command_and_option(self):
        page = self.pages()["metacrud.1"]
        for section in ("NAME", "SYNOPSIS", "DESCRIPTION", "OPTIONS", "COMMANDS", "EXIT STATUS",
                        "EXAMPLES", "FILES", "SEE ALSO"):
            with self.subTest(section=section):
                self.assertIn('.SH "%s"\n' % section if section != "NAME" else ".SH NAME\n",
                              page)
        commands = self.subcommands()
        self.assertGreater(len(commands), 15)
        for name, command in commands:
            with self.subTest(command=name):
                self.assertIn("metacrud %s" % name, page)
                for action in command._actions:
                    for option in action.option_strings:
                        self.assertIn(option.replace("-", "\\-"), page, option)
                    if action.option_strings and action.help != "show this help message and exit":
                        self.assertTrue(action.help, "%s %s has no description"
                                        % (name, action.option_strings))
        for usage in ("\\fBmetacrud set\\fR [\\-\\-backup] [\\-\\-force] [\\-\\-compact] [\\-\\-no\\-compact] "
                      "[\\-\\-json\\-form FORM] [\\-\\-xmp\\-form FORM] "
                      "[\\-\\-prefix NAME=IRI] "
                      "[\\-\\-split TEXT] [\\-\\-no\\-split] "
                      "FILE KEY=VALUE ...",
                      "\\fBmetacrud list\\fR [\\-\\-flat] [\\-\\-json] [\\-\\-template [NAME]] "
                      "[\\-\\-no\\-default] FILE",
                      "\\fBmetacrud column\\fR [\\-\\-backup] [\\-\\-force] [\\-\\-compact] [\\-\\-no\\-compact] "
                      "[\\-\\-json\\-form FORM] [\\-\\-xmp\\-form FORM] "
                      "[\\-\\-sheet NAME] FILE NAME [FIELD=VALUE ...]",
                      "\\fBmetacrud columns\\fR [\\-\\-json] [\\-\\-sheet NAME] FILE",
                      "\\fBmetacrud prefix\\fR [\\-\\-backup] [\\-\\-force] [\\-\\-compact] [\\-\\-no\\-compact] "
                      "[\\-\\-json\\-form FORM] [\\-\\-xmp\\-form FORM] "
                      "[\\-\\-remove NAME] FILE [NAME=IRI ...]",
                      "\\fBmetacrud compact\\fR [\\-\\-backup] FILE ...",
                      "\\fBmetacrud export\\fR [\\-\\-format turtle|rdfxml|json|lines] FILE",
                      "\\fBmetacrud terms\\fR [\\-\\-kind NAME] [\\-\\-json] [\\-\\-ucum\\-license] "
                      "[PREFIX] [SEARCH]",
                      "\\fBmetacrud formats\\fR"):
            with self.subTest(usage=usage):
                self.assertIn(usage + "\n.br\n", page)
        self.assertIn("\\fBmetacrud\\fR \\-\\-version", page)
        self.assertIn("Also typed as \\fBmetacrud ls\\fR.", page)
        self.assertIn("\\fBmetacrud\\-guide\\fR(7), \\fBmetacrud\\-examples\\fR(7)", page)
        # The completion helper is not something to type, so it has no place here.
        self.assertNotIn("metacrud complete ", page)

    def test_command_page_states_the_exit_statuses_the_commands_give(self):
        page = self.pages()["metacrud.1"]
        path = self.copy("sample.txt")
        for argv, status in [(["list", path], 0), (["get", path, "dc:title"], 1),
                             (["delete", path, "dc:title"], 1),
                             (["list", os.path.join(self.dir, "missing.txt")], 2),
                             (["set", path, "nosuchprefix:x=1"], 2)]:
            with self.subTest(argv=argv[0], status=status):
                self.assertEqual(self.run_cli(*argv)[0], status)
                self.assertIn(".TP\n%d\n" % status, page)

    def test_guide_pages_hold_the_text_of_the_help(self):
        pages = self.pages()
        for filename, topic in (("metacrud-guide.7", "syntax"), ("metacrud-examples.7", "examples"),
                                ("metacrud-licenses.7", "licenses")):
            source = metacrud.help_text(topic, markdown=True)
            page = pages[filename]
            in_code = False
            for line in source.splitlines():
                if line.startswith("```"):
                    in_code = not in_code
                elif in_code:
                    with self.subTest(filename=filename, code=line):
                        self.assertIn("\n%s\n" % (manpage.escape(line) or "\\&"), page)
                elif line.startswith("## "):
                    with self.subTest(filename=filename, heading=line):
                        self.assertIn('.SH "%s"\n' % manpage.inline(line[3:].upper())
                                      .replace('"', "\\(dq"), page)
                elif line.startswith("### "):
                    with self.subTest(filename=filename, heading=line):
                        self.assertIn('.SS "%s"\n' % manpage.inline(line[4:]), page)
            self.assertIn("\\fBmetacrud\\fR(1)", page)

    def test_markdown_becomes_roff(self):
        for text, expected in [
                ("a\\n b", "a\\en b"),
                ("--backup", "\\-\\-backup"),
                (".hidden", "\\&.hidden"),
                ("'quoted'", "\\&'quoted'"),
                ("plain", "plain")]:
            with self.subTest(text=text):
                self.assertEqual(manpage.escape(text), expected)
        for text, expected in [
                ("**Find the unit.** Use `unit:DEG_C`.",
                 "\\fBFind the unit.\\fR Use \\fBunit:DEG_C\\fR."),
                ("See [the list](https://example.org/x-y).", "See the list."),
                ("`export --format lines`", "\\fBexport \\-\\-format lines\\fR")]:
            with self.subTest(text=text):
                self.assertEqual(manpage.inline(text), expected)
        page = manpage.guide_page("sample.7", "a sample", "\n".join([
            "# Title", "", "First paragraph.", "", "## One", "", "- item", "  more", "2. second",
            "", "### Sub", "", "```text", ".dot", "", "a-b", "```", "",
            "| Key | Means |", "|---|---|", "| `k` | thing |", "",
            "| A | B | C |", "|---|---|---|", "| a | b | c |"]))
        self.assertEqual(page.splitlines()[3:], [
            '.SH "DESCRIPTION"', ".PP", "First paragraph.", ".PP", '.SH "ONE"', ".PP",
            ".IP \\(bu 4", "item", "more", ".IP 2. 4", "second", ".PP", '.SS "Sub"', ".PP",
            ".PP", ".RS 4", ".nf", "\\&.dot", "\\&", "a\\-b", ".fi", ".RE", ".PP",
            ".TP", "\\fBk\\fR", "thing", ".PP", ".PP",
            ".TP", "a", "B: b", ".br", "C: c", ".PP",
            '.SH "SEE ALSO"',
            "\\fBmetacrud\\fR(1), \\fBmetacrud\\-guide\\fR(7), "
            "\\fBmetacrud\\-examples\\fR(7), \\fBmetacrud\\-licenses\\fR(7)"])

    def test_build_writes_the_pages_and_the_built_ones_are_current(self):
        written = build.build_manual(os.path.join(self.dir, "man"))
        pages = self.pages()
        self.assertEqual(sorted(os.path.relpath(path, self.dir) for path in written),
                         sorted(os.path.join("man", "man" + name[-1], name) for name in pages))
        for path in written:
            name = os.path.basename(path)
            with self.subTest(name=name):
                self.assertEqual(rb(path).decode("utf-8"), pages[name])
                # The pages the installer copies must be the ones this code makes now.
                built = os.path.join(ROOT, "dist", "man", "man" + name[-1], name)
                self.assertEqual(rb(built).decode("utf-8"), pages[name],
                                 "dist/man is out of date; run: python build.py")

    @unittest.skipUnless(shutil.which("groff"), "groff not available")
    def test_pages_format_without_warnings(self):
        for path in self.written():
            with self.subTest(page=os.path.basename(path)):
                result = subprocess.run(["groff", "-k", "-man", "-Tutf8", "-ww", path],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual((result.returncode, result.stderr.decode("utf-8")), (0, ""))
                # An older groff makes a heading bold by printing each letter twice.
                self.assertIn("NAME", re.sub(".\x08", "", result.stdout.decode("utf-8")))

    @unittest.skipUnless(shutil.which("lexgrog"), "lexgrog not available")
    def test_page_names_are_readable_by_whatis(self):
        for path in self.written():
            name = os.path.basename(path)
            with self.subTest(page=name):
                result = subprocess.run(["lexgrog", path], stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn('"%s - ' % name.rsplit(".", 1)[0], result.stdout.decode("utf-8"))

    @unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "no POSIX shell")
    def test_linux_installer_installs_and_removes_the_pages(self):
        home = os.path.join(self.dir, "home")
        os.makedirs(home)
        env = dict(os.environ, HOME=home,
                   PATH=os.path.join(home, ".local", "bin") + os.pathsep + os.environ["PATH"])
        env.pop("XDG_DATA_HOME", None)
        env.pop("MANPATH", None)
        linux = os.path.join(ROOT, "integration", "linux")
        result = subprocess.run(["sh", os.path.join(linux, "install.sh")], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        # It says that it is done and nothing more.
        self.assertEqual(result.stdout.decode("utf-8"),
                         "metacrud installed in %s\n" % os.path.join(home, ".local", "bin"))
        manual = os.path.join(home, ".local", "share", "man")
        installed = [os.path.join(manual, "man" + name[-1], name)
                     for name in self.PAGES + (self.SHORT,)]
        for path in installed:
            with self.subTest(path=os.path.relpath(path, home)):
                built = os.path.join(ROOT, "dist", "man", os.path.relpath(path, manual))
                self.assertEqual(rb(path), rb(built))
        if shutil.which("man"):
            found = subprocess.run(["man", "-w", "metacrud", "metacrud-guide", "metacrud-examples",
                                    "metacrud-licenses"],
                                   env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(found.stdout.decode("utf-8").splitlines(), installed[:-1],
                             found.stderr)
            shown = subprocess.run(["man", "mcrud"], env=dict(env, MANWIDTH="80", PAGER="cat"),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertIn("embed metadata inside files", shown.stdout.decode("utf-8"),
                          shown.stderr)
        result = subprocess.run(["sh", os.path.join(linux, "uninstall.sh")], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([path for path in installed if os.path.exists(path)], [])

    def installed_under(self, home, name):
        """The files an installation under a name has in a home folder."""
        data = os.path.join(home, ".local", "share")
        return [os.path.join(home, ".local", "bin", name),
                os.path.join(data, name, name + ".pyz"),
                os.path.join(data, "nemo", "actions", name + ".nemo_action"),
                os.path.join(data, "kio", "servicemenus", name + ".desktop"),
                os.path.join(data, "bash-completion", "completions", name),
                os.path.join(data, "zsh", "site-functions", "_" + name),
                os.path.join(data, "man", "man1", name + ".1"),
                os.path.join(data, "man", "man7", name + "-guide.7")]

    @unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "no POSIX shell")
    def test_linux_installer_gives_the_short_name_and_removes_former_installations(self):
        home = os.path.join(self.dir, "home")
        former = [path for name in ("im" + "print", "file" + "meta")
                  for path in self.installed_under(home, name)]
        for path in former:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            wb(path, b"left by an earlier installation\n")
        env = dict(os.environ, HOME=home,
                   PATH=os.path.join(home, ".local", "bin") + os.pathsep + os.environ["PATH"])
        env.pop("XDG_DATA_HOME", None)
        linux = os.path.join(ROOT, "integration", "linux")
        result = subprocess.run(["sh", os.path.join(linux, "install.sh")], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([path for path in former if os.path.exists(path)], [])
        installed = self.installed_under(home, "metacrud")
        self.assertEqual([path for path in installed if not os.path.exists(path)], [])
        for name in ("metacrud", "mcrud"):
            with self.subTest(command=name):
                said = subprocess.run([name, "--version"], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE)
                self.assertEqual(said.stdout.decode("utf-8"),
                                 "metacrud %s\n" % metacrud.__version__, said.stderr)
        short = [os.path.join(home, ".local", "bin", "mcrud"),
                 os.path.join(home, ".local", "share", "bash-completion", "completions",
                              "mcrud")]
        self.assertEqual([path for path in short if not os.path.exists(path)], [])
        result = subprocess.run(["sh", os.path.join(linux, "uninstall.sh")], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([path for path in installed + short if os.path.exists(path)], [])


class KeyTests(Base):
    """Known keys: offering, completing and suggesting them, and shell completion."""

    def choices(self):
        return metacrud.known_keys(load_template())

    def csv_with_columns(self):
        path = self.copy("sample.csv")
        md = Metadata()
        md.set("dc:title", ["A title"])
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "air_temp"))
        md.set("dc:description", ["Pressure"], ("column", "pressure"))
        metacrud.write(path, md)
        return path

    def test_known_keys_are_offered_once_in_order(self):
        md = Metadata()
        md.declare_prefix("acme", "http://acme.example/ns/")
        md.set("acme:code", ["7"])
        md.set("dc:title", ["A title"])
        template = Template.from_lines("team", ["dc:publisher", "column[a].dc:description"])
        choices = metacrud.known_keys(template, md)
        found = [choice.key for choice in choices]
        self.assertEqual(len(found), len(set(found)))
        self.assertEqual(found[:2], ["dc:publisher", "column[a].dc:description"])
        self.assertEqual(choices[0], metacrud.KeyChoice(
            "dc:publisher", "Publisher", "An entity responsible for making the resource "
            "available.", metacrud.load_vocabulary("dc").title, False))
        self.assertEqual(found[-1], "acme:code")
        self.assertEqual(choices[-1].group, "In this file")
        for prefix in ("dc", "dcterms", "csvw"):
            for term in metacrud.load_vocabulary(prefix).terms:
                with self.subTest(term=term.key()):
                    self.assertIn(term.key(), found)
        for key in ("author", "title", "qudt:hasUnit", "qudt:hasQuantityKind",
                    "xmpRights:Owner"):
            with self.subTest(key=key):
                self.assertIn(key, found)
        # Units and quantity kinds are values, not keys.
        self.assertFalse([key for key in found if key.startswith(("unit:", "quantitykind:"))])
        by_key = {choice.key: choice for choice in choices}
        self.assertEqual(by_key["dc:title"].group,
                         "Dublin Core Metadata Element Set, Version 1.1")
        self.assertTrue(by_key["dc:title"].single)
        self.assertEqual(by_key["author"].group, "Short names")
        self.assertEqual(by_key["author"].definition,
                         "Short for dc:creator.  An entity primarily responsible for making "
                         "the resource.")
        self.assertEqual(metacrud.known_keys()[0].key, "title")

    def test_every_offered_key_can_be_used(self):
        for choice in self.choices():
            with self.subTest(key=choice.key):
                md = Metadata()
                scope, key = parse_key(choice.key)
                md.set(key, ["x"], scope)

    def test_describe_key(self):
        creator = "An entity primarily responsible for making the resource."
        for raw, label, definition, single in [
            ("dc:creator", "Creator", creator, False),
            ("author", "Creator", "Short for dc:creator.  " + creator, False),
            ("Author", "Creator", "Short for dc:creator.  " + creator, False),
            ("dc:title", "Title", "A name given to the resource.", True),
            ("column[air_temp].dc:title", "Title", "A name given to the resource.", True),
            ("csvw:datatype", "datatype", None, False),
            ("qudt:hasUnit", "unit", None, False),
        ]:
            with self.subTest(raw=raw):
                found = metacrud.describe_key(raw)
                self.assertEqual((found.label, found.single), (label, single))
                if definition is not None:
                    self.assertEqual(found.definition, definition)
        for raw in ("project", "acme:code", "dc:creater", "unit:DEG_C", "not a key", ""):
            with self.subTest(raw=raw):
                self.assertIsNone(metacrud.describe_key(raw))
        self.assertEqual(metacrud.describe_key("dc:title").description(),
                         "Title  A name given to the resource.  Holds one value.")
        # Where the vocabulary says what kind of value it expects, so does the description.
        for raw, kind, ending in [
            ("dcterms:created", "date", "Can hold several values.  Expects a date."),
            ("dcterms:license", "resource",
             "Can hold several values.  Expects a link to a resource."),
            ("dcterms:alternative", "text", "Can hold several values.  Expects text."),
            ("date", "date", "Can hold several values.  Expects a date."),
            ("column[a].dcterms:created", "date", "Can hold several values.  Expects a date."),
            ("dc:title", "", "Holds one value."),
            ("csvw:datatype", "", "Can hold several values."),
        ]:
            with self.subTest(raw=raw):
                found = metacrud.describe_key(raw)
                self.assertEqual(found.value, kind)
                self.assertTrue(found.description().endswith(ending), found.description())
        self.assertEqual({choice.value for choice in metacrud.known_keys()},
                         {"", "text", "date", "resource"})
        self.assertEqual(metacrud.KeyChoice("acme:code").description(),
                         "Can hold several values.")

    def test_complete_key(self):
        choices = self.choices()
        for typed, expected, matches in [
            ("dc:cre", "dc:creator", 1),
            ("DC:CRE", "dc:creator", 1),
            ("dc:creator", "dc:creator", 1),
            ("auth", "author", 1),
            ("dcterms:is", "dcterms:is", 7),
            ("dcterms:isR", "dcterms:isRe", 3),
            ("dcterms:accr", "dcterms:accrual", 3),
            ("column[air_temp].dc:de", "column[air_temp].dc:description", 1),
            ("column[a b].qudt:hasQ", "column[a b].qudt:hasQuantityKind", 1),
            ("column[a \\] b].dc:cov", "column[a \\] b].dc:coverage", 1),
            ("dc:", "dc:", 15),
            ("zzz", "zzz", 0),
            ("dc:zzz", "dc:zzz", 0),
            ("", "", len(choices)),
        ]:
            with self.subTest(typed=typed):
                result = metacrud.complete_key(typed, choices)
                self.assertEqual((result.text, len(result.matches)), (expected, matches))
        scoped = [metacrud.KeyChoice("column[air_temp].qudt:hasUnit"),
                  metacrud.KeyChoice("column[air_temp].dc:description")]
        self.assertEqual(metacrud.complete_key("col", scoped).text, "column[air_temp].")
        self.assertEqual(metacrud.complete_key("column[air_temp].q", scoped).text,
                         "column[air_temp].qudt:hasUnit")

    def test_suggest_key(self):
        for typed, expected in [
            ("dc:creater", "dc:creator"),
            ("dc:Creator", "dc:creator"),
            ("dc:license", "dcterms:license"),
            ("dcterms:licence", "dcterms:license"),
            ("csvw:titles", "csvw:title"),
            ("column[air_temp].dc:titel", "column[air_temp].dc:title"),
            ("contributer", "contributor"),
            ("titel", "title"),
            ("coverage", "dc:coverage"),
            ("license", "dcterms:license"),
            ("qudt:hasUnits", "qudt:hasUnit"),
            ("dc:creator", None),
            ("author", None),
            ("project", None),
            ("dc:zzzz", None),
            ("schema:name", None),
            ("acme:creater", None),
            ("local:title", None),
            ("", None),
        ]:
            with self.subTest(typed=typed):
                self.assertEqual(metacrud.suggest_key(typed), expected)

    def test_near_miss_notes(self):
        for typed, expected in [
            ("dc:creater", "dc:creater is not a dc term; did you mean dc:creator?"),
            ("dc:zzzz", "dc:zzzz is not a dc term (to list them: metacrud terms dc)"),
            ("contributer",
             "contributer is stored as local:contributer; did you mean contributor?"),
            ("column[a].coverage",
             "column[a].coverage is stored as column[a].local:coverage; "
             "did you mean column[a].dc:coverage?"),
            ("qudt:hasUnits", "qudt:hasUnits: did you mean qudt:hasUnit?"),
            ("dc:creator", None),
            ("project", None),
            ("schema:name", None),
        ]:
            with self.subTest(typed=typed):
                self.assertEqual(keys.near_miss_note(typed), expected)

    def test_unknown_prefix_error_suggests_a_close_prefix(self):
        md = Metadata()
        md.declare_prefix("acme", "http://acme.example/ns/")
        for key, expected in [
            ("dcterm:license", "unknown prefix 'dcterm': did you mean dcterms:license? "
                               "Otherwise declare it first, e.g. "
                               "metacrud prefix FILE dcterm=http://example.org/ns/"),
            ("acmee:code", "unknown prefix 'acmee': did you mean acme:code? Otherwise "
                           "declare it first, e.g. "
                           "metacrud prefix FILE acmee=http://example.org/ns/"),
            ("zzz:code", "unknown prefix 'zzz': declare it first, e.g. "
                         "metacrud prefix FILE zzz=http://example.org/ns/"),
        ]:
            with self.subTest(key=key):
                with self.assertRaises(MetacrudError) as caught:
                    md.set(key, ["x"])
                self.assertEqual(str(caught.exception), expected)

    def test_set_stores_a_near_miss_and_says_so(self):
        path = self.copy("sample.csv")
        code, out, err = self.run_cli("set", path, "dc:creater=Jane", "title=T",
                                      "contributer=Bob", "project=Apollo")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err.splitlines(), [
            "metacrud: note: dc:creater is not a dc term; did you mean dc:creator?",
            "metacrud: note: contributer is stored as local:contributer; "
            "did you mean contributor?",
        ])
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:creater"), ["Jane"])
        self.assertEqual(md.get("local:contributer"), ["Bob"])
        code, _, err = self.run_cli("add", path, "dc:creater=Bob", "dc:creater=Al")
        self.assertEqual(code, 0)
        self.assertEqual(len(err.splitlines()), 1)
        code, _, err = self.run_cli("set", path, "dc:creator=Jane")
        self.assertEqual((code, err), (0, ""))
        before = sha(path)
        code, _, err = self.run_cli("set", path, "dcterm:license=x")
        self.assertEqual(code, 2)
        self.assertIn("did you mean dcterms:license?", err)
        self.assertEqual(sha(path), before)

    def test_complete_words(self):
        path = self.csv_with_columns()
        parser = build_parser()
        for words, expected in [
            (["se"], ["set"]),
            (["l"], ["list", "ls"]),
            (["--v"], ["--version"]),
            (["set", ""], []),
            (["set", path, "dc:cre"], ["dc:creator="]),
            (["set", path, "DC:CRE"], ["dc:creator="]),
            (["add", path, "auth"], ["author="]),
            (["set", path, "--backup", "dc:cov"], ["dc:coverage="]),
            (["set", path, "--prefix", "a=http://a/", "dc:cov"], ["dc:coverage="]),
            (["set", path, "--prefix", "dc:cov"], []),
            (["set", path, "column[air_temp].q"],
             ["column[air_temp].qudt:hasUnit=", "column[air_temp].qudt:hasQuantityKind="]),
            (["set", path, "column[x].dcterms:lic"], ["column[x].dcterms:license="]),
            (["set", path, "dc:creator=Ja"], []),
            (["set", "no-such-file.csv", "dcterms:lic"], ["dcterms:license="]),
            (["set", path, "zzz"], []),
            (["get", path, "column[p"], ["column[pressure].dc:description"]),
            (["get", path, "dc:title", "dc"], []),
            (["delete", path, "dc:title", "col"],
             ["column[air_temp].qudt:hasUnit", "column[pressure].dc:description"]),
            (["rm", path, "dc:"], ["dc:title"]),
            (["get", "no-such-file.csv", ""], []),
            (["list", path, "--"], ["--flat", "--help", "--json", "--no-default", "--template"]),
            (["column", ""], []),
            (["column", path, ""], ["timestamp", "air_temp", "wind_speed", "pressure"]),
            (["column", path, "air"], ["air_temp"]),
            (["column", "no-such-file.csv", ""], []),
            (["column", path, "air_temp", ""], ["unit=", "kind=", "type=", "desc="]),
            (["column", path, "--backup", "air_temp", "unit=DEG_C", ""],
             ["kind=", "type=", "desc="]),
            (["column", path, "air_temp", "unit=DEG_C", "t"], ["type="]),
            (["column", path, "air_temp", "unit=DEG_F-PER-SEC"],
             ["unit=DEG_F-PER-SEC", "unit=DEG_F-PER-SEC2"]),
            (["column", path, "air_temp", "unit=deg_f"], []),
            (["column", path, "air_temp", "kind=AtmosphericP"], ["kind=AtmosphericPressure"]),
            (["column", path, "air_temp", "type=dec"], ["type=decimal"]),
            (["column", path, "air_temp", "desc=A"], []),
            (["column", path, "air_temp", "dc:type=dcmitype:Da"], ["dc:type=dcmitype:Dataset"]),
            (["set", path, "qudt:hasUnit=unit:DEG_F-PER-SEC"],
             ["qudt:hasUnit=unit:DEG_F-PER-SEC", "qudt:hasUnit=unit:DEG_F-PER-SEC2"]),
            (["add", path, "column[wind].qudt:hasQuantityKind=quantitykind:AtmosphericP"],
             ["column[wind].qudt:hasQuantityKind=quantitykind:AtmosphericPressure"]),
            (["set", path, "csvw:datatype=bo"], ["csvw:datatype=boolean"]),
            (["set", path, "type=dcmitype:Sof"], []),
            (["set", path, "dc:type=dcmitype:Sof"], ["dc:type=dcmitype:Software"]),
            (["set", path, "dc:format="], []),
            (["set", path, "nosuch:key=x"], []),
            (["columns", path, "--"], ["--help", "--json", "--sheet"]),
            (["set", path, "--json-form", ""], ["json-ld", "plain"]),
            (["set", path, "--xmp-form", ""], ["plain", "rdf"]),
            (["set", path, "--"], ["--backup", "--compact", "--force", "--help", "--json-form",
                                   "--no-compact", "--no-split",
                                   "--prefix", "--split", "--xmp-form"]),
            (["add", "--split", ",", path, "auth"], ["author="]),
            (["add", "--split", ""], []),
            (["list", path, "--template", ""], ["dublin-core"]),
            (["apply", path, "--template", "d"], ["dublin-core"]),
            (["export", path, "--format", ""], ["turtle", "rdfxml", "json", "lines"]),
            (["export", path, "--format", "j"], ["json"]),
            (["terms", ""], ["csvw", "dc", "dcmitype", "dcterms", "quantitykind", "unit"]),
            (["terms", "dc", ""], []),
            (["help", "s"], ["syntax"]),
            (["completion", ""], ["bash", "zsh", "powershell"]),
            (["list", ""], []),
            (["nosuch", ""], []),
            ([], []),
        ]:
            with self.subTest(words=words):
                self.assertEqual(completion.complete_words(words, parser), expected)

    def test_split_line(self):
        for line, expected in [
            ("metacrud set f.csv dc:cre", (["metacrud", "set", "f.csv", "dc:cre"], False)),
            ("metacrud set f.csv ", (["metacrud", "set", "f.csv", ""], False)),
            ('metacrud set "my file.csv" "column[a b].dc',
             (["metacrud", "set", "my file.csv", "column[a b].dc"], True)),
            ("metacrud set f.csv 'column[a].", (["metacrud", "set", "f.csv", "column[a]."], True)),
            ('metacrud set f.csv "', (["metacrud", "set", "f.csv", ""], True)),
            ("metacrud set my\\ file.csv t", (["metacrud", "set", "my file.csv", "t"], False)),
            ("", ([""], False)),
        ]:
            with self.subTest(line=line):
                self.assertEqual(completion.split_line(line), expected)

    def test_bash_line_gets_the_piece_after_the_last_word_break(self):
        # As a path is typed in bash, on Windows too: a backslash there is an escape.
        path = self.csv_with_columns().replace(os.sep, "/")
        parser = build_parser()
        for line, breaks, expected in [
            ("metacrud set %s dc:cre" % path, BASH_WORD_BREAKS, ["creator="]),
            ("metacrud set %s dc:cre" % path, " \t\n", ["dc:creator="]),
            ("metacrud set %s aut" % path, BASH_WORD_BREAKS, ["author="]),
            ('metacrud set %s "column[x].dcterms:lic' % path, BASH_WORD_BREAKS,
             ["column[x].dcterms:license="]),
            ("metacrud get %s column[p" % path, BASH_WORD_BREAKS,
             ["column[pressure].dc:description"]),
            ("metacrud get %s column[pressure].dc:d" % path, BASH_WORD_BREAKS, ["description"]),
            ("metacrud help ", BASH_WORD_BREAKS,
             ["syntax", "examples", "template", "config", "vocabulary", "licenses"]),
            ("metacrud se", BASH_WORD_BREAKS, ["set"]),
        ]:
            with self.subTest(line=line, breaks=breaks):
                self.assertEqual(completion.complete_bash_line(line, breaks, parser), expected)

    def test_complete_command_prints_candidates_and_never_fails(self):
        path = self.csv_with_columns()
        for argv, expected in [
            (["complete", "--", "set", path, "dc:cre"], "dc:creator=\n"),
            (["complete", "set", path, "dc:cre"], "dc:creator=\n"),
            (["complete", "--", "list", path, "--te"], "--template\n"),
            (["complete", "--bash-line", "metacrud set %s dc:cre" % path, BASH_WORD_BREAKS],
             "creator=\n"),
            (["complete", "--", "nosuch", "--x"], ""),
            (["complete"], ""),
            # A word not yet begun, as PowerShell asks for it.
            (["complete", "--new-word", "--", "help"],
             "syntax\nexamples\ntemplate\nconfig\nvocabulary\nlicenses\n"),
            (["complete", "--new-word", "help"], self.run_cli("complete", "--", "help", "")[1]),
            (["complete", "--new-word", "--"], self.run_cli("complete", "--", "")[1]),
        ]:
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli(*argv), (0, expected, ""))

    def test_completion_scripts(self):
        self.assertEqual(completion.shell_names(), ["bash", "zsh", "powershell"])
        for shell, expected in [
                ("bash", "complete -o default -F _metacrud_complete metacrud mcrud\n"),
                ("zsh", "#compdef metacrud mcrud\n"),
                ("powershell", "Register-ArgumentCompleter -Native -CommandName metacrud, "
                               "metacrud.cmd, mcrud, mcrud.cmd ")]:
            with self.subTest(shell=shell):
                script = metacrud.completion_script(shell)
                self.assertIn(expected, script)
                self.assertIn("metacrud complete", script)
                self.assertEqual(self.run_cli("completion", shell), (0, script, ""))
        with self.assertRaises(MetacrudError) as caught:
            metacrud.completion_script("fish")
        self.assertEqual(str(caught.exception),
                         "no completion script for 'fish' (shells: bash, zsh, powershell)")
        code, out, err = self.run_cli("completion", "fish")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no completion script for 'fish'", err)

    def command_on_path(self):
        """A folder holding a `metacrud` command that runs this source tree,
        and the same under its short name."""
        folder = os.path.join(self.dir, "bin")
        os.makedirs(folder, exist_ok=True)
        for name in ("metacrud", "mcrud"):
            command = os.path.join(folder, name)
            with open(command, "w", encoding="utf-8", newline="\n") as handle:
                handle.write('#!/bin/sh\nPYTHONPATH="%s" exec "%s" -m metacrud "$@"\n'
                             % (ROOT, sys.executable))
            os.chmod(command, 0o755)
        return dict(os.environ, PATH=folder + os.pathsep + os.environ["PATH"], HOME=self.dir)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "bash not available")
    def test_bash_script_completes_in_bash(self):
        path = self.csv_with_columns()
        script = ('eval "$(metacrud completion bash)"\n'
                  'COMP_LINE=$1; COMP_POINT=${#1}\n'
                  '_metacrud_complete 2>/dev/null\n'
                  'printf "%s\\n" "${COMPREPLY[@]}"\n'
                  'complete -p "${1%% *}"\n')
        registered = "complete -o default -F _metacrud_complete metacrud"
        short = "complete -o default -F _metacrud_complete mcrud"
        for line, expected in [
            ("metacrud set %s dc:cre" % path, ["creator=", registered]),
            ("metacrud set %s dcterms:isR" % path,
             ["isReferencedBy=", "isReplacedBy=", "isRequiredBy=", registered]),
            ('metacrud get %s "column[p' % path, ["column[pressure].dc:description", registered]),
            ("metacrud help s", ["syntax", registered]),
            ("mcrud help s", ["syntax", short]),
            ("mcrud set %s dc:cre" % path, ["creator=", short]),
        ]:
            with self.subTest(line=line):
                result = subprocess.run(["bash", "--norc", "--noprofile", "-c", script, "bash",
                                         line], env=self.command_on_path(), cwd=self.dir,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode("utf-8").splitlines(), expected)

    @unittest.skipUnless(os.name == "posix" and shutil.which("zsh"), "zsh not available")
    def test_zsh_script_loads_in_zsh(self):
        dump = os.path.join(self.dir, "zcompdump")
        script = ('autoload -Uz compinit && compinit -u -d "$1" && '
                  'eval "$(metacrud completion zsh)" && '
                  'print -r -- "$_comps[metacrud] $_comps[mcrud]"')
        result = subprocess.run(["zsh", "-f", "-c", script, "zsh", dump],
                                env=self.command_on_path(), cwd=self.dir,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode("utf-8"), "_metacrud _metacrud\n")

    # Loads the completion script, then asks for what Tab would offer at the
    # end of each line it is given, and prints the offers of each on a line.
    POWERSHELL_SCRIPT = (
        "metacrud completion powershell | Out-String | Invoke-Expression\n"
        "foreach ($line in $args) {\n"
        "    $found = [System.Management.Automation.CommandCompletion]::CompleteInput(\n"
        "        $line, $line.Length, $null)\n"
        "    ($found.CompletionMatches | ForEach-Object { $_.CompletionText }) -join '|'\n"
        "}\n")

    def powershell_environment(self):
        """An environment with a metacrud command that runs this source tree,
        and the same under its short name: on Windows a metacrud.cmd and a
        mcrud.cmd, as the installer makes them."""
        if os.name != "nt":
            return self.command_on_path()
        folder = os.path.join(self.dir, "bin")
        os.makedirs(folder, exist_ok=True)
        for name in ("metacrud.cmd", "mcrud.cmd"):
            with open(os.path.join(folder, name), "w", encoding="utf-8",
                      newline="\r\n") as handle:
                handle.write('@echo off\n"%s" -m metacrud %%*\n' % sys.executable)
        return dict(os.environ, PATH=folder + os.pathsep + os.environ["PATH"], PYTHONPATH=ROOT)

    def test_powershell_script_completes_in_powershell(self):
        """Windows PowerShell 5.1 and PowerShell 7 offer what metacrud itself offers."""
        shells = [shell for shell in ("powershell", "pwsh") if shutil.which(shell)]
        if not shells:
            self.skipTest("PowerShell not available")
        path = self.csv_with_columns()
        cases = [("metacrud se", ["se"]),
                 ("metacrud help ", ["help", ""]),
                 ("metacrud list --fl", ["list", "--fl"]),
                 ("metacrud set '%s' dc:cre" % path, ["set", path, "dc:cre"]),
                 ("metacrud get '%s' column[p" % path, ["get", path, "column[p"]),
                 ("metacrud set '%s' " % path, ["set", path, ""]),
                 ("mcrud se", ["se"]),
                 ("mcrud set '%s' dc:cre" % path, ["set", path, "dc:cre"])]
        script = os.path.join(self.dir, "complete.ps1")
        wb(script, self.POWERSHELL_SCRIPT.encode("utf-8"))
        expected = ["|".join(self.run_cli("complete", "--", *words)[1].splitlines())
                    for _, words in cases]
        for shell in shells:
            with self.subTest(shell=shell):
                result = subprocess.run(
                    [shutil.which(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                     "Bypass", "-File", script] + [line for line, _ in cases],
                    env=self.powershell_environment(), cwd=self.dir, capture_output=True,
                    timeout=300)
                self.assertEqual(result.returncode, 0, result.stderr)
                offered = result.stdout.decode("utf-8").splitlines()
                for (line, _), offers, wanted in zip(cases, offered, expected):
                    with self.subTest(shell=shell, line=line):
                        self.assertEqual(offers, wanted)
                self.assertEqual(len(offered), len(cases), result.stdout)


class CheckTests(Base):
    """Checking a file: what counts as a slip, how it is printed and the exit status."""

    HEADER = ["timestamp", "air_temp", "wind_speed", "pressure"]
    COLUMN = ("column", "air_temp")
    UNIT = "qudt:hasUnit"
    KIND = "qudt:hasQuantityKind"

    def metadata(self, entries):
        """Metadata holding (key, values, scope) entries, with the prefix ex declared."""
        md = Metadata()
        md.declare_prefix("ex", "http://example.org/ns#")
        for key, values, scope in entries:
            md.set(key, values, scope)
        return md

    def found(self, md, template=None, header=None, config=None):
        return [(finding.severity, finding.subject(), finding.message)
                for finding in metacrud.find_problems(md, template, header, config)]

    def tagged(self, name="sample.csv"):
        """A file with every Dublin Core field set and one column described correctly."""
        path = self.copy(name)
        md = Metadata()
        for field in load_template().fields:
            md.set(field.key, ["dcmitype:Dataset" if field.key == "dc:type" else "Something"])
        md.set(self.UNIT, ["unit:DEG_C"], self.COLUMN)
        md.set(self.KIND, ["quantitykind:Temperature"], self.COLUMN)
        md.set("csvw:datatype", ["decimal"], self.COLUMN)
        md.set("local:project", ["Apollo"])
        metacrud.write(path, md)
        return path

    def test_each_kind_of_finding(self):
        for label, entries, expected in [
            ("key its vocabulary lacks", [("dc:titel", ["A"], None)],
             [("warning", "dc:titel", "not a dc term; did you mean dc:title?")]),
            ("key like nothing", [("dc:zzzzqq", ["A"], None)],
             [("warning", "dc:zzzzqq", "not a dc term")]),
            ("key close to a well-known one", [("qudt:hasUnitt", ["A"], None)],
             [("warning", "qudt:hasUnitt", "did you mean qudt:hasUnit?")]),
            ("key of a column", [("dc:creater", ["A"], self.COLUMN)],
             [("warning", "column[air_temp].dc:creater",
               "not a dc term; did you mean column[air_temp].dc:creator?")]),
            ("key with two values is said once", [("dc:creater", ["A", "B"], None)],
             [("warning", "dc:creater", "not a dc term; did you mean dc:creator?")]),
            ("value not on the list", [("dc:type", ["Datset"], None)],
             [("warning", "dc:type",
               "Datset not a dcmitype term; did you mean dcmitype:Dataset?")]),
            ("data type not on the list", [("csvw:datatype", ["strng"], self.COLUMN)],
             [("warning", "column[air_temp].csvw:datatype",
               "strng not a listed value; did you mean string?")]),
            ("unit that is not a term", [(self.UNIT, ["unit:DEGC"], self.COLUMN)],
             [("error", "column[air_temp].qudt:hasUnit",
               "unit:DEGC not a unit term; did you mean unit:DEG_C?")]),
            ("unit without its prefix", [(self.UNIT, ["DEG_C"], None)],
             [("error", "qudt:hasUnit", "DEG_C not a unit term; did you mean unit:DEG_C?")]),
            ("kind that is not a term", [(self.KIND, ["quantitykind:Temprature"], None)],
             [("error", "qudt:hasQuantityKind", "quantitykind:Temprature not a quantitykind "
               "term; did you mean quantitykind:Temperature?")]),
            ("unit of another kind",
             [(self.UNIT, ["unit:M"], self.COLUMN), (self.KIND, ["quantitykind:Mass"], self.COLUMN)],
             [("error", "column[air_temp].qudt:hasUnit",
               "unit:M not a unit of quantitykind:Mass")]),
            ("unit and kind of different parts are not compared",
             [(self.UNIT, ["unit:M"], self.COLUMN), (self.KIND, ["quantitykind:Mass"], None)],
             []),
            ("unit of one of two kinds",
             [(self.UNIT, ["unit:M"], None),
              (self.KIND, ["quantitykind:Mass", "quantitykind:Length"], None)], []),
            ("kind no unit names", [(self.UNIT, ["unit:PA"], None),
                                    (self.KIND, ["quantitykind:Pressure"], None)], []),
            ("keys and values nothing is known about",
             [("local:project", ["Apollo"], None), ("ex:custom", ["x"], None),
              ("schema:name", ["x"], None), ("dc:title", ["Any text"], None),
              ("dc:type", ["dcmitype:Dataset"], None), ("csvw:datatype", ["decimal"], None),
              (self.UNIT, ["unit:DEG_C"], self.COLUMN),
              (self.KIND, ["quantitykind:Temperature"], self.COLUMN)], []),
        ]:
            with self.subTest(label):
                self.assertEqual(self.found(self.metadata(entries)), expected)

    def test_unit_fits_kind(self):
        for unit, kind, expected in [
            ("unit:DEG_C", "quantitykind:Temperature", True),
            ("unit:DEG_C", "Temperature", True),
            ("unit:M", "quantitykind:Mass", False),
            # QUDT gives this unit Velocity, not Speed; units of speed share Velocity.
            ("unit:KiloM-PER-HR", "quantitykind:Speed", True),
            ("unit:HectoPA", "quantitykind:Temperature", False),
            ("unit:PA", "quantitykind:Pressure", None),
            ("unit:M", "quantitykind:Depth", None),
            ("unit:NoSuchUnit", "quantitykind:Mass", None),
            ("unit:M", "quantitykind:NoSuchKind", None),
            ("M", "quantitykind:Mass", None),
        ]:
            with self.subTest(unit=unit, kind=kind):
                self.assertIs(metacrud.unit_fits_kind(unit, kind), expected)

    def test_columns_are_checked_against_the_header(self):
        md = self.metadata([("dc:description", ["A slip"], ("column", "air_tmp")),
                            ("dc:description", ["Another"], ("column", "depth")),
                            ("dc:description", ["Fine"], self.COLUMN)])
        self.assertEqual(self.found(md, header=self.HEADER), [
            ("error", "column[air_tmp]", "not a column in the header; did you mean air_temp?"),
            ("error", "column[depth]", "not a column in the header"),
        ])
        # Without a header row to compare with, nothing is said.
        self.assertEqual(self.found(md), [])

    def test_template_fields_that_are_not_set(self):
        md = self.metadata([("dc:title", ["A title"], None)])
        team = Template.from_lines("team.template", [
            "@title Team", "dc:title", "dc:publisher", "column[air_temp].csvw:datatype"])
        self.assertEqual(self.found(md, team), [
            ("warning", "dc:publisher", "not set (template Team)"),
            ("warning", "column[air_temp].csvw:datatype", "not set (template Team)"),
        ])
        both = metacrud.combine_templates([load_template(), team])
        found = self.found(md, both)
        self.assertEqual(len(found), 15)
        self.assertEqual(found[0], ("warning", "dc:creator", "not set (template dublin-core)"))
        # A field of both templates is under the first that lists it.
        self.assertIn(("warning", "dc:publisher", "not set (template dublin-core)"), found)
        self.assertEqual(found[-1], ("warning", "column[air_temp].csvw:datatype",
                                     "not set (template Team)"))

    def test_local_vocabulary_is_checked_too(self):
        folder = os.path.join(self.dir, "vocabularies", "lab")
        os.makedirs(folder)
        with open(os.path.join(folder, "lab.json"), "w", encoding="utf-8", newline="") as handle:
            json.dump({"namespace": "http://example.org/lab/",
                       "terms": [{"name": "batch"}, {"name": "method"},
                                 {"name": "Titration"}, {"name": "Assay"}],
                       "keys": ["batch", "method"],
                       "values": {"lab:method": ["Titration", "Assay"]}}, handle)
        config = metacrud.Config(vocabulary_folders=(os.path.dirname(folder),))
        md = Metadata()
        md.declare_prefix("lab", "http://example.org/lab/")
        md.set("lab:batc", ["7"])
        md.set("lab:method", ["lab:Titratoin"])
        md.set("lab:batch", ["8"])
        self.assertEqual(self.found(md, config=config), [
            ("warning", "lab:batc", "not a lab term; did you mean lab:batch?"),
            ("warning", "lab:method",
             "lab:Titratoin not a lab term; did you mean lab:Titration?"),
        ])
        # Without that vocabulary nothing is known about the prefix.
        self.assertEqual(self.found(md), [])

    def test_finding_knows_which_entries_it_is_about(self):
        md = self.metadata([("dc:type", ["Datset", "dcmitype:Image"], None),
                            ("dc:description", ["x"], ("column", "depth"))])
        value, column = metacrud.find_problems(md, header=self.HEADER)
        self.assertEqual([value.is_about(entry) for entry in md.entries], [True, False, False])
        self.assertEqual([column.is_about(entry) for entry in md.entries], [False, False, True])
        self.assertEqual(column.line("a.csv"),
                         "a.csv: column[depth]: error: not a column in the header")

    def test_check_says_nothing_about_a_correctly_tagged_file(self):
        path = self.tagged()
        before = sha(path)
        self.assertEqual(metacrud.check(path), [])
        self.assertEqual(self.run_cli("check", path), (0, "", ""))
        self.assertEqual(self.run_cli("check", "--strict", path), (0, "", ""))
        self.assertEqual(sha(path), before)

    def test_check_prints_a_line_for_each_finding(self):
        path = self.tagged()
        self.run_cli("set", path, "dc:creater=Jane", "column[air_temp].qudt:hasUnit=unit:M",
                     "column[depth].dc:description=Depth")
        self.run_cli("delete", path, "dc:rights")
        before = sha(path)
        code, out, err = self.run_cli("check", path)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines(), [line % path for line in (
            "%s: dc:creater: warning: not a dc term; did you mean dc:creator?",
            "%s: column[air_temp].qudt:hasUnit: error: unit:M not a unit of "
            "quantitykind:Temperature",
            "%s: column[depth]: error: not a column in the header",
            "%s: dc:rights: warning: not set (template dublin-core)",
        )])
        self.assertEqual([finding.line(path) for finding in metacrud.check(path)],
                         out.splitlines())
        self.assertEqual(sha(path), before)

    def test_check_exit_status(self):
        path = self.tagged()
        self.run_cli("set", path, "dc:creater=Jane")
        warning = "%s: dc:creater: warning: not a dc term; did you mean dc:creator?\n" % path
        self.assertEqual(self.run_cli("check", path), (0, warning, ""))
        self.assertEqual(self.run_cli("check", "--strict", path), (1, warning, ""))
        # A template field left out is a warning: nothing requires it.
        self.run_cli("delete", path, "dc:rights")
        code, out, _ = self.run_cli("check", path)
        self.assertEqual(code, 0)
        self.assertIn("%s: dc:rights: warning: not set (template dublin-core)\n" % path, out)
        self.assertEqual(self.run_cli("check", "--strict", path)[0], 1)
        # An error fails the check without --strict.
        self.run_cli("set", path, "qudt:hasUnit=unit:NoSuchUnit")
        code, out, _ = self.run_cli("check", path)
        self.assertEqual(code, 1)
        self.assertIn(": qudt:hasUnit: error: ", out)
        self.run_cli("delete", path, "qudt:hasUnit")
        # No template at all: only the keys, values and columns are checked.
        self.assertEqual(self.run_cli("check", "--no-default", path), (0, warning, ""))

    def test_check_uses_the_templates_named(self):
        path = self.tagged()
        team = os.path.join(self.dir, "team.template")
        with open(team, "w", encoding="utf-8", newline="") as handle:
            handle.write("@title Team\ndc:title\ndcterms:license\n")
        wanted = "%s: dcterms:license: warning: not set (template Team)\n" % path
        self.assertEqual(self.run_cli("check", path, "--template", team), (0, wanted, ""))
        self.assertEqual(self.run_cli("check", path, "--template", team, "--no-default"),
                         (0, wanted, ""))
        self.assertEqual(self.run_cli("check", path, "--template", team, "--strict"),
                         (1, wanted, ""))
        self.assertEqual(metacrud.check(path, [team], include_default=False)[0].line(path) + "\n",
                         wanted)
        code, out, err = self.run_cli("check", path, "--template", "no-such-template")
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("metacrud: "))

    def test_check_goes_on_past_a_file_it_cannot_read(self):
        good = self.tagged()
        self.run_cli("set", good, "dc:creater=Jane")
        gone = os.path.join(self.dir, "gone.csv")
        odd = os.path.join(self.dir, "data.zzz")
        wb(odd, b"\x00\x01\x02")
        code, out, err = self.run_cli("check", gone, odd, good)
        self.assertEqual(code, 2)
        self.assertEqual(out, "%s: dc:creater: warning: not a dc term; did you mean "
                              "dc:creator?\n" % good)
        lines = err.splitlines()
        self.assertEqual(lines[0], "metacrud: %s: no such file" % gone)
        self.assertEqual(len(lines), 2)
        self.assertIn(odd, lines[1])

    def test_check_reads_other_kinds_of_file(self):
        for name in ("sample.txt", "sample.md", "sample.py"):
            path = self.copy(name)
            with self.subTest(name=name):
                self.run_cli("set", path, "dc:creater=Jane",
                             "column[depth].dc:description=Depth")
                code, out, _ = self.run_cli("check", "--no-default", path)
                # Only a table has a header row to compare columns with.
                self.assertEqual((code, out), (
                    0, "%s: dc:creater: warning: not a dc term; did you mean "
                       "dc:creator?\n" % path))


class WindowLogicTests(Base):
    """The window's editing logic, which needs neither Tkinter nor a display."""

    def open(self, name="sample.csv"):
        path = self.copy(name)
        metacrud.write(path, self.sample_metadata())
        editor = gui.MetadataEditor()
        editor.load(path)
        return path, editor

    def sample_metadata(self):
        md = Metadata()
        md.set("dc:title", ["A title"])
        md.set("dc:creator", ["Jane Doe", "Bob Roe"])
        md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "air_temp"))
        return md

    def test_nothing_open(self):
        editor = gui.MetadataEditor()
        self.assertEqual(editor.rows(), [])
        self.assertEqual(editor.title(), "File metadata")
        self.assertFalse(editor.dirty)

    def test_load_shows_rows_storage_and_title(self):
        path, editor = self.open()
        self.assertEqual(editor.rows(), [
            ("dc:title", "A title"),
            ("dc:creator", "Jane Doe"),
            ("dc:creator", "Bob Roe"),
            ("column[air_temp].qudt:hasUnit", "unit:DEG_C"),
        ])
        self.assertEqual(editor.storage, metacrud.handler_for(path).storage)
        self.assertEqual(editor.title(), "sample.csv - File metadata")
        self.assertFalse(editor.dirty)

    def test_changes_mark_the_file_unsaved_until_reloaded(self):
        path, editor = self.open()
        editor.add("project", "Apollo")
        self.assertTrue(editor.dirty)
        self.assertEqual(editor.title(), "*sample.csv - File metadata")
        self.assertEqual(metacrud.read(path).get("local:project"), [])
        editor.save()
        editor.load(path)
        self.assertFalse(editor.dirty)
        self.assertEqual(metacrud.read(path).get("local:project"), ["Apollo"])

    def test_add_accepts_aliases_and_scoped_keys(self):
        _, editor = self.open()
        editor.add("summary", "Line one\nLine two")
        editor.add("column[wind].qudt:hasUnit", "unit:M-PER-SEC")
        self.assertEqual(editor.md.get("dc:description"), ["Line one\nLine two"])
        self.assertEqual(editor.md.get("qudt:hasUnit", ("column", "wind")), ["unit:M-PER-SEC"])
        self.assertIn(("dc:description", "Line one / Line two"), editor.rows())

    def test_a_refused_key_changes_nothing(self):
        _, editor = self.open()
        before = editor.rows()
        with self.assertRaises(MetacrudError):
            editor.add("acme:code", "7")
        self.assertEqual(editor.rows(), before)
        self.assertFalse(editor.dirty)

    def test_edit_changes_only_the_chosen_row(self):
        _, editor = self.open()
        editor.edit(2, "Robert Roe")
        self.assertEqual(editor.md.get("dc:creator"), ["Jane Doe", "Robert Roe"])
        editor.edit(3, "unit:K")
        self.assertEqual(editor.md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:K"])
        self.assertEqual(editor.md.get("dc:title"), ["A title"])
        self.assertTrue(editor.dirty)

    def test_delete_and_clear(self):
        path, editor = self.open()
        editor.delete(1)
        self.assertEqual(editor.md.get("dc:creator"), ["Bob Roe"])
        self.assertTrue(editor.dirty)
        editor.clear()
        self.assertEqual(editor.rows(), [])
        editor.save()
        self.assertEqual(metacrud.read(path).entries, [])

    def test_a_failed_load_keeps_the_open_file(self):
        path, editor = self.open()
        editor.add("project", "Apollo")
        for bad in (os.path.join(self.dir, "missing.csv"), self.copy("sample.csv", "x.unknownext")):
            with self.subTest(file=os.path.basename(bad)):
                with self.assertRaises((MetacrudError, OSError)):
                    editor.load(bad)
                self.assertEqual(editor.path, path)
                self.assertTrue(editor.dirty)

    def test_debug_timer_prints_only_when_enabled(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    gui.StepTimer(enabled).log("step")
                self.assertEqual("step" in err.getvalue(), enabled)

    def test_missing_tkinter_is_explained(self):
        script = ("import sys; sys.modules['tkinter'] = None; "
                  "from metacrud import gui; sys.exit(gui.main())")
        done = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 3)
        self.assertIn(b"needs Tkinter", done.stderr)
        self.assertIn(b"command line", done.stderr)

    def test_help_buttons_cover_every_help_topic(self):
        self.assertEqual([topic for topic, _ in gui.HELP_BUTTONS],
                         [topic for topic, _ in metacrud.help_topics()])
        self.assertEqual(len({label for _, label in gui.HELP_BUTTONS}), len(gui.HELP_BUTTONS))

    def test_key_list_narrows_as_the_key_is_typed(self):
        _, editor = self.open()
        choices = editor.key_choices()
        self.assertEqual(choices, metacrud.known_keys(editor.template, editor.md))
        self.assertEqual(gui.filter_choices("", choices), choices)
        for typed, expected in [
            ("dc:cov", ["dc:coverage"]),
            ("DC:COV", ["dc:coverage"]),
            ("creat", ["dc:creator", "author", "creator", "dcterms:created",
                       "dcterms:creator"]),
            ("column[pressure].dc:cov", ["dc:coverage"]),
            ("  dc:cov ", ["dc:coverage"]),
            ("acme:thing", []),
        ]:
            with self.subTest(typed=typed):
                self.assertEqual([c.key for c in gui.filter_choices(typed, choices)], expected)
        groups = gui.grouped_choices(choices)
        self.assertEqual([name for name, _ in groups], [
            metacrud.load_vocabulary("dc").title, "Short names", "DCMI Metadata Terms",
            "CSVW Namespace Vocabulary Terms", "QUDT", "XMP Rights Management",
            "In this file"])
        self.assertEqual(sum(len(members) for _, members in groups), len(choices))
        self.assertEqual([c.key for c in groups[-1][1]], ["column[air_temp].qudt:hasUnit"])

    def test_row_descriptions(self):
        path = self.copy("sample.csv")
        md = self.sample_metadata()
        md.set("dcterms:created", ["2026-01-01"])
        md.set("local:project", ["Apollo"])
        metacrud.write(path, md)
        editor = gui.MetadataEditor(Template.from_lines("team", [
            "dc:title", "dc:rights", "column[air_temp].csvw:datatype", "local:reviewed"]))
        self.assertEqual(editor.row_description("0"), "")
        editor.load(path)
        creator = ("Creator  An entity primarily responsible for making the resource.  "
                   "Can hold several values.")
        for row, expected in [
            ("0", "Title  A name given to the resource.  Holds one value."),
            ("1", creator),
            ("2", creator),
            ("3", metacrud.describe_key("qudt:hasUnit").description()),
            ("4", "Date Created  Date of creation of the resource.  Can hold several values.  "
                  "Expects a date."),
            ("5", ""),
            ("6", ""),
            ("missing:0", metacrud.describe_key("dc:rights").description()),
            ("missing:1", metacrud.describe_key("csvw:datatype").description()),
            ("missing:2", ""),
            ("missing:3", ""),
            ("missing:", ""),
            ("nonsense", ""),
            ("", ""),
        ]:
            with self.subTest(row=row):
                self.assertEqual(editor.row_description(row), expected)
        self.assertEqual([key for key, _ in editor.rows()][3], "column[air_temp].qudt:hasUnit")
        self.assertTrue(editor.row_description("missing:0").startswith("Rights  "))

    def test_window_describes_rows_on_hover_and_selection(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path = self.copy("sample.csv")
        md = self.sample_metadata()
        md.set("local:project", ["Apollo"])
        metacrud.write(path, md)
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template())
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        title = "Title  A name given to the resource.  Holds one value."
        self.assertEqual(app.described.get(), "")
        # The selected row is described at the bottom of the window.
        for row, expected in [("0", title), ("4", ""),
                              ("missing:0", "Subject  The topic of the resource.  "
                                            "Can hold several values.")]:
            with self.subTest(row=row):
                app.tree.selection_set(row)
                app.update()
                self.assertEqual(app.described.get(), expected)
        # Resting the pointer on a row shows the same words in a tooltip, after a pause.
        # From here the test tells the tooltip where the pointer is, and lets Tk
        # do only its own work: the real pointer's events would take it away.
        tooltip = app.tooltip
        self.assertFalse(tooltip.visible())
        self.assertTrue(app.tree.bind("<Motion>"))
        tooltip.over_row("0")
        app.update_idletasks()
        self.assertEqual(tooltip.row, "0")
        self.assertFalse(tooltip.visible())
        self.assertIsNotNone(tooltip.pending)
        tooltip.show()
        app.update_idletasks()
        self.assertTrue(tooltip.visible())
        self.assertIsNone(tooltip.pending)
        self.assertEqual(tooltip.text.get(), title)
        # Moving within the row leaves it up; moving to another row takes it away.
        tooltip.over_row("0")
        app.update_idletasks()
        self.assertTrue(tooltip.visible())
        tooltip.over_row("4")
        app.update_idletasks()
        self.assertFalse(tooltip.visible())
        self.assertEqual(tooltip.row, "4")
        # A key nothing is known about shows no tooltip.
        tooltip.show()
        app.update_idletasks()
        self.assertFalse(tooltip.visible())
        # Changing the table takes the tooltip away, and nothing is left waiting.
        tooltip.row = "0"
        tooltip.show()
        app.update_idletasks()
        self.assertTrue(tooltip.visible())
        app.tree.selection_set("1")
        app.delete()
        app.update_idletasks()
        self.assertFalse(tooltip.visible())
        self.assertIsNone(tooltip.pending)
        # A dialog that closes while a note is waiting leaves nothing to be called.
        dialog = gui_window.EntryDialog(app, app.timer, "Add metadata",
                                        choices=app.editor.key_choices())
        note = dialog.description_note
        note.show_soon()
        self.assertIsNotNone(note.pending)
        dialog.destroy()
        self.assertIsNone(note.pending)

    def test_tab_completes_then_steps_through_the_matches(self):
        _, editor = self.open()
        choices = editor.key_choices()
        for typed, presses in [
            ("dc:cre", ["dc:creator", None, None]),
            ("dcterms:isR", ["dcterms:isRe", "dcterms:isReferencedBy", "dcterms:isReplacedBy",
                             "dcterms:isRequiredBy", "dcterms:isReferencedBy"]),
            ("dcterms:date", ["dcterms:dateAccepted", "dcterms:dateCopyrighted",
                              "dcterms:dateSubmitted", "dcterms:date",
                              "dcterms:dateAccepted"]),
            ("column[a].dcterms:isRe", ["column[a].dcterms:isReferencedBy",
                                        "column[a].dcterms:isReplacedBy"]),
            ("zzz", [None, None]),
            ("acme:thing", [None]),
        ]:
            with self.subTest(typed=typed):
                completer = gui.KeyCompleter(choices)
                text, seen = typed, []
                for _ in presses:
                    result = completer.press(text)
                    seen.append(result)
                    text = result or text
                self.assertEqual(seen, presses)
        # The list keeps matching what was typed while Tab steps through the matches.
        completer = gui.KeyCompleter(choices)
        self.assertEqual(completer.listing_text("dcterms:isRe"), "dcterms:isRe")
        first = completer.press("dcterms:isRe")
        self.assertEqual(completer.listing_text(first), "dcterms:isRe")
        # Typing anything ends the stepping: the next Tab starts from the new text.
        self.assertEqual(completer.listing_text(first + "x"), first + "x")
        self.assertEqual(completer.press("dc:cov"), "dc:coverage")

    def test_picked_key_keeps_a_typed_scope(self):
        coverage = metacrud.KeyChoice("dc:coverage")
        scoped = metacrud.KeyChoice("column[a].dc:title")
        for typed, choice, expected in [
            ("", coverage, "dc:coverage"),
            ("dc:cr", coverage, "dc:coverage"),
            ("column[air_temp].cov", coverage, "column[air_temp].dc:coverage"),
            ("column[air_temp].", scoped, "column[a].dc:title"),
        ]:
            with self.subTest(typed=typed):
                self.assertEqual(gui.picked_key(typed, choice), expected)

    def test_key_description(self):
        _, editor = self.open()
        choices = editor.key_choices()
        for typed, expected in [
            ("", ""),
            ("dc:title", "Title  A name given to the resource.  Holds one value."),
            ("dc:cov", "Press Tab for dc:coverage."),
            ("dcterms:is", "7 known keys start with this. Press Tab to complete it as far "
                           "as they agree, and again to step through them."),
            ("dc:creater", "dc:creater is not a dc term; did you mean dc:creator?"),
            ("acme:thing", ""),
            ("project", ""),
        ]:
            with self.subTest(typed=typed):
                self.assertEqual(gui.key_description(typed, choices), expected)
        self.assertEqual(gui.key_description("dc:cov"),
                         "dc:cov is not a dc term (to list them: metacrud terms dc)")

    def listed_keys(self, dialog):
        return [dialog.key_list.item(row, "text")
                for group in dialog.key_list.get_children()
                for row in dialog.key_list.get_children(group)]

    def focus_asked(self, dialog, action):
        """Which boxes of a dialog an action sends the cursor to: key, list, value.

        Read from what the dialog asks for, not from the display, which hands
        the keyboard to a test window when it likes or not at all.
        """
        with mock.patch.object(dialog.key_entry, "focus_set") as key, \
                mock.patch.object(dialog.key_list, "focus_set") as listed, \
                mock.patch.object(dialog.text, "focus_set") as value:
            action()
        asked = (("key", key), ("list", listed), ("value", value))
        return [name for name, spy in asked if spy.called]

    def test_window_add_dialog_offers_completes_and_picks_keys(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path, _ = self.open()
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template())
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        choices = app.editor.key_choices()
        dialog = gui_window.EntryDialog(app, app.timer, "Add metadata", choices=choices)
        dialog.update()
        self.assertEqual(self.listed_keys(dialog), [choice.key for choice in choices])
        self.assertEqual(dialog.description.get(), "")
        # Typing narrows the list; Tab completes and never leaves the key box.
        dialog.key_var.set("dc:cov")
        self.assertEqual(self.listed_keys(dialog), ["dc:coverage"])
        self.assertEqual(dialog.description.get(), "Press Tab for dc:coverage.")
        for key in ("<Tab>", "<Return>"):
            self.assertTrue(dialog.key_entry.bind(key))
        self.assertEqual(dialog._complete(), "break")
        dialog.update()
        self.assertEqual(dialog.key_var.get(), "dc:coverage")
        self.assertTrue(dialog.description.get().startswith("Coverage  The spatial"))
        # With nothing left to complete it changes nothing and stays in the key box.
        self.assertEqual(self.focus_asked(dialog, dialog._complete), [])
        dialog.update()
        self.assertEqual(dialog.key_var.get(), "dc:coverage")
        # Several matches: Tab goes as far as they agree, then steps through them
        # and round again, while the list keeps showing all of them.
        dialog.key_var.set("dcterms:isR")
        stepped = []
        for _ in range(5):
            self.assertEqual(self.focus_asked(dialog, dialog._complete), [])
            dialog.update()
            stepped.append(dialog.key_var.get())
        self.assertEqual(stepped, ["dcterms:isRe", "dcterms:isReferencedBy",
                                   "dcterms:isReplacedBy", "dcterms:isRequiredBy",
                                   "dcterms:isReferencedBy"])
        self.assertEqual(self.listed_keys(dialog), ["dcterms:isReferencedBy",
                                                    "dcterms:isReplacedBy",
                                                    "dcterms:isRequiredBy"])
        self.assertEqual(dialog.key_list.item(dialog.key_list.selection()[0], "text"),
                         "dcterms:isReferencedBy")
        self.assertTrue(dialog.description.get().startswith("Is Referenced By  "))
        # Enter in the key box goes on to the value.
        self.assertEqual(self.focus_asked(dialog, dialog._to_value), ["value"])
        # A key can be picked from the list without typing its name.
        dialog.key_var.set("")
        self.assertEqual(self.focus_asked(dialog, dialog._enter_list), ["list"])
        dialog.update()
        self.assertEqual(dialog.description.get(),
                         "Title  A name given to the resource.  Holds one value.")
        self.assertEqual(self.focus_asked(dialog, dialog._pick), ["value"])
        dialog.update()
        self.assertEqual(dialog.key_var.get(), "dc:title")
        # Anything else can still be typed by hand.
        dialog.key_var.set("project")
        self.assertEqual(self.listed_keys(dialog), [])
        self.assertEqual(dialog.description.get(), "")
        dialog.key_var.set("dc:creater")
        self.assertEqual(dialog.description.get(),
                         "dc:creater is not a dc term; did you mean dc:creator?")
        dialog.text.insert("1.0", "Jane")
        dialog._ok()
        self.assertEqual(dialog.result, ("dc:creater", "Jane"))
        app.editor.add(*dialog.result)
        self.assertEqual(app.editor.md.get("dc:creater"), ["Jane"])
        # Editing an existing entry shows what its key means and offers no list.
        edit = gui_window.EntryDialog(app, app.timer, "Edit metadata", "dc:title", "A title")
        edit.update()
        self.assertEqual(edit.description.get(),
                         "Title  A name given to the resource.  Holds one value.")
        self.assertTrue(edit.key_entry.instate(["readonly"]))
        self.assertFalse(hasattr(edit, "key_list"))
        edit.destroy()

    def test_window_help_button_shows_the_help(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path, _ = self.open()
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template())
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        self.assertIsNone(app.help_window)
        app.show_help()
        app.update()
        window = app.help_window
        self.assertEqual(window.title(), "metacrud help")
        self.assertEqual(window.text.get("1.0", "end-1c"), metacrud.help_text("syntax"))
        self.assertEqual(str(window.text.cget("state")), "disabled")
        for topic, _ in gui.HELP_BUTTONS:
            with self.subTest(topic=topic):
                window.show(topic)
                self.assertEqual(window.text.get("1.0", "end-1c"), metacrud.help_text(topic))
        # Asking again brings the same window forward; it does not open a second one.
        app.show_help()
        self.assertIs(app.help_window, window)
        # The help stays out of the way of editing: nothing is marked as changed.
        self.assertEqual(app.title(), "sample.csv - File metadata")
        window.destroy()
        app.update()
        app.show_help()
        self.assertIsNot(app.help_window, window)
        self.assertTrue(app.help_window.winfo_exists())

    def test_window_shows_and_edits_a_file(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path, _ = self.open()
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template())
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        self.assertEqual(app.title(), "sample.csv - File metadata")
        self.assertEqual(sorted(self.shown(app, self.stored_rows(app))),
                         sorted(app.editor.rows()))
        self.assertTrue(app.save_button.instate(["disabled"]))
        app.tree.selection_set("1")
        app.delete()
        self.assertEqual(app.title(), "*sample.csv - File metadata")
        self.assertEqual(len(self.stored_rows(app)), 3)
        self.assertTrue(app.save_button.instate(["!disabled"]))
        app.save()
        self.assertEqual(app.status.get(), "Saved.")
        self.assertEqual(app.title(), "sample.csv - File metadata")
        self.assertEqual(metacrud.read(path).get("dc:creator"), ["Bob Roe"])

    def table_rows(self, app):
        """Every row of the table of entries in order, each heading before its section's rows."""
        rows = []
        for row in app.tree.get_children():
            rows.append(row)
            rows.extend(app.tree.get_children(row))
        return rows

    def stored_rows(self, app):
        return [row for row in self.table_rows(app) if row.isdigit()]

    def by_key(self, editor, rows):
        """Rows as the window orders them: whole-file keys first, then by key, any case."""
        keys = {row: editor._row_key(row) for row in rows}
        return sorted(rows, key=lambda row: ("[" in keys[row].split(":")[0], keys[row].lower()))

    def shown(self, app, rows):
        return [tuple(app.tree.item(row, "values")) for row in rows]

    def test_views_offered_depend_on_the_file(self):
        self.assertEqual([name for name, _ in gui.VIEWS],
                         ["sectioned", "entries", "outline", "form"])
        editor = gui.MetadataEditor()
        self.assertEqual(editor.views(), gui.VIEWS[:2])
        self.assertEqual((editor.tabular, editor.header, editor.columns()), (False, [], []))
        self.assertEqual((editor.column_notes(), editor.outline()), ([], []))
        _, editor = self.open()
        self.assertTrue(editor.tabular)
        self.assertEqual(editor.views(), gui.VIEWS)
        self.assertEqual(editor.header, ["timestamp", "air_temp", "wind_speed", "pressure"])
        self.assertEqual([column.name for column in editor.columns()], editor.header)
        editor.load(self.copy("sample.txt"))
        self.assertEqual(editor.views(), gui.VIEWS[:2])
        self.assertEqual((editor.tabular, editor.header, editor.columns()), (False, [], []))

    def test_all_entries_lists_what_is_stored_and_sectioned_puts_it_under_headings(self):
        _, editor = self.open()
        stored = [str(index) for index in range(len(editor.md.entries))]
        self.assertTrue(stored)
        flat = editor.table_sections("entries")
        self.assertEqual(flat, [("", self.by_key(editor, stored))])
        keys = [editor._row_key(row) for row in flat[0][1]]
        # Whole-file keys come first, then those of columns; each run is in key order.
        whole = [key for key in keys if not key.startswith("column[")]
        self.assertEqual(keys, sorted(whole, key=str.lower)
                         + sorted((key for key in keys if key not in whole), key=str.lower))
        self.assertTrue(whole and len(whole) < len(keys))
        sectioned = editor.table_sections("sectioned")
        self.assertEqual(sectioned, editor.sections())
        self.assertTrue(all(heading for heading, _ in sectioned))
        rows = [row for _, rows in sectioned for row in rows]
        self.assertEqual(sorted(row for row in rows if row.isdigit()), sorted(stored))
        self.assertTrue(any(row.startswith(gui.MISSING_ROW) for row in rows))
        # The values of one key stay in the order they are stored.
        editor.add("dc:creator", "Zed, added last")
        editor.add("dc:creator", "Abe, added after Zed")
        creators = [editor.md.entries[int(row)].value
                    for row in editor.table_sections("entries")[0][1]
                    if editor.md.entries[int(row)].key == "dc:creator"]
        self.assertEqual(creators[-2:], ["Zed, added last", "Abe, added after Zed"])

    def test_a_view_is_named_by_the_words_on_its_button(self):
        from metacrud.config import WINDOW_VIEWS
        self.assertEqual(tuple(label.lower() for _, label in gui.VIEWS), WINDOW_VIEWS)
        self.assertEqual([gui.view_named(words) for words in WINDOW_VIEWS],
                         [name for name, _ in gui.VIEWS])
        self.assertEqual(gui.view_named("All Entries"), "entries")
        with self.assertRaises(MetacrudError):
            gui.view_named("grid")

    def test_column_boxes_change_the_metadata(self):
        path, editor = self.open()
        before = sha(path)
        unit, kind, datatype, description = [field.key for field in metacrud.COLUMN_FIELDS]
        flat = editor.rows()
        # Text equal to what the box shows changes nothing, in full or short.
        for text in ("DEG_C", " DEG_C ", "unit:DEG_C", ""):
            with self.subTest(unchanged=text):
                name = "air_temp" if text else "pressure"
                editor.set_column_value(name, unit, text)
                self.assertFalse(editor.dirty)
                self.assertEqual(editor.rows(), flat)
        editor.set_column_value("air_temp", kind, "Temperature")
        self.assertTrue(editor.dirty)
        editor.set_column_value("air_temp", description, " Air temperature at 2 m ")
        editor.set_column_value("pressure", unit, "unit:HectoPA")
        editor.set_column_value("pressure", datatype, "decimal")
        # Any other key of a column has a box too, and holds what is typed.
        editor.set_column_value("pressure", "dcterms:source", "Barometer 7")
        scope = ("column", "air_temp")
        self.assertEqual(editor.md.get("qudt:hasQuantityKind", scope),
                         ["quantitykind:Temperature"])
        self.assertEqual(editor.md.get("dc:description", scope), ["Air temperature at 2 m"])
        self.assertEqual(editor.md.get("qudt:hasUnit", ("column", "pressure")), ["unit:HectoPA"])
        by_name = {column.name: column for column in editor.columns()}
        self.assertEqual([prop.text(True) for prop in by_name["air_temp"].properties()],
                         ["DEG_C", "Temperature", "", "Air temperature at 2 m"])
        self.assertEqual([prop.text(False) for prop in by_name["air_temp"].properties()],
                         ["unit:DEG_C", "quantitykind:Temperature", "",
                          "Air temperature at 2 m"])
        self.assertEqual([(prop.key, prop.name(True), prop.text(True))
                          for prop in by_name["pressure"].properties()][-1],
                         ("dcterms:source", "dcterms:source", "Barometer 7"))
        # An emptied box removes the key.
        editor.set_column_value("pressure", datatype, "  ")
        editor.set_column_value("pressure", "dcterms:source", "")
        self.assertEqual(editor.md.get("csvw:datatype", ("column", "pressure")), [])
        self.assertEqual(by_name["pressure"].other_keys, ("dcterms:source",))
        self.assertEqual(editor.columns()[3].other_keys, ())
        # The flat rows are the same entries, with their full keys.
        self.assertEqual(editor.rows()[3:], [
            ("column[air_temp].qudt:hasUnit", "unit:DEG_C"),
            ("column[air_temp].qudt:hasQuantityKind", "quantitykind:Temperature"),
            ("column[air_temp].dc:description", "Air temperature at 2 m"),
            ("column[pressure].qudt:hasUnit", "unit:HectoPA"),
        ])
        self.assertEqual(sha(path), before)
        editor.save()
        self.assertEqual(metacrud.read(path).lines(), editor.md.lines())

    def test_column_notes_are_shown_and_never_stored(self):
        path, editor = self.open()
        unit = metacrud.COLUMN_FIELDS[0].key
        self.assertEqual(editor.column_notes(), [])
        editor.set_column_value("air_temp", unit, "DEGC")
        editor.add("column[air_tmp].dc:description", "A slip")
        self.assertEqual(editor.column_notes(), [
            "unit:DEGC is not a unit term; did you mean unit:DEG_C?",
            "air_tmp is not a column in the header row; did you mean air_temp?",
        ])
        self.assertEqual([(column.name, column.in_header) for column in editor.columns()][-1],
                         ("air_tmp", False))
        editor.save()
        with open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.assertIn("column[air_temp].qudt:hasUnit = unit:DEGC", text)
        self.assertNotIn("did you mean", text)
        editor.set_column_value("air_temp", unit, "DEG_C")
        editor.set_column_value("air_tmp", "dc:description", "")
        self.assertEqual(editor.column_notes(), [])

    def test_a_key_with_several_values_is_not_typed_over_in_a_box(self):
        _, editor = self.open()
        unit = metacrud.COLUMN_FIELDS[0].key
        editor.add("column[air_temp].qudt:hasUnit", "unit:K")
        editor.dirty = False
        for text in ("DEG_C, K", "unit:DEG_C, unit:K"):
            editor.set_column_value("air_temp", unit, text)
            self.assertFalse(editor.dirty)
        with self.assertRaises(MetacrudError) as caught:
            editor.set_column_value("air_temp", unit, "K")
        self.assertIn("several values", str(caught.exception))
        self.assertIn("Column outline", str(caught.exception))
        self.assertEqual(editor.md.get("qudt:hasUnit", ("column", "air_temp")),
                         ["unit:DEG_C", "unit:K"])

    def outline_lines(self, editor, name):
        """The lines under one column of the outline: row id, key and value."""
        rows = dict((column.name, rows) for column, rows in editor.outline())[name]
        return [(row.row_id, row.prop.key, row.value) for row in rows]

    def test_outline_lists_each_column_with_its_keys_beneath(self):
        _, editor = self.open()
        self.assertEqual([column.name for column, _ in editor.outline()], editor.header)
        # The usual fields are always listed; one with no value says so.
        self.assertEqual(self.outline_lines(editor, "air_temp"), [
            ("3", "qudt:hasUnit", "unit:DEG_C"),
            ("unset:1:qudt:hasQuantityKind", "qudt:hasQuantityKind", None),
            ("unset:1:csvw:datatype", "csvw:datatype", None),
            ("unset:1:dc:description", "dc:description", None),
        ])
        self.assertEqual(editor.unset_key("unset:1:csvw:datatype"),
                         "column[air_temp].csvw:datatype")
        self.assertEqual([editor.unset_key(row) for row in ("unset:9:csvw:datatype", "unset:x")],
                         ["", ""])
        self.assertEqual(editor.column_key_start("air_temp"), "column[air_temp].")
        # A line is described as the same key is in the table of all entries.
        self.assertEqual(editor.row_description("unset:1:csvw:datatype"),
                         editor.row_description("3").replace(
                             metacrud.describe_key("qudt:hasUnit").description(),
                             metacrud.describe_key("csvw:datatype").description()))
        self.assertEqual(editor.row_description("column:1"), "")
        # Any key can be added to a column; a usual field may be typed short.
        editor.add_in_columns("column[air_temp].qudt:hasQuantityKind", " Temperature ")
        editor.add_in_columns("column[air_temp].dcterms:source", "Sensor 4")
        editor.add_in_columns("column[air_temp].dcterms:source", "Sensor 5")
        editor.add_in_columns("dc:subject", "weather")
        self.assertTrue(editor.dirty)
        self.assertEqual(self.outline_lines(editor, "air_temp"), [
            ("3", "qudt:hasUnit", "unit:DEG_C"),
            ("4", "qudt:hasQuantityKind", "quantitykind:Temperature"),
            ("unset:1:csvw:datatype", "csvw:datatype", None),
            ("unset:1:dc:description", "dc:description", None),
            ("5", "dcterms:source", "Sensor 4"),
            ("6", "dcterms:source", "Sensor 5"),
        ])
        self.assertEqual(editor.md.get("dc:subject")[-1], "weather")
        editor.edit_in_columns(3, "K")
        editor.edit_in_columns(6, "Sensor 6")
        editor.delete(5)
        self.assertEqual(self.outline_lines(editor, "air_temp")[0], ("3", "qudt:hasUnit", "unit:K"))
        self.assertEqual(self.outline_lines(editor, "air_temp")[-1],
                         ("5", "dcterms:source", "Sensor 6"))

    def open_window(self, path, view="sectioned", config=None):
        """The window on a file, or a skipped test where there is no Tkinter or display."""
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        try:
            app = gui_window.App(path, gui.StepTimer(False), load_template(), view=view,
                                 config=config)
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        return app

    def sections_open(self, app):
        """Whether each section of the table of entries is open, by its heading."""
        return {app.tree.item(row, "values")[0]: bool(app.tree.item(row, "open"))
                for row in app.tree.get_children() if row.startswith(gui.HEADING_ROW)}

    def test_sections_fold_and_stay_as_they_were_left(self):
        path, _ = self.open()
        app = self.open_window(path)
        headings = [row for row in app.tree.get_children()]
        self.assertTrue(headings)
        self.assertTrue(all(row.startswith(gui.HEADING_ROW) for row in headings))
        # Every row is under its section's heading, and the sections start open.
        self.assertEqual(sorted(row for heading in headings
                                for row in app.tree.get_children(heading)),
                         sorted(row for _, rows in app.editor.sections() for row in rows))
        titles = list(self.sections_open(app))
        self.assertEqual(self.sections_open(app), dict.fromkeys(titles, True))
        # A folded section stays folded when the table is filled again, and a new one is open.
        app.tree.item(headings[0], open=False)
        app.editor.add("project", "Apollo")
        app._refresh()
        opened = self.sections_open(app)
        self.assertEqual(opened.pop(titles[0]), False)
        self.assertIn("Your own keys", opened)
        self.assertEqual(set(opened.values()), {True})
        # The flat view has no sections; coming back finds them as they were.
        self.choose_view(app, "entries")
        self.assertEqual(self.sections_open(app), {})
        self.assertEqual(len(app.tree.get_children()), len(app.editor.md.entries))
        self.choose_view(app, "sectioned")
        self.assertEqual(self.sections_open(app)[titles[0]], False)
        app.tree.item(app.tree.get_children()[0], open=True)
        app._refresh()
        self.assertEqual(set(self.sections_open(app).values()), {True})

    def test_sections_start_collapsed_when_the_configuration_says(self):
        path, _ = self.open()
        app = self.open_window(path, config=metacrud.Config(sections="collapsed"))
        self.assertTrue(self.sections_open(app))
        self.assertEqual(set(self.sections_open(app).values()), {False})
        # The rows are there, under the headings.
        self.assertEqual(len(self.stored_rows(app)), len(app.editor.md.entries))
        app.tree.item(app.tree.get_children()[0], open=True)
        app._refresh()
        self.assertEqual(list(self.sections_open(app).values())[0], True)
        self.assertEqual(set(list(self.sections_open(app).values())[1:]), {False})
        app = self.open_window(path, config=metacrud.Config(sections="expanded"))
        self.assertEqual(set(self.sections_open(app).values()), {True})

    def choose_view(self, app, name):
        app.view.set(name)
        app.show_view()
        app.update()
        return app.views[name]

    def view_buttons_enabled(self, app):
        return [app.view_buttons[name].instate(["!disabled"]) for name, _ in gui.VIEWS]

    def row_buttons_enabled(self, app):
        return [button.instate(["!disabled"]) for button in app.row_buttons]

    def test_window_offers_the_column_views_for_tables_only(self):
        path, _ = self.open()
        app = self.open_window(path)
        self.assertTrue(self.placed(app.view_bar))
        self.assertEqual(app.shown_view, "sectioned")
        self.assertEqual(self.view_buttons_enabled(app), [True, True, True, True])
        self.assertEqual(self.row_buttons_enabled(app), [True, True])
        self.choose_view(app, "entries")
        self.assertEqual(sorted(self.shown(app, app.tree.get_children())),
                         sorted(app.editor.rows()))
        self.choose_view(app, "outline")
        self.assertEqual(self.row_buttons_enabled(app), [True, True])
        self.assertTrue(self.placed(app.views["outline"]))
        self.assertFalse(self.placed(app.views["entries"]))
        # The form has a box for each key, so no row to edit or delete.
        self.choose_view(app, "form")
        self.assertEqual(self.row_buttons_enabled(app), [False, False])
        app.load(self.copy("sample.txt"))
        app.update()
        self.assertTrue(self.placed(app.view_bar))
        self.assertEqual(self.view_buttons_enabled(app), [True, True, False, False])
        self.assertEqual((app.shown_view, app.view.get()), ("sectioned", "sectioned"))
        self.assertTrue(self.placed(app.views["sectioned"]))
        self.assertEqual(self.row_buttons_enabled(app), [True, True])

    def test_window_shows_the_entries_sectioned_or_alone(self):
        path, _ = self.open()
        app = self.open_window(path)
        sectioned = self.table_rows(app)
        self.assertTrue(any(row.startswith(gui.HEADING_ROW) for row in sectioned))
        self.assertTrue(any(row.startswith(gui.MISSING_ROW) for row in sectioned))
        self.choose_view(app, "entries")
        stored = [str(index) for index in range(len(app.editor.md.entries))]
        self.assertEqual(list(app.tree.get_children()), self.by_key(app.editor, stored))
        # A row is changed in either view as in the other.
        app.editor.add("dc:subject", "added in the flat view")
        app._refresh()
        self.assertEqual(len(app.tree.get_children()), len(stored) + 1)
        self.choose_view(app, "sectioned")
        self.assertEqual(len(self.stored_rows(app)), len(stored) + 1)

    def test_window_opens_with_the_view_it_is_given(self):
        path, _ = self.open()
        for view in ("entries", "outline"):
            with self.subTest(view=view):
                app = self.open_window(path, view)
                self.assertEqual((app.shown_view, app.view.get()), (view, view))
                self.assertTrue(self.placed(app.views[view]))
        # A column view cannot show a file that is not a table.
        app = self.open_window(self.copy("sample.txt"), "form")
        self.assertEqual((app.shown_view, app.view.get()), ("sectioned", "sectioned"))
        self.assertTrue(self.placed(app.views["sectioned"]))

    def outline_shown(self, outline):
        """What the outline shows: each column's heading, then (key, value) of its lines."""
        tree = outline.tree
        return [(tree.item(heading, "text"),
                 [(tree.item(row, "text"), tree.item(row, "values")[0])
                  for row in tree.get_children(heading)])
                for heading in tree.get_children()]

    def test_window_column_outline_lists_edits_and_saves(self):
        path, _ = self.open()
        app = self.open_window(path)
        outline = self.choose_view(app, "outline")
        shown = self.outline_shown(outline)
        self.assertEqual([heading for heading, _ in shown],
                         ["timestamp", "air_temp", "wind_speed", "pressure"])
        # Keys and values are shown as they are stored until short names are asked for.
        self.assertEqual(shown[1][1], [
            ("qudt:hasUnit", "unit:DEG_C"), ("qudt:hasQuantityKind", "(not set)"),
            ("csvw:datatype", "(not set)"), ("dc:description", "(not set)")])
        app.short.set(True)
        app._short_changed()
        self.assertEqual(self.outline_shown(outline)[1][1], [
            ("Unit", "DEG_C"), ("Kind", "(not set)"), ("Type", "(not set)"),
            ("Description", "(not set)")])
        # Add starts from the column that is selected, or that holds the selected line.
        self.assertEqual(app._key_start(), "")
        for row in ("column:3", "unset:3:csvw:datatype"):
            outline.tree.selection_set(row)
            app.update()
            self.assertEqual((outline.selected_column(), app._key_start()),
                             ("pressure", "column[pressure]."))
        self.assertEqual(app.described.get(), app.editor.row_description("unset:3:csvw:datatype"))
        self.assertIn("datatype", app.described.get().lower())
        app._apply(app.editor.add_in_columns, "column[pressure].qudt:hasUnit", "HectoPa")
        app._apply(app.editor.add_in_columns, "column[pressure].dcterms:source", "Barometer 7")
        app.update()
        self.assertEqual(self.outline_shown(outline)[3][1], [
            ("Unit", "HectoPa"), ("Kind", "(not set)"), ("Type", "(not set)"),
            ("Description", "(not set)"), ("dcterms:source", "Barometer 7")])
        self.assertIn("did you mean unit:HectoPA?", outline.notes.cget("text"))
        self.assertEqual(app.title(), "*sample.csv - File metadata")
        # Delete removes the selected line; a heading or an unset line is left alone.
        outline.tree.selection_set("5")
        self.assertEqual(app._selected(), 5)
        app.delete()
        outline.tree.selection_set("column:3")
        app.delete()
        outline.tree.selection_set("unset:3:csvw:datatype")
        app.delete()
        app.save()
        app.update()
        self.assertEqual(app.status.get(), "Saved.")
        stored = metacrud.read(path)
        self.assertEqual(stored.get("qudt:hasUnit", ("column", "pressure")), ["unit:HectoPa"])
        self.assertEqual(stored.get("dcterms:source", ("column", "pressure")), [])
        # A folded column stays folded when the outline is brought up to date.
        outline.tree.item("column:0", open=False)
        app._refresh()
        self.assertEqual([bool(outline.tree.item(row, "open")) for row in
                          outline.tree.get_children()], [False, True, True, True])

    def test_window_column_form_follows_the_selected_column(self):
        path, _ = self.open()
        app = self.open_window(path)
        form = self.choose_view(app, "form")
        self.assertEqual(form.current, "timestamp")
        self.assertEqual([form.tree.item(row, "values")[0] for row in form.tree.get_children()],
                         ["timestamp", "air_temp", "wind_speed", "pressure"])
        form.tree.selection_set("1")
        app.update()
        self.assertEqual((form.current, form.heading.get()), ("air_temp", "air_temp"))
        self.assertEqual(app._key_start(), "column[air_temp].")
        self.assertEqual([(box.label.cget("text"), box.text.get()) for box in form.boxes],
                         [("qudt:hasUnit", "unit:DEG_C"), ("qudt:hasQuantityKind", ""),
                          ("csvw:datatype", ""), ("dc:description", "")])
        app.short.set(True)
        app._short_changed()
        self.assertEqual([(box.label.cget("text"), box.stored_as.cget("text"), box.text.get())
                          for box in form.boxes][:2],
                         [("Unit", "qudt:hasUnit", "DEG_C"), ("Kind", "qudt:hasQuantityKind", "")])
        self.assertTrue(app.save_button.instate(["disabled"]))
        # Leaving a box applies it.  (Enter does too, but a key press reaches the
        # box only while this window has the keyboard, which a test cannot count on.)
        form.boxes[1].text.set("Temprature")
        form.boxes[1].entry.event_generate("<FocusOut>")
        app.update()
        self.assertEqual(app.title(), "*sample.csv - File metadata")
        self.assertIn("did you mean quantitykind:Temperature?", form.notes.cget("text"))
        form.boxes[1].text.set("Temperature")
        # A key added to the column gets a box of its own; Add applies what was typed first.
        app._commit_view()
        app._apply(app.editor.add_in_columns, "column[air_temp].dcterms:source", "Sensor 4")
        app.update()
        self.assertEqual([box.key for box in form.boxes][4:], ["dcterms:source"])
        self.assertEqual(form.boxes[4].text.get(), "Sensor 4")
        self.assertEqual(form.notes.cget("text"), "")
        # What was typed for one column is applied when another is selected.
        form.boxes[3].text.set("Air temperature at 2 m")
        form.tree.selection_set("3")
        app.update()
        self.assertEqual(form.current, "pressure")
        self.assertEqual([box.text.get() for box in form.boxes], ["", "", "", ""])
        self.assertEqual(app.editor.md.get("dc:description", ("column", "air_temp")),
                         ["Air temperature at 2 m"])
        self.assertEqual(tuple(form.tree.item("1", "values")),
                         ("air_temp", "DEG_C", "Temperature", "", "Air temperature at 2 m",
                          "dcterms:source"))
        # Unsaved changes are kept from one view to the next, and Save applies a box first.
        form.boxes[2].text.set("decimal")
        outline = self.choose_view(app, "outline")
        self.assertIn(("Type", "decimal"), self.outline_shown(outline)[3][1])
        self.choose_view(app, "entries")
        self.assertIn(("column[pressure].csvw:datatype", "decimal"),
                      [tuple(app.tree.item(row, "values")) for row in self.stored_rows(app)])
        self.assertEqual(app.title(), "*sample.csv - File metadata")
        form = self.choose_view(app, "form")
        form.boxes[0].text.set("HectoPA")
        app.save()
        app.update()
        self.assertEqual(app.status.get(), "Saved.")
        self.assertEqual(metacrud.read(path).get("qudt:hasUnit", ("column", "pressure")),
                         ["unit:HectoPA"])

    def test_values_offered_in_the_window(self):
        _, editor = self.open()
        units = editor.value_choices("column[wind].qudt:hasUnit")
        self.assertEqual(len(units), len(metacrud.load_vocabulary("unit").terms))
        self.assertFalse(units[0].suggested)
        editor.add("column[wind].qudt:hasQuantityKind", "quantitykind:Speed")
        units = editor.value_choices("column[wind].qudt:hasUnit")
        self.assertTrue(units[0].suggested)
        self.assertIn("unit:M-PER-SEC", [choice.value for choice in units if choice.suggested])
        self.assertEqual(len(editor.value_choices("type")), 0)
        self.assertEqual(len(editor.value_choices("dc:type")), 12)
        for raw in ("title", "project", "acme:code", "column[", ""):
            with self.subTest(key=raw):
                self.assertEqual(editor.value_choices(raw), [])

    def test_a_value_box_lists_what_its_text_finds(self):
        units = metacrud.value_choices("qudt:hasUnit")
        self.assertEqual(gui.listed_values("", units), units)
        # A value already in the box lists everything, so another can be picked.
        self.assertEqual(gui.listed_values("unit:DEG_C", units), units)
        self.assertEqual(gui.listed_values(" DEG_C ", units), units)
        self.assertEqual([choice.value for choice in gui.listed_values("hPa", units)][:2],
                         ["unit:HectoPA", "unit:HectoPA-PER-K"])
        self.assertEqual(gui.listed_values("no-such-unit-anywhere", units), [])
        celsius = gui.listed_values("°C", units)[0]
        self.assertEqual(gui.value_line(celsius), "unit:DEG_C   Degree Celsius  (°C)")
        self.assertEqual(gui.value_line(celsius, short=True), "DEG_C   Degree Celsius  (°C)")
        self.assertEqual(gui.value_line(metacrud.value_choices("csvw:datatype")[0]),
                         "string   xsd:string")
        for choice in units + metacrud.value_choices("dc:type"):
            for short in (False, True):
                self.assertEqual(gui.line_value(gui.value_line(choice, short)),
                                 choice.name() if short else choice.value)

    def test_a_long_description_is_cut_to_its_first_sentences(self):
        short = "Title  A name given to the resource.  Holds one value."
        self.assertEqual(gui.shortened(short), short)
        long = metacrud.describe_key("csvw:datatype").description()
        self.assertGreater(len(long), gui.DESCRIPTION_LIMIT)
        cut = gui.shortened(long)
        self.assertLessEqual(len(cut), gui.DESCRIPTION_LIMIT + 2)
        self.assertTrue(cut.endswith("datatype description object. …"), cut)
        self.assertTrue(long.startswith(cut[:-2]))
        # With no sentence end in reach, whole words are kept.
        self.assertEqual(gui.shortened("one two three, four five", 16), "one two three …")
        self.assertEqual(gui.shortened("A. " + "word " * 60, 40), "A. " + "word " * 6 + "word …")
        for choice in metacrud.known_keys():
            with self.subTest(key=choice.key):
                self.assertLessEqual(len(gui.shortened(choice.description())),
                                     gui.DESCRIPTION_LIMIT + 2)

    def test_window_dialog_cuts_a_long_description_and_shows_it_whole_on_hover(self):
        path, _ = self.open()
        app = self.open_window(path)
        from metacrud import gui_window
        dialog = gui_window.EntryDialog(app, app.timer, "Add metadata",
                                        choices=app.editor.key_choices(),
                                        values_of=app.editor.value_choices)
        self.addCleanup(dialog.destroy)
        dialog.key_var.set("dc:title")
        dialog.update()
        # A short description is shown whole, and hovering adds nothing.
        self.assertEqual(dialog.description.get(),
                         "Title  A name given to the resource.  Holds one value.")
        dialog.description_note.show()
        self.assertFalse(dialog.description_note.visible())
        # The value box is several lines for free text, one for a value from a list.
        self.assertEqual(int(dialog.text.cget("height")), dialog.TEXT_LINES)
        dialog.key_var.set("column[air_temp].csvw:datatype")
        dialog.update()
        self.assertEqual(int(dialog.text.cget("height")), dialog.LISTED_VALUE_LINES)
        whole = metacrud.describe_key("csvw:datatype").description()
        self.assertEqual(dialog.description.get(), gui.shortened(whole))
        self.assertTrue(dialog.description.get().endswith(" …"))
        dialog.description_note.show()
        dialog.update()
        self.assertTrue(dialog.description_note.visible())
        self.assertEqual(dialog.description_note.text.get(), whole)
        dialog.description_note.hide()
        self.assertFalse(dialog.description_note.visible())
        # A listed value says what it is, and in full when the mouse rests on its line.
        first = dialog.value_list.get_children()[0]
        self.assertEqual((dialog.value_list.item(first, "text"),
                          dialog.value_list.item(first, "values")[0]),
                         ("string", "xsd:string"))
        dialog.value_note.row = first
        dialog.value_note.show()
        dialog.update()
        self.assertEqual(dialog.value_note.text.get(), "string  xsd:string")
        dialog.value_note.hide()
        dialog.key_var.set("project")
        dialog.update()
        self.assertEqual(int(dialog.text.cget("height")), dialog.TEXT_LINES)

    def listed_value_rows(self, dialog):
        return [dialog.value_list.item(row, "text") for row in dialog.value_list.get_children()]

    def placed(self, widget):
        """Whether a widget has a place in its window.

        Asked of the layout, not of the display, which may not have drawn the
        window yet when the test looks.
        """
        if widget.winfo_manager() == "grid":
            return bool(widget.grid_info())
        return bool(widget.winfo_manager())

    def click_key(self, dialog, row):
        """One click on a row of the key list: Tk selects it, then the dialog is told."""
        dialog.key_list.selection_set(row)
        dialog._clicked(row)
        dialog.update()

    def double_click_key(self, dialog, row):
        """A double click on a row of the key list; what the dialog leaves to Tk is returned."""
        dialog.key_list.selection_set(row)
        left_to_tk = dialog._double_clicked() is None
        dialog.update()
        return left_to_tk

    def test_window_dialog_lists_the_values_of_a_key_and_a_double_click_picks(self):
        path, _ = self.open()
        app = self.open_window(path)
        from metacrud import gui_window
        app.editor.add("column[air_temp].qudt:hasQuantityKind", "quantitykind:Temperature")
        dialog = gui_window.EntryDialog(app, app.timer, "Add metadata", "column[air_temp].",
                                        choices=app.editor.key_choices(),
                                        values_of=app.editor.value_choices)
        self.addCleanup(dialog.destroy)
        dialog.update()
        # No list for a key that takes any text.
        self.assertFalse(self.placed(dialog.value_frame))
        self.assertEqual(self.listed_value_rows(dialog), [])
        # With only a scope typed every key is listed, so the groups start closed;
        # a double click on a group picks nothing and is left to Tk, which opens it.
        groups = dialog.key_list.get_children()
        self.assertEqual([bool(dialog.key_list.item(group, "open")) for group in groups],
                         [False] * len(groups))
        for event in ("<ButtonRelease-1>", "<Double-1>"):
            self.assertTrue(dialog.key_list.bind(event))
        self.assertTrue(self.double_click_key(dialog, groups[0]))
        self.assertEqual(dialog.key_var.get(), "column[air_temp].")
        # Typing shows what was found, in open groups.
        dialog.key_var.set("column[air_temp].hasUnit")
        self.assertTrue(all(dialog.key_list.item(group, "open")
                            for group in dialog.key_list.get_children()))
        for typed, opened in [("", False), ("  ", False), ("column[a].", False),
                              ("dc", True), ("column[a].t", True)]:
            with self.subTest(typed=typed):
                self.assertEqual(gui.groups_start_open(typed), opened)
        # One click in the key list puts the key in the box and leaves the list
        # as it was, to choose again from; a group heading picks nothing.
        dialog.key_var.set("column[air_temp].has")
        rows = [row for row in dialog.key_list.get_children()]
        listed = self.listed_keys(dialog)
        self.assertGreater(len(listed), 1)
        self.click_key(dialog, rows[0])
        self.double_click_key(dialog, rows[0])
        self.assertEqual(dialog.key_var.get(), "column[air_temp].has")
        for key in (listed[1], listed[0]):
            row = [row for row, choice in dialog.listed.items() if choice.key == key][0]
            self.click_key(dialog, row)
            self.assertEqual(dialog.key_var.get(), "column[air_temp]." + key)
            self.assertEqual(self.listed_keys(dialog), listed)
            self.assertEqual(dialog.key_list.selection(), (row,))
        # Typing lists afresh, and a double click picks as well.
        dialog.key_var.set("column[air_temp].hasUnit")
        rows = [row for row in dialog.key_list.get_children()]
        self.assertFalse(self.double_click_key(dialog, dialog.key_list.get_children(rows[0])[0]))
        self.assertEqual(dialog.key_var.get(), "column[air_temp].qudt:hasUnit")
        dialog.update()
        # The key takes units: the list appears, the column's kind first, and is cut short.
        self.assertTrue(self.placed(dialog.value_frame))
        listed = self.listed_value_rows(dialog)
        self.assertEqual(listed[:3], ["unit:DEG_C", "unit:DEG_C_GROWING_CEREAL", "unit:DEG_F"])
        self.assertEqual(len(listed), gui.VALUE_LIST_LIMIT + 1)
        self.assertTrue(listed[-1].endswith("more: type to narrow the list)"))
        # Typing narrows it by name, word or symbol; a double click puts a value in the box.
        dialog.text.insert("1.0", "fahr")
        dialog._list_values()
        self.assertEqual(self.listed_value_rows(dialog)[0], "unit:DEG_F")
        first = dialog.value_list.get_children()[0]
        self.assertEqual(dialog.value_list.item(first, "values")[0], "Degree Fahrenheit  (°F)")
        for event in ("<Return>", "<Double-1>"):
            self.assertTrue(dialog.value_list.bind(event))
        self.assertFalse(dialog.value_list.bind("<ButtonRelease-1>"))
        dialog.value_list.selection_set(first)
        dialog.update()
        self.assertEqual(dialog.text.get("1.0", "end-1c"), "fahr")
        dialog._pick_value()
        self.assertEqual(dialog.text.get("1.0", "end-1c"), "unit:DEG_F")
        # Anything else can still be typed, and is what the dialog returns.
        dialog.text.delete("1.0", "end")
        dialog.text.insert("1.0", "my own unit")
        dialog._list_values()
        self.assertEqual(self.listed_value_rows(dialog), [])
        dialog.key_var.set("dc:title")
        dialog.update()
        self.assertFalse(self.placed(dialog.value_frame))
        dialog.key_var.set("dc:type")
        dialog.text.delete("1.0", "end")
        dialog._list_values()
        dialog.update()
        self.assertEqual(len(self.listed_value_rows(dialog)), 12)
        dialog._ok()
        self.assertEqual(dialog.result, ("dc:type", ""))

    def test_window_edit_dialog_lists_values_and_a_plain_dialog_none(self):
        path, _ = self.open()
        app = self.open_window(path)
        from metacrud import gui_window
        editing = gui_window.EntryDialog(app, app.timer, "Edit metadata",
                                         "column[air_temp].qudt:hasUnit", "unit:DEG_C",
                                         values_of=app.editor.value_choices)
        self.addCleanup(editing.destroy)
        editing.update()
        self.assertTrue(self.placed(editing.value_frame))
        # The stored value is in the box, so every unit is listed to pick another from.
        self.assertEqual(len(self.listed_value_rows(editing)), gui.VALUE_LIST_LIMIT + 1)
        plain = gui_window.EntryDialog(app, app.timer, "Set metadata",
                                       "column[air_temp].qudt:hasUnit")
        self.addCleanup(plain.destroy)
        plain.update()
        self.assertFalse(self.placed(plain.value_frame))

    def test_window_column_form_offers_values_in_drop_down_boxes(self):
        path, _ = self.open()
        app = self.open_window(path)
        form = self.choose_view(app, "form")
        form.tree.selection_set("1")
        app.update()
        self.assertEqual([type(box.entry).__name__ for box in form.boxes],
                         ["Combobox", "Combobox", "Combobox", "Entry"])
        unit, kind, datatype = form.boxes[:3]
        # Opened on a stored value, the list is complete; half-typed text narrows it.
        unit.fill_list()
        self.assertEqual(len(unit.entry.cget("values")),
                         len(metacrud.load_vocabulary("unit").terms))
        unit.text.set("fahr")
        unit.fill_list()
        self.assertEqual(unit.entry.cget("values")[0], "unit:DEG_F   Degree Fahrenheit  (°F)")
        # Opening the list does not apply what is half typed: the list is a window
        # inside the box, and the keyboard going there is not leaving the box.  The
        # test says where the keyboard is; the display may not give it to a test.
        popdown = str(app.tk.call("ttk::combobox::PopdownWindow", unit.entry))
        self.assertTrue(popdown.startswith(str(unit.entry) + "."))
        self.assertTrue(unit.entry.bind("<FocusOut>"))
        with mock.patch.object(unit, "_focused", return_value=popdown + ".f.l"):
            unit._left()
        self.assertEqual(app.editor.md.get("qudt:hasUnit", ("column", "air_temp")),
                         ["unit:DEG_C"])
        # Picking a line keeps its value, drops its description, and applies it.
        unit.entry.current(0)
        unit.entry.event_generate("<<ComboboxSelected>>")
        app.update()
        self.assertEqual(unit.text.get(), "unit:DEG_F")
        self.assertEqual(app.editor.md.get("qudt:hasUnit", ("column", "air_temp")),
                         ["unit:DEG_F"])
        # With a quantity kind on the column, its units head the list.
        kind.text.set("Temp")
        kind.fill_list()
        self.assertEqual(kind.entry.cget("values")[0], "quantitykind:Temperature")
        kind.entry.current(0)
        kind.entry.event_generate("<<ComboboxSelected>>")
        app.update()
        unit = form.boxes[0]
        unit.fill_list()
        self.assertEqual(unit.entry.cget("values")[0], "unit:DEG_C   Degree Celsius  (°C)")
        datatype.fill_list()
        self.assertEqual(datatype.entry.cget("values")[:3],
                         ("string   xsd:string", "integer   xsd:integer", "decimal   xsd:decimal"))
        datatype.entry.current(2)
        datatype.entry.event_generate("<<ComboboxSelected>>")
        app.update()
        self.assertEqual(app.editor.md.get("csvw:datatype", ("column", "air_temp")), ["decimal"])
        # Short names shorten the lines and what a pick puts in the box.
        app.short.set(True)
        app._short_changed()
        unit = form.boxes[0]
        unit.fill_list()
        self.assertEqual(unit.entry.cget("values")[0], "DEG_C   Degree Celsius  (°C)")
        unit.entry.current(0)
        unit.entry.event_generate("<<ComboboxSelected>>")
        app.update()
        self.assertEqual(unit.text.get(), "DEG_C")
        self.assertEqual(app.editor.md.get("qudt:hasUnit", ("column", "air_temp")),
                         ["unit:DEG_C"])
        # Anything else can be typed by hand; it is stored, with a note.
        unit.text.set("furlongs")
        unit.entry.event_generate("<FocusOut>")
        app.update()
        self.assertEqual(app.editor.md.get("qudt:hasUnit", ("column", "air_temp")),
                         ["unit:furlongs"])
        self.assertIn("unit:furlongs is not a unit term", form.notes.cget("text"))
        # A key holding several values cannot be typed over or picked for.
        app._apply(app.editor.add, "column[air_temp].qudt:hasUnit", "unit:K")
        app.update()
        self.assertTrue(form.boxes[0].entry.instate(["disabled"]))

    def missing_rows(self, app):
        return [row for row in self.table_rows(app) if row.startswith("missing:")]

    def team_template(self):
        return Template.from_lines("team", [
            "dc:title", "dc:publisher = Acme Ltd", "dc:rights",
            "column[air_temp].csvw:datatype = decimal",
        ])

    def test_missing_template_fields_are_listed_not_stored(self):
        path, editor = self.open()
        before = sha(path)
        missing = [field.key for field in editor.missing_fields()]
        self.assertEqual(len(missing), 13)
        self.assertNotIn("dc:title", missing)
        self.assertNotIn("dc:creator", missing)
        self.assertEqual(missing[0], "dc:subject")
        self.assertFalse(editor.dirty)
        self.assertFalse(editor.has_suggestions())
        self.assertEqual(gui.MetadataEditor().missing_fields(), [])
        self.assertEqual(sha(path), before)

    def test_filling_a_missing_field_stores_it(self):
        path = self.copy("sample.csv")
        metacrud.write(path, self.sample_metadata())
        editor = gui.MetadataEditor(self.team_template())
        editor.load(path)
        publisher, rights, datatype = editor.missing_fields()
        self.assertEqual(publisher, TemplateField(None, "dc:publisher", "Acme Ltd"))
        editor.fill(rights, "  ")
        self.assertFalse(editor.dirty)
        self.assertEqual(editor.md.get("dc:rights"), [])
        editor.fill(rights, "CC BY 4.0")
        self.assertTrue(editor.dirty)
        self.assertEqual(editor.missing_fields(), [publisher, datatype])
        editor.save()
        self.assertEqual(metacrud.read(path).get("dc:rights"), ["CC BY 4.0"])

    def test_apply_suggestions_in_the_editor(self):
        path = self.copy("sample.csv")
        metacrud.write(path, self.sample_metadata())
        editor = gui.MetadataEditor(self.team_template())
        editor.load(path)
        self.assertTrue(editor.has_suggestions())
        editor.apply_suggestions()
        self.assertTrue(editor.dirty)
        self.assertFalse(editor.has_suggestions())
        self.assertEqual(editor.md.get("dc:publisher"), ["Acme Ltd"])
        self.assertEqual(editor.md.get("csvw:datatype", ("column", "air_temp")), ["decimal"])
        self.assertEqual([field.key for field in editor.missing_fields()], ["dc:rights"])
        editor.save()
        editor.load(path)
        editor.apply_suggestions()
        self.assertFalse(editor.dirty)

    def test_window_grays_missing_fields_and_applies_suggestions(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path = self.copy("sample.csv")
        metacrud.write(path, self.sample_metadata())
        try:
            app = gui_window.App(path, gui.StepTimer(False), self.team_template())
        except tkinter.TclError as exc:
            self.skipTest("no display: %s" % exc)
        self.addCleanup(app.destroy)
        app.update()
        self.assertEqual(len(self.stored_rows(app)), 4)
        self.assertEqual(
            [tuple(app.tree.item(row, "values")) for row in self.missing_rows(app)],
            [("dc:publisher", "(not set; suggested: Acme Ltd)"), ("dc:rights", "(not set)"),
             ("column[air_temp].csvw:datatype", "(not set; suggested: decimal)")])
        self.assertEqual(app.tree.item("missing:0", "tags"), ("missing",))
        self.assertTrue(app.apply_button.instate(["!disabled"]))
        app.tree.selection_set("missing:1")
        app.delete()
        self.assertEqual(len(self.stored_rows(app)) + len(self.missing_rows(app)), 7)
        self.assertFalse(app.editor.dirty)
        app.apply_suggestions()
        self.assertEqual(self.missing_rows(app), ["missing:0"])
        self.assertTrue(app.apply_button.instate(["disabled"]))
        app.save()
        self.assertEqual(metacrud.read(path).get("dc:publisher"), ["Acme Ltd"])
        self.assertEqual(metacrud.read(path).get("dc:rights"), [])

    def test_closing_the_window_is_timed(self):
        try:
            from metacrud import gui_window
            import tkinter
        except ImportError:
            self.skipTest("Tkinter is not installed")
        path, _ = self.open()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                app = gui_window.App(path, gui.StepTimer(True), load_template())
            except tkinter.TclError as exc:
                self.skipTest("no display: %s" % exc)
            app.update()
            app.close()
        steps = err.getvalue()
        self.assertLess(steps.index("close requested"), steps.index("window destroyed"))
        self.assertEqual(app.children, {})

    def two_templates(self):
        """The default template with one for the weather team on top."""
        team = Template.from_lines("team.template", [
            "@title Weather team", "dc:title", "dc:publisher = Acme Ltd",
            "column[air_temp].qudt:hasUnit", "dcterms:license"])
        return metacrud.combine_templates([load_template(), team])

    def test_entries_are_under_one_heading_per_template(self):
        path, editor = self.open()
        count = len(editor.md.entries)
        missing = len(editor.missing_fields())
        # One template has its heading too: its entries in key order, then what is
        # not set in key order; then the entry it does not list, under the
        # vocabulary of its key.
        stored = [str(index) for index in range(count - 1)]
        unset = ["missing:%d" % number for number in range(missing)]
        self.assertEqual(editor.sections(), [
            ("Template dublin-core",
             self.by_key(editor, stored) + self.by_key(editor, unset)),
            ("QUDT", [str(count - 1)])])
        keys = [editor._row_key(row).lower() for row in editor.sections()[0][1]]
        self.assertEqual(keys, sorted(keys[:len(stored)]) + sorted(keys[len(stored):]))
        self.assertNotEqual(keys, sorted(keys))
        self.assertNotEqual(editor.sections()[0][1], stored + unset)
        editor.use_templates(["dublin-core"])
        self.assertEqual(len(editor.sections()), 2)
        editor = gui.MetadataEditor(self.two_templates())
        editor.load(path)
        # Everything in the sample file is in one template or the other.
        self.assertEqual([heading for heading, _ in editor.sections()],
                         ["Template dublin-core", "Template Weather team"])
        editor.add("project", "Apollo")
        editor.add("dcterms:created", "2026-01-01")
        sections = editor.sections()
        self.assertEqual([heading for heading, _ in sections],
                         ["Template dublin-core", "Template Weather team",
                          metacrud.load_vocabulary("dcterms").title, "Your own keys"])
        keys = [[editor._row_key(row) for row in rows] for _, rows in sections]
        self.assertTrue(all(key.startswith("dc:") for key in keys[0]))
        self.assertIn("dc:title", keys[0])
        self.assertIn("dc:publisher", keys[0])
        # What is stored comes before what is not set.
        self.assertEqual(keys[1], ["column[air_temp].qudt:hasUnit", "dcterms:license"])
        self.assertEqual(keys[2:], [["dcterms:created"], ["local:project"]])
        # Every row is under exactly one heading.
        rows = [row for _, found in sections for row in found]
        self.assertEqual(sorted(rows), sorted(
            [str(index) for index in range(len(editor.md.entries))]
            + ["missing:%d" % number for number in range(len(editor.missing_fields()))]))
        # With nothing stored, every field of both templates is still listed.
        editor.clear()
        self.assertEqual([heading for heading, _ in editor.sections()],
                         ["Template dublin-core", "Template Weather team"])

    def test_templates_in_use_can_be_chosen(self):
        folder = os.path.join(self.dir, "library")
        os.makedirs(folder)
        for name, text in (("lab", "@title Laboratory\ndc:language = en\n"),
                           ("field", "dc:coverage\n")):
            with open(os.path.join(folder, name + ".template"), "w", encoding="utf-8",
                      newline="") as handle:
                handle.write(text)
        config = metacrud.Config(libraries=(folder,))
        team = Template.from_lines("team.template", ["dc:title"])
        editor = gui.MetadataEditor(metacrud.combine_templates([load_template(), team]),
                                    config=config)
        self.assertEqual(editor.template_choices(), [
            ("dublin-core", True), ("team.template", True), ("field", False), ("lab", False)])
        editor.use_templates(["dublin-core", "lab"])
        self.assertEqual([part.title for part in editor.template.parts],
                         ["dublin-core", "Laboratory"])
        # One that came from a file is still offered once it is no longer in use.
        self.assertEqual(editor.template_choices(), [
            ("dublin-core", True), ("lab", True), ("field", False), ("team.template", False)])
        editor.use_templates(["team.template"])
        self.assertIs(editor.template, team)
        for names in ([], ["nosuch"]):
            with self.subTest(names=names):
                with self.assertRaises(MetacrudError):
                    editor.use_templates(names)
                self.assertIs(editor.template, team)

    def test_window_shows_headings_and_follows_the_templates_dialog(self):
        path, _ = self.open()
        app = self.open_window(path)
        headings = [row for row in app.tree.get_children() if row.startswith("heading:")]
        self.assertEqual([app.tree.item(row, "values")[0] for row in headings],
                         ["Template dublin-core", "QUDT"])
        from metacrud import gui_window
        dialog = gui_window.TemplatesDialog(app, app.timer, app.editor.template_choices())
        self.addCleanup(dialog.destroy)
        self.assertEqual({name: box.get() for name, box in dialog.boxes.items()},
                         {"dublin-core": True})
        dialog._ok()
        self.assertEqual(dialog.result, ["dublin-core"])
        app.editor.template = self.two_templates()
        app.editor.add("project", "Apollo")
        app._refresh()
        headings = [row for row in app.tree.get_children() if row.startswith("heading:")]
        self.assertEqual([app.tree.item(row, "values")[0] for row in headings],
                         ["Template dublin-core", "Template Weather team", "Your own keys"])
        shown = [row for row in self.table_rows(app) if not row.startswith("heading:")]
        self.assertEqual(sorted(shown),
                         sorted(row for _, rows in app.editor.sections() for row in rows))
        # A heading is not an entry: nothing is selected for Edit or Delete, and it says nothing.
        app.tree.selection_set(headings[0])
        self.assertIsNone(app._selected())
        self.assertIsNone(app._selected_missing())
        self.assertEqual(app.editor.row_description(headings[0]), "")


    def row_of(self, editor, key):
        """The row id of the first stored entry with this key as it is shown."""
        return str([shown for shown, _ in editor.rows()].index(key))

    def slips(self, editor):
        """Give the open sample a mistyped key, a wrong unit and a column the table lacks."""
        editor.add("dc:creater", "Jane")
        editor.add("column[air_temp].qudt:hasQuantityKind", "quantitykind:Mass")
        editor.add("column[air_tmp].dc:description", "A slip")

    def test_rows_with_findings_are_marked_and_explained(self):
        path, editor = self.open()
        self.assertEqual(editor.findings(), [])
        self.assertEqual(editor.row_severities(), {})
        self.slips(editor)
        key, unit = self.row_of(editor, "dc:creater"), self.row_of(
            editor, "column[air_temp].qudt:hasUnit")
        column = self.row_of(editor, "column[air_tmp].dc:description")
        heading = gui.COLUMN_ROW + str(len(editor.header))
        self.assertEqual(editor.row_severities(),
                         {key: "warning", unit: "error", column: "error", heading: "error"})
        # One finding: the hover note has it, an empty line, then what the key means;
        # the description line has the finding alone.
        self.assertEqual(editor.row_note(unit),
                         "error: unit:DEG_C not a unit of quantitykind:Mass\n\n"
                         + editor.row_description(unit))
        self.assertEqual(editor.row_line(unit),
                         "error: unit:DEG_C not a unit of quantitykind:Mass")
        # A key nothing is known about has the finding and no more.
        self.assertEqual(editor.row_description(key), "")
        self.assertEqual(editor.row_note(key),
                         "warning: not a dc term; did you mean dc:creator?")
        self.assertEqual(editor.row_line(key), editor.row_note(key))
        self.assertEqual(editor.row_note(column),
                         "error: not a column in the header; did you mean air_temp?\n\n"
                         + editor.row_description(column))
        # A row with no finding says what it always said, in both places.
        title = self.row_of(editor, "dc:title")
        self.assertTrue(editor.row_description(title))
        self.assertEqual(editor.row_note(title), editor.row_description(title))
        self.assertEqual(editor.row_line(title), editor.row_description(title))
        self.assertEqual(editor.row_note("nonsense"), "")
        self.assertEqual(editor.row_line("nonsense"), "")
        # Fields that are not set have rows of their own and are not findings.
        self.assertTrue(editor.missing_fields())
        self.assertEqual({finding.message.split()[0] for finding in editor.findings()},
                         {"not", "unit:DEG_C"})
        editor.save()
        with open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.assertNotIn("did you mean", text)
        self.assertNotIn("not a", text)

    def test_several_findings_about_a_row_are_a_line_each(self):
        _, editor = self.open()
        editor.add("column[air_tmp].qudt:hasUnit", "unit:NOPE")
        row = self.row_of(editor, "column[air_tmp].qudt:hasUnit")
        said = ["error: unit:NOPE not a unit term",
                "error: not a column in the header; did you mean air_temp?"]
        self.assertEqual(editor.row_said(row), said)
        described = editor.row_description(row)
        self.assertTrue(described)
        self.assertEqual(editor.row_note(row), "\n".join(said) + "\n\n" + described)
        self.assertEqual(editor.row_line(row), "  ".join(said))
        self.assertNotIn("\n", editor.row_line(row))

    def test_findings_of_a_file_that_is_not_a_table(self):
        _, editor = self.open("sample.txt")
        editor.add("column[depth].dc:creater", "Jane")
        self.assertEqual(editor.row_severities(),
                         {self.row_of(editor, "column[depth].dc:creater"): "warning"})

    def test_window_marks_and_tints_rows_with_findings(self):
        path, editor = self.open()
        app = self.open_window(path)
        self.assertEqual([app.tree.item(row, "text") for row in self.stored_rows(app)],
                         [""] * 4)
        self.slips(app.editor)
        app._refresh()
        app.update()
        key = self.row_of(app.editor, "dc:creater")
        unit = self.row_of(app.editor, "column[air_temp].qudt:hasUnit")
        title = self.row_of(app.editor, "dc:title")
        self.assertEqual((app.tree.item(key, "text"), app.tree.item(key, "tags")),
                         ("!", ("warning",)))
        self.assertEqual((app.tree.item(unit, "text"), app.tree.item(unit, "tags")),
                         ("!!", ("error",)))
        self.assertEqual((app.tree.item(title, "text"), app.tree.item(title, "tags")),
                         ("", ""))
        self.assertEqual(app.tree.item("missing:0", "tags"), ("missing",))
        self.assertEqual(tuple(app.tree.item(key, "values")), ("dc:creater", "Jane"))
        app.tree.selection_set(key)
        app.update()
        self.assertEqual(app.described.get(),
                         "warning: not a dc term; did you mean dc:creator?")
        self.assertEqual(app.tooltip.describe(unit), app.editor.row_note(unit))
        # The description line has the findings in place of the meaning; the hover note both.
        app.tree.selection_set(unit)
        app.update()
        self.assertEqual(app.described.get(), app.editor.row_line(unit))
        self.assertNotIn(app.editor.row_description(unit), app.described.get())
        app.tree.selection_set(title)
        app.update()
        self.assertEqual(app.described.get(), app.editor.row_description(title))
        outline = self.choose_view(app, gui.VIEW_OUTLINE)
        heading = gui.COLUMN_ROW + str(len(app.editor.header))
        self.assertEqual(outline.tree.item(unit, "tags"), ("error",))
        self.assertEqual(outline.tree.item(heading, "tags"), ("error",))
        self.assertEqual(outline.tree.item(gui.COLUMN_ROW + "0", "tags"), "")
        # Putting the slip right takes the mark away.
        app.editor.delete(int(key))
        app._refresh()
        app.update()
        self.assertNotIn("warning", [tag for row in self.stored_rows(app)
                                     for tag in app.tree.item(row, "tags")])


# The notice every source file begins with: the one the Apache License gives
# for the purpose, with the year and the owner's name.
SOURCE_NOTICE = """\
Copyright 2026 John A. McCloud

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
"""


class SourceNoticeTests(unittest.TestCase):
    """Every source file begins with the copyright and license notice."""

    FOLDERS = ("metacrud", "integration", "tests", "tools", ".github",
               os.path.join("docs", "site"))
    SUFFIXES = (".py", ".sh", ".ps1", ".bash", ".yml")
    # Files that are source whatever their name: the zsh completion script.
    NAMES = ("_metacrud",)
    # Folders of sample files, which are data, and of compiled files.
    NOT_SOURCE = ("fixtures", "__pycache__", "_build")
    # A first line the system reads, which the notice has to come after.
    FIRST_LINES = ("#!", "#compdef")

    def source_files(self):
        found = [os.path.join(ROOT, "build.py")]
        for folder in self.FOLDERS:
            for where, folders, names in os.walk(os.path.join(ROOT, folder)):
                folders[:] = [name for name in folders if name not in self.NOT_SOURCE]
                found.extend(os.path.join(where, name) for name in names
                             if name.endswith(self.SUFFIXES) or name in self.NAMES)
        return sorted(found)

    # The SHA-256 of the license as the Apache Software Foundation publishes it
    # (https://www.apache.org/licenses/LICENSE-2.0.txt).
    LICENSE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
    # The credit everyone who passes metacrud on, changed or not, has to carry.
    NOTICE = (
        "metacrud - Embed metadata inside files that survives transfer\n"
        "Copyright 2026 John A. McCloud\n"
        "\n"
        "This product includes or is based on the metacrud software by John A. McCloud\n"
        "(https://github.com/mccloudy/metacrud).\n"
    )

    def test_license_file_is_the_license_and_nothing_else(self):
        self.assertEqual(sha(os.path.join(ROOT, "LICENSE")), self.LICENSE_SHA256)

    def test_notice_file_gives_the_credit(self):
        self.assertEqual(rb(os.path.join(ROOT, "NOTICE")), self.NOTICE.encode("ascii"))

    def test_every_source_file_begins_with_the_notice(self):
        wanted = [("# " + line).rstrip() for line in SOURCE_NOTICE.splitlines()] + [""]
        files = self.source_files()
        self.assertGreater(len(files), 40)
        for path in files:
            with self.subTest(file=os.path.relpath(path, ROOT)):
                with open(path, encoding="utf-8", newline="") as handle:
                    lines = handle.read().split("\n")
                if lines[0].startswith(self.FIRST_LINES):
                    lines = lines[1:]
                self.assertEqual(lines[:len(wanted)], wanted)


def source_package(path, files, owner="root", number=0):
    """Write a .tar.gz at path holding files, a name-to-bytes mapping, each
    owned by owner."""
    with tarfile.open(path, "w:gz") as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.uname = entry.gname = owner
            entry.uid = entry.gid = number
            archive.addfile(entry, io.BytesIO(data))
    return path


def wheel_package(path, files):
    """Write a wheel at path holding files, a name-to-bytes mapping."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


class PackageCheckTests(unittest.TestCase):
    """tools/check_packages.py, which looks through the packages built for
    an upload for anything that names the machine or person that built them."""

    FILES = {"pkg-1.0/PKG-INFO": b"Name: pkg\nAuthor: Ada Marlow\n\nA package.\n",
             "pkg-1.0/pkg/__init__.py": b"WORD = 'adapt'\n"}

    def setUp(self):
        self.checker = importlib.import_module("tools.check_packages")
        self.dir = tempfile.mkdtemp(prefix="metacrud-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    def sdist(self, files=None, **owner):
        return source_package(self.path("pkg-1.0.tar.gz"), dict(self.FILES, **(files or {})),
                              **owner)

    def wheel(self, files=None):
        files = dict({name[len("pkg-1.0/"):].replace("PKG-INFO", "pkg-1.0.dist-info/METADATA"):
                      data for name, data in self.FILES.items()}, **(files or {}))
        return wheel_package(self.path("pkg-1.0-py3-none-any.whl"), files)

    def test_a_package_with_nothing_wrong_has_no_problems(self):
        for path in (self.sdist(), self.wheel()):
            with self.subTest(package=os.path.basename(path)):
                self.assertEqual(self.checker.problems_of(path, ["marlowe", "/home/marlowe"]), [])

    def test_a_source_package_that_names_its_builder_as_owner(self):
        self.assertEqual(self.checker.problems_of(self.sdist(owner="marlowe", number=1000), []),
                         ["files owned by marlowe:marlowe (1000:1000)"])

    def test_a_name_is_found_as_a_whole_word_and_a_path_anywhere(self):
        files = {"pkg-1.0/pkg/notes.txt": b"built by ada in /home/ada/work\n"}
        self.assertEqual(self.checker.named_in(b"adapt, Ada and nevada", ["ada"]), [])
        self.assertEqual(self.checker.named_in(b"left by ada.", ["ada"]), ["ada"])
        problems = self.checker.problems_of(self.sdist(files), ["ada", "/home/ada"])
        self.assertIn("pkg-1.0/pkg/notes.txt names ada", problems)
        self.assertIn("pkg-1.0/pkg/notes.txt names /home/ada", problems)
        self.assertIn("the archive names /home/ada", problems)

    def test_a_name_in_the_name_of_a_file(self):
        problems = self.checker.problems_of(self.wheel({"pkg/marlowe/x.py": b""}), ["marlowe"])
        self.assertIn("pkg/marlowe/x.py names marlowe", problems)

    def test_what_an_editor_left_behind(self):
        for name in (".x.py.swp", "x.py~", "x.py.orig", ".DS_Store", "__pycache__/x.pyc"):
            with self.subTest(name=name):
                self.assertEqual(self.checker.problems_of(self.wheel({"pkg/" + name: b""}), []),
                                 ["holds pkg/" + name])

    def test_an_address_in_the_package_details(self):
        details = b"Name: pkg\nAuthor-email: Ada <ada@example.org>\n\nAuthor-email: in the text\n"
        self.assertEqual(
            self.checker.problems_of(self.sdist({"pkg-1.0/PKG-INFO": details}), []),
            ["pkg-1.0/PKG-INFO has an Author-email line"])
        self.assertEqual(
            self.checker.problems_of(self.wheel({"pkg-1.0.dist-info/METADATA": details}), []),
            ["pkg-1.0.dist-info/METADATA has an Author-email line"])

    def test_a_path_kept_in_the_compression_header(self):
        inner = source_package(self.path("inner.tar.gz"), self.FILES)
        with gzip.open(inner) as handle:
            content = handle.read()
        # Python's own writer keeps the bare name, so the header is made here.
        packer = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
        target = self.path("pkg-1.0.tar.gz")
        with open(target, "wb") as raw:
            raw.write(b"\x1f\x8b\x08\x08" + bytes(4) + b"\x02\xff"
                      + b"/home/marlowe/pkg-1.0.tar\0"
                      + packer.compress(content) + packer.flush()
                      + struct.pack("<LL", zlib.crc32(content), len(content) & 0xFFFFFFFF))
        self.assertEqual(self.checker.stored_name(target), "/home/marlowe/pkg-1.0.tar")
        self.assertEqual(self.checker.problems_of(target, []),
                         ["compression header keeps the path /home/marlowe/pkg-1.0.tar"])

    def test_the_command_prints_problems_or_checksums(self):
        good, bad, other = self.wheel(), self.sdist(owner="marlowe"), self.path("notes.txt")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.checker.main([good, bad, other])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(),
                         "%s  pkg-1.0-py3-none-any.whl\n" % hashlib.sha256(rb(good)).hexdigest())
        self.assertEqual(err.getvalue(),
                         "check_packages: %s: files owned by marlowe:marlowe (0:0)\n"
                         "check_packages: %s: neither a wheel nor a source package\n"
                         % (bad, other))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.checker.main([good]), 0)
            self.assertEqual(self.checker.main([]), 2)

    def test_this_machine_is_what_is_looked_for(self):
        words = self.checker.machine_words()
        self.assertIn(os.path.expanduser("~"), words)
        self.assertEqual([word for word in words if word.lower() in self.checker.ORDINARY_NAMES],
                         [])


class FullRunTests(unittest.TestCase):
    """tools/run_full.py, which runs the suite on GitHub's machines."""

    def test_allowed_skips_are_reasons_the_tests_give(self):
        full = importlib.import_module("tools.run_full")
        with open(os.path.join(ROOT, "tests", "test_metacrud.py"), encoding="utf-8") as handle:
            suite = handle.read()
        self.assertEqual(sorted(full.ALLOWED_SKIPS), ["linux", "windows"])
        for system, reasons in full.ALLOWED_SKIPS.items():
            for reason in reasons:
                with self.subTest(system=system, reason=reason):
                    self.assertIn('"%s"' % reason, suite)

    def test_skips_are_reported_allowed_or_not(self):
        full = importlib.import_module("tools.run_full")
        test = FullRunTests("test_skips_are_reported_allowed_or_not")
        lines = full.skip_lines([(test, "needs Windows"), (test, "qpdf not installed")],
                                full.ALLOWED_SKIPS["linux"])
        self.assertEqual(lines, ["allowed: %s: needs Windows" % test.id(),
                                 "not allowed: %s: qpdf not installed" % test.id()])


# A library reader for CompressedTarTrialTests that runs anywhere.
PYTHON_TAR_READER = """\
import os
import sys
import tarfile

with tarfile.open(sys.argv[1]) as archive:
    for member in archive.getmembers():
        if member.isfile():
            target = os.path.join(sys.argv[2], *member.name.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(archive.extractfile(member).read())
"""


def python_tar_command(folder):
    """The command of the trial's library reader made of PYTHON_TAR_READER."""
    return [sys.executable, os.path.join(folder, "read.py")], "Python tarfile"


class CompressedTarTrialTests(Base):
    """tools/try_compressed_tar.py, which tries compressed archives on GitHub's machines."""

    def setUp(self):
        super().setUp()
        self.trial = importlib.import_module("tools.try_compressed_tar")

    def trial_output(self, readers):
        """The exit status and printed lines of the trial with these readers."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = self.trial.main(readers)
        return status, out.getvalue().splitlines()

    def test_control_archives_are_the_original_compressed(self):
        plain = self.trial.plain_archive()
        for path in self.trial.controls(self.dir):
            with self.subTest(archive=os.path.basename(path)):
                suffix = path[path.index(".tar"):]
                self.assertEqual(rb(path), self.trial.FORMS[suffix](plain))

    def test_library_readers_read_only_forms_the_trial_builds(self):
        for name, library in self.trial.LIBRARIES.items():
            with self.subTest(reader=name):
                self.assertTrue(library.offered)
                self.assertLessEqual(set(library.offered), set(self.trial.FORMS))
                self.assertTrue(all(text.strip() for text in library.files.values()))
                shared = [other.files for other in self.trial.LIBRARIES.values()
                          if other.program == library.program]
                self.assertTrue(all(files == library.files for files in shared))

    def test_a_library_reader_runs_on_the_forms_it_offers(self):
        reader = self.trial.Library("python", {"read.py": PYTHON_TAR_READER},
                                    python_tar_command, (".tar.gz",), ())
        with mock.patch.dict(self.trial.LIBRARIES, {"python": reader}):
            status, lines = self.trial_output(["python"])
        self.assertEqual(lines, ["python: Python tarfile", "  trial.tar: not offered",
                                 "  trial.tar.gz: ok", "  trial.tar.bz2: not offered",
                                 "  trial.tar.xz: not offered", "  control.tar: not offered",
                                 "  control.tar.gz: ok", "  control.tar.bz2: not offered",
                                 "  control.tar.xz: not offered"])
        self.assertEqual(status, 0)

    def test_a_library_reader_that_cannot_run_is_reported_and_fails(self):
        with mock.patch.dict(os.environ, {"COMMONS_COMPRESS_JARS": ""}):
            status, lines = self.trial_output(["commons-compress"])
        self.assertEqual(lines, ["commons-compress: needs the Commons Compress jars "
                                 "in COMMONS_COMPRESS_JARS"])
        self.assertEqual(status, 1)

    def test_each_archive_is_metacruds_header_then_the_original(self):
        trial = self.trial
        plain = trial.plain_archive()
        for path in trial.build(self.dir):
            with self.subTest(archive=os.path.basename(path)):
                with tarfile.open(path) as archive:
                    self.assertEqual({member.name: archive.extractfile(member).read()
                                      for member in archive.getmembers()}, trial.MEMBERS)
                    self.assertIn("METACRUD.block", archive.pax_headers)
                suffix = path[path.index(".tar"):]
                self.assertTrue(rb(path).endswith(trial.FORMS[suffix](plain)))


class IndependentParserTests(Base):
    """Files we have written must still open in other software and show our values."""

    def test_images_with_pillow(self):
        if not have("PIL"):
            self.skipTest("Pillow not installed")
        from PIL import Image, ImageChops
        for name in ("sample.png", "sample.jpg", "sample_exif.jpg"):
            path = self.copy(name)
            self.fill(path)
            with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                b.load()
                self.assertIsNone(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
                self.assertEqual(dict(a.getexif()), dict(b.getexif()))
                self.assertIn(b"Jane Doe", b.info.get("xmp") or b.info.get("XML:com.adobe.xmp", "").encode())

    def large_jpeg(self, name):
        """A copy of a JPEG given more metadata than one segment holds."""
        path = self.copy(name)
        md = self.fill(path)
        md.set("dc:description", ["caf\u00e9 \u2603 <&> " * 20000])
        md.set("local:notes", ["n" * 90000])
        metacrud.write(path, md)
        return path, md

    def exiftool(self, *args):
        result = subprocess.run(["exiftool"] + list(args), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8")

    def test_large_jpeg_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                path, md = self.large_jpeg(name)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Description"], md.get("dc:description")[0])
                # exiftool prints a long value of a tag it does not know only with -b.
                self.assertEqual(self.exiftool("-b", "-XMP-local:Notes", path),
                                 md.get("local:notes")[0])
                self.assertEqual(tags["XMP-dc:Title"], md.get("dc:title")[0])
                self.assertEqual(tags["XMP-dc:Creator"], md.get("dc:creator"))
                self.assertEqual(tags["XMP-local:Project"], "Apollo")
                # Whatever exiftool finds wrong with the image was there before.
                verdict = ["-validate", "-warning", "-a", "-s3"]
                self.assertEqual(self.exiftool(*verdict + [path]),
                                 self.exiftool(*verdict + [os.path.join(FIXTURES, name)]))

    def test_jpeg_exiftool_enlarged_is_read(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        path = self.copy("sample_exif.jpg")
        self.fill(path)
        notes = os.path.join(self.dir, "notes.txt")
        with open(notes, "w", encoding="utf-8", newline="") as fh:
            fh.write("caf\u00e9 " * 40000)
        self.exiftool("-q", "-overwrite_original", "-XMP-dc:Source<=" + notes, path)
        self.assertIn(b"http://ns.adobe.com/xmp/extension/", rb(path))
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:source"), ["caf\u00e9 " * 40000])
        self.assertEqual(md.get("local:project"), ["Apollo"])
        self.assertEqual(md.notes, [])

    def test_gif_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in GifTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", "-validate", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(tags["ExifTool:Validate"], "OK")

    def test_gif_exiftool_wrote_is_read_and_changed(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in GifTests.SAMPLES + ("sample_87a.gif",):
            with self.subTest(name):
                path = self.copy(name)
                self.exiftool("-overwrite_original", "-XMP-dc:Title=By exiftool",
                              "-XMP-dc:Subject=one", "-XMP-dc:Subject=two", path)
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["By exiftool"])
                self.assertEqual(md.get("dc:subject"), ["one", "two"])
                md.set("dc:title", ["By metacrud"])
                metacrud.write(path, md)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], "By metacrud")
                self.assertEqual(tags["XMP-dc:Subject"], ["one", "two"])

    def test_gif_frames_with_pillow(self):
        if not have("PIL"):
            self.skipTest("Pillow not installed")
        from PIL import Image
        for name in GifTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                    self.assertEqual(b.n_frames, a.n_frames)
                    self.assertEqual(b.info.get("loop"), a.info.get("loop"))
                    self.assertEqual(b.info.get("comment"), a.info.get("comment"))
                    for frame in range(a.n_frames):
                        a.seek(frame)
                        b.seek(frame)
                        self.assertEqual(b.convert("RGB").tobytes(), a.convert("RGB").tobytes())
                        self.assertEqual(b.info.get("duration"), a.info.get("duration"))

    def test_webp_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in WebpTests.SIMPLE + WebpTests.EXTENDED:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", "-validate",
                                                "-warning", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(tags["ExifTool:Validate"], "OK")

    def test_webp_exiftool_wrote_is_read_and_changed(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in WebpTests.SIMPLE + WebpTests.EXTENDED:
            with self.subTest(name):
                path = self.copy(name)
                self.exiftool("-overwrite_original", "-XMP-dc:Title=By exiftool",
                              "-XMP-dc:Subject=one", "-XMP-dc:Subject=two", path)
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["By exiftool"])
                md.set("dc:title", ["By metacrud"])
                metacrud.write(path, md)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], "By metacrud")
                self.assertEqual(tags["XMP-dc:Subject"], ["one", "two"])

    def test_webp_frames_with_pillow(self):
        if not have("PIL"):
            self.skipTest("Pillow not installed")
        from PIL import Image
        for name in WebpTests.SIMPLE + WebpTests.EXTENDED:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                    self.assertEqual((b.size, b.mode), (a.size, a.mode))
                    self.assertEqual(b.n_frames, a.n_frames)
                    self.assertEqual(b.info.get("exif"), a.info.get("exif"))
                    self.assertIn(b"<x:xmpmeta", b.info["xmp"])
                    for frame in range(a.n_frames):
                        a.seek(frame)
                        b.seek(frame)
                        self.assertEqual(b.tobytes(), a.tobytes())
                        self.assertEqual(b.info.get("duration"), a.info.get("duration"))

    def test_tiff_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in TiffTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                # Pillow's samples lack tags exiftool wants; nothing may be added to that.
                verdict = self.exiftool("-validate", "-warning", "-error", "-a", path)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(self.exiftool("-validate", "-warning", "-error", "-a", path),
                                 verdict)

    def test_tiff_exiftool_wrote_is_read_and_changed(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in TiffTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.exiftool("-overwrite_original", "-XMP-dc:Title=By exiftool",
                              "-XMP-dc:Subject=one", "-XMP-dc:Subject=two", path)
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["By exiftool"])
                md.set("dc:title", ["By metacrud"])
                metacrud.write(path, md)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], "By metacrud")
                self.assertEqual(tags["XMP-dc:Subject"], ["one", "two"])

    def test_tiff_pages_with_pillow(self):
        if not have("PIL"):
            self.skipTest("Pillow not installed")
        from PIL import Image
        for name in TiffTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                    self.assertEqual((b.size, b.mode, b.n_frames), (a.size, a.mode, a.n_frames))
                    self.assertIn(b"<x:xmpmeta", bytes(b.tag_v2[700]))
                    self.assertEqual({tag: value for tag, value in b.tag_v2.items() if tag != 700},
                                     dict(a.tag_v2.items()))
                    for frame in range(a.n_frames):
                        a.seek(frame)
                        b.seek(frame)
                        self.assertEqual(b.tobytes(), a.tobytes())

    def test_svg_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in SvgTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                # exiftool takes a file whose packet is near its start for a plain
                # XMP file and then names what it finds after the elements around it.
                title = tags.get("XMP-dc:Title", tags.get("XMP-dc:SvgMetadataTitle"))
                creator = tags.get("XMP-dc:Creator", tags.get("XMP-dc:SvgMetadataCreator"))
                self.assertEqual(title, TRICKY[0][1][0])
                self.assertEqual(creator, ["Jane Doe", "Bob Roe"])

    def drawing(self, root):
        """Every element of an SVG outside the XMP packet, with its attributes and text."""
        inside = {id(e) for packet in root.iter("{adobe:ns:meta/}xmpmeta") for e in packet.iter()}
        return [(e.tag, sorted(e.attrib.items()), (e.text or "").strip())
                for e in root.iter() if id(e) not in inside]

    def test_svg_with_xmllint_and_rsvg(self):
        """A strict parser takes the file, and it is drawn pixel for pixel as before."""
        if not shutil.which("xmllint") or not shutil.which("rsvg-convert"):
            self.skipTest("xmllint or rsvg-convert not installed")
        for name in SvgTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = subprocess.run(["rsvg-convert", path], capture_output=True)
                self.fill(path)
                after = subprocess.run(["rsvg-convert", path], capture_output=True)
                checked = subprocess.run(["xmllint", "--noout", path], capture_output=True)
                self.assertEqual((checked.returncode, checked.stderr), (0, b""))
                self.assertEqual((before.returncode, after.returncode), (0, 0))
                self.assertEqual(after.stdout, before.stdout)

    def test_xml_with_xmllint(self):
        if not shutil.which("xmllint"):
            self.skipTest("xmllint not installed")
        for name in XmlTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                checked = subprocess.run(["xmllint", "--noout", path], capture_output=True)
                self.assertEqual((checked.returncode, checked.stderr), (0, b""))
        # In canonical form the file is the same but for the one instruction.
        path = self.copy("sample.xml")
        before = subprocess.run(["xmllint", "--c14n", path], capture_output=True)
        self.fill(path)
        after = subprocess.run(["xmllint", "--c14n", path], capture_output=True)
        self.assertEqual((before.returncode, after.returncode, after.stderr), (0, 0, b""))
        added = re.findall(rb"<\?metacrud .*?\?>\n", unix_lines(after.stdout), flags=re.S)
        self.assertEqual(len(added), 1)
        self.assertEqual(unix_lines(after.stdout).replace(added[0], b""),
                         unix_lines(before.stdout))

    def test_wav_and_avi_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in RiffMediaTests.FORMS:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", "-validate",
                                                "-warning", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(tags["ExifTool:Validate"], "OK")

    def decoded(self, ffmpeg, path):
        """A checksum of every decoded frame of sound and picture, as ffmpeg sees them."""
        result = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "framemd5", "-"],
                                capture_output=True)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return result.stdout

    def test_wav_and_avi_decode_the_same_with_ffmpeg(self):
        ffmpeg = ffmpeg_program()
        if not ffmpeg:
            self.skipTest("ffmpeg not installed")
        for name in RiffMediaTests.FORMS:
            with self.subTest(name):
                path = self.copy(name)
                before = self.decoded(ffmpeg, path)
                self.assertIn(b"\n0, ", before)
                self.fill(path)
                self.assertEqual(self.decoded(ffmpeg, path), before)

    def test_wav_with_mutagen(self):
        if not have("mutagen"):
            self.skipTest("mutagen not installed")
        from mutagen.wave import WAVE
        for name in RiffMediaTests.WAV:
            with self.subTest(name):
                path = self.copy(name)
                before = WAVE(path).info
                self.fill(path)
                after = WAVE(path).info
                self.assertEqual((after.length, after.sample_rate, after.channels),
                                 (before.length, before.sample_rate, before.channels))

    def test_mp3_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in Mp3Tests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", "-validate",
                                                "-warning", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(tags["ExifTool:Validate"], "OK")

    def test_mp3_decodes_the_same_with_ffmpeg(self):
        ffmpeg = ffmpeg_program()
        if not ffmpeg:
            self.skipTest("ffmpeg not installed")
        for name in Mp3Tests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = self.decoded(ffmpeg, path)
                self.assertIn(b"\n0, ", before)
                self.fill(path)
                self.assertEqual(self.decoded(ffmpeg, path), before)

    def test_mp3_with_mutagen(self):
        if not have("mutagen"):
            self.skipTest("mutagen not installed")
        from mutagen.mp3 import MP3
        for name in Mp3Tests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = MP3(path)
                kept = {key: str(value) for key, value in (before.tags or {}).items()}
                self.fill(path)
                after = MP3(path)
                self.assertEqual(after.info.length, before.info.length)
                ours = [key for key in after.tags if key.startswith("PRIV:XMP:")]
                self.assertEqual(len(ours), 1)
                shown = [key for key in after.tags if key[:4] in ("TIT2", "TPE1", "COMM")]
                self.assertEqual({key: str(value) for key, value in after.tags.items()
                                  if key not in ours + shown},
                                 {key: value for key, value in kept.items()
                                  if key[:4] not in ("TIT2", "TPE1")})
                self.assertEqual(after.tags["TIT2"].text, TRICKY[0][1])
                self.assertEqual(after.tags["COMM::XXX"].text, TRICKY[3][1])
                if after.tags.version[1] == 4:
                    self.assertEqual(after.tags["TPE1"].text, TRICKY[1][1])
                else:
                    self.assertNotIn("TPE1", after.tags)
                # A tagger that saves the file again keeps the packet.
                after.save()
                self.assertEqual(metacrud.read(path).get("local:project"), ["Apollo"])

    def test_flac_with_flac_and_metaflac(self):
        if not shutil.which("flac") or not shutil.which("metaflac"):
            self.skipTest("flac or metaflac not installed")
        for name in FlacTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tested = subprocess.run(["flac", "-t", "-s", path], capture_output=True)
                self.assertEqual((tested.returncode, tested.stderr), (0, b""))
                shown = subprocess.run(["metaflac", "--show-tag=TITLE", "--show-tag=ARTIST",
                                        path], capture_output=True)
                self.assertEqual(shown.stdout.decode("utf-8").upper().splitlines(),
                                 [("TITLE=" + TRICKY[0][1][0]).upper(), "ARTIST=JANE DOE",
                                  "ARTIST=BOB ROE"])

    def test_flac_tagged_by_metaflac_is_read_and_changed(self):
        if not shutil.which("metaflac"):
            self.skipTest("metaflac not installed")
        path = self.copy("sample.flac")
        self.fill(path)
        subprocess.run(["metaflac", "--remove-tag=TITLE", "--set-tag=title=By metaflac",
                        "--set-tag=GENRE=Test", path], check=True)
        md = metacrud.read(path)
        self.assertEqual(md.get("dc:title"), ["By metaflac"])
        self.assertEqual(md.get("local:project"), ["Apollo"])
        md.set("dc:title", ["By metacrud"])
        metacrud.write(path, md)
        shown = subprocess.run(["metaflac", "--show-tag=TITLE", "--show-tag=GENRE", path],
                               capture_output=True)
        self.assertEqual(shown.stdout.splitlines(), [b"title=By metacrud", b"GENRE=Test"])

    def test_flac_decodes_the_same_with_ffmpeg(self):
        ffmpeg = ffmpeg_program()
        if not ffmpeg:
            self.skipTest("ffmpeg not installed")
        for name in FlacTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = self.decoded(ffmpeg, path)
                self.assertIn(b"\n0, ", before)
                self.fill(path)
                self.assertEqual(self.decoded(ffmpeg, path), before)

    def test_flac_with_mutagen(self):
        if not have("mutagen"):
            self.skipTest("mutagen not installed")
        from mutagen.flac import FLAC
        for name in FlacTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = FLAC(path)
                self.fill(path)
                after = FLAC(path)
                self.assertEqual(after.info.md5_signature, before.info.md5_signature)
                self.assertEqual(after["title"], [TRICKY[0][1][0]])
                self.assertEqual(after["artist"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(after.get("album"), before.get("album"))
                # A tagger that saves the file again keeps every value.
                after["genre"] = "Test"
                after.save()
                md = metacrud.read(path)
                self.assertEqual(md.get("local:project"), ["Apollo"])
                self.assertEqual(md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])

    def ogginfo(self, path):
        """What ogginfo finds wrong with a file, and the comments it shows."""
        result = subprocess.run(["ogginfo", path], capture_output=True)
        lines = result.stdout.decode("utf-8", "replace").splitlines()
        wrong = [line for line in lines if "WARNING" in line.upper() or "ERROR" in line.upper()]
        return result.returncode, wrong, [line.strip() for line in lines]

    def test_ogg_with_ogginfo(self):
        if not shutil.which("ogginfo"):
            self.skipTest("ogginfo not installed")
        for name in OggTests.SAMPLES:
            for extra in ("", "y" * 200000):
                with self.subTest(name, long=bool(extra)):
                    path = self.copy(name)
                    before = self.ogginfo(path)
                    md = self.fill(path)
                    md.set("local:extra", [extra])
                    metacrud.write(path, md)
                    code, wrong, lines = self.ogginfo(path)
                    self.assertEqual((code, wrong), before[:2])
                    self.assertIn(("TITLE=" + TRICKY[0][1][0]).upper(),
                                  [line.upper() for line in lines])
                    self.assertEqual([line for line in lines if line.startswith("Playback")],
                                     [line for line in before[2] if line.startswith("Playback")])

    def test_ogg_decodes_the_same_with_ffmpeg(self):
        ffmpeg = ffmpeg_program()
        if not ffmpeg:
            self.skipTest("ffmpeg not installed")
        for name in OggTests.SAMPLES:
            for extra in ("", "y" * 200000):
                with self.subTest(name, long=bool(extra)):
                    path = self.copy(name)
                    before = self.decoded(ffmpeg, path)
                    self.assertIn(b"\n0, ", before)
                    md = self.fill(path)
                    md.set("local:extra", [extra])
                    metacrud.write(path, md)
                    self.assertEqual(self.decoded(ffmpeg, path), before)

    def test_ogg_with_mutagen(self):
        if not have("mutagen"):
            self.skipTest("mutagen not installed")
        from mutagen import File
        for name in OggTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = File(path)
                self.fill(path)
                after = File(path)
                self.assertEqual(after.info.length, before.info.length)
                self.assertEqual(after["title"], [TRICKY[0][1][0]])
                self.assertEqual(after["artist"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(after.get("album"), before.get("album"))
                # A tagger that saves the file again keeps every value.
                after["genre"] = "Test"
                after.save()
                md = metacrud.read(path)
                self.assertEqual(md.get("local:project"), ["Apollo"])
                self.assertEqual(md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])

    def test_ogg_tagged_by_vorbiscomment_is_read_and_changed(self):
        if not shutil.which("vorbiscomment"):
            self.skipTest("vorbiscomment not installed")
        path = self.copy("sample.ogg")
        self.fill(path)
        subprocess.run(["vorbiscomment", "-a", "-t", "GENRE=Test", path], check=True)
        md = metacrud.read(path)
        self.assertEqual(md.get("local:project"), ["Apollo"])
        md.set("dc:title", ["By metacrud"])
        metacrud.write(path, md)
        listed = subprocess.run(["vorbiscomment", "-l", path], capture_output=True)
        shown = listed.stdout.decode("utf-8").splitlines()
        self.assertIn("TITLE=By metacrud", shown)
        self.assertIn("GENRE=Test", shown)

    def test_mp4_with_exiftool(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        for name in Mp4Tests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                self.fill(path)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", "-validate",
                                                "-warning", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], TRICKY[0][1][0])
                self.assertEqual(tags["XMP-dc:Creator"], ["Jane Doe", "Bob Roe"])
                self.assertEqual(tags["ExifTool:Validate"], "OK")

    def test_mp4_exiftool_wrote_is_read_and_changed(self):
        if not shutil.which("exiftool"):
            self.skipTest("exiftool not installed")
        # exiftool does not write to a file in fragments.
        for name in ("sample.mp4", "sample_faststart.mp4", "sample.m4a"):
            with self.subTest(name):
                path = self.copy(name)
                self.exiftool("-overwrite_original", "-XMP-dc:Title=By exiftool",
                              "-XMP-dc:Subject=one", "-XMP-dc:Subject=two", path)
                md = metacrud.read(path)
                self.assertEqual(md.get("dc:title"), ["By exiftool"])
                md.set("dc:title", ["By metacrud"])
                metacrud.write(path, md)
                tags = json.loads(self.exiftool("-j", "-G1", "-XMP:all", path))[0]
                self.assertEqual(tags["XMP-dc:Title"], "By metacrud")
                self.assertEqual(tags["XMP-dc:Subject"], ["one", "two"])

    def test_mp4_decodes_the_same_with_ffmpeg(self):
        ffmpeg = ffmpeg_program()
        if not ffmpeg:
            self.skipTest("ffmpeg not installed")
        for name in Mp4Tests.SAMPLES + ("sample_exiftool.mp4",):
            with self.subTest(name):
                path = self.copy(name)
                before = self.decoded(ffmpeg, path)
                self.assertIn(b"\n0, ", before)
                self.fill(path)
                self.assertEqual(self.decoded(ffmpeg, path), before)

    def test_mp4_with_mutagen(self):
        if not have("mutagen"):
            self.skipTest("mutagen not installed")
        from mutagen.mp4 import MP4
        for name in Mp4Tests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = MP4(path)
                self.fill(path)
                after = MP4(path)
                self.assertEqual(after.info.length, before.info.length)
                self.assertEqual(dict(after.tags or {}), dict(before.tags or {}))

    def test_epub_with_epubcheck(self):
        if not shutil.which("epubcheck"):
            self.skipTest("epubcheck not installed")
        for name in EpubTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                # By its path: on Windows it may be a script, which a bare name does not start.
                epubcheck = shutil.which("epubcheck")
                before = subprocess.run([epubcheck, "--quiet", path], capture_output=True)
                EpubTests.fill_book(self, path)
                after = subprocess.run([epubcheck, "--quiet", path], capture_output=True)
                self.assertEqual(after.returncode, before.returncode, after.stderr)

    def test_zip_with_unzip_and_zip(self):
        if not shutil.which("unzip") or not shutil.which("zip"):
            self.skipTest("zip or unzip not installed")
        for name in ZipTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                listed = subprocess.run(["unzip", "-Z1", path], capture_output=True).stdout
                md = metacrud.read(path)
                md.set("dc:title", ["Reef survey"])
                metacrud.write(path, md)
                shown = subprocess.run(["unzip", "-z", path], capture_output=True)
                self.assertIn(b"dc:title = Reef survey\n", unix_lines(shown.stdout))
                tested = subprocess.run(["zip", "-T", path], capture_output=True)
                self.assertEqual(tested.returncode, 0, tested.stdout)
                again = subprocess.run(["unzip", "-Z1", path], capture_output=True).stdout
                self.assertEqual(again, listed)

    def test_svg_saved_again_by_inkscape(self):
        if not shutil.which("inkscape"):
            self.skipTest("Inkscape not installed")
        path = self.copy("sample.svg")
        md = self.fill(path)
        saved = os.path.join(self.dir, "saved.svg")
        result = subprocess.run(["inkscape", path, "--export-filename=" + saved],
                                capture_output=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(metacrud.read(saved), md)
        metacrud.write(saved, md)
        self.assertEqual(metacrud.read(saved), md)

    def test_netcdf_with_ncdump(self):
        if not shutil.which("ncdump"):
            self.skipTest("ncdump not installed")
        for name in NetcdfTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = subprocess.run(["ncdump", path], capture_output=True)
                self.assertEqual(self.run_cli("set", path, "title=Reef survey",
                                              "local:station=R-17",
                                              "column[depth].qudt:hasUnit=unit:M")[0], 0)
                after = subprocess.run(["ncdump", path], capture_output=True)
                self.assertEqual((before.returncode, after.returncode, after.stderr), (0, 0, b""))
                shown = unix_lines(after.stdout)
                for value in (b'"Reef survey"', b'"R-17"', b'"unit:M"'):
                    self.assertIn(value, shown)
                # The values of the variables are as they were.
                self.assertEqual(shown.split(b"\ndata:\n")[1],
                                 unix_lines(before.stdout).split(b"\ndata:\n")[1])

    @unittest.skipUnless(have("h5py"), "h5py is not installed")
    def test_hdf5_with_h5dump(self):
        if not shutil.which("h5dump"):
            self.skipTest("h5dump not installed")
        for name in ("sample.h5", "sample_nc4.nc"):
            with self.subTest(name):
                path = self.copy(name)
                before = subprocess.run(["h5dump", path], capture_output=True)
                # A title no sample holds yet, so that it is written under its own name.
                self.assertEqual(self.run_cli("set", path, "title=Coral survey",
                                              "local:station=R-17")[0], 0)
                after = subprocess.run(["h5dump", path], capture_output=True)
                self.assertEqual((before.returncode, after.returncode, after.stderr), (0, 0, b""))
                shown = unix_lines(after.stdout)
                for attribute in (b'ATTRIBUTE "dc:title"', b'"Coral survey"',
                                  b'ATTRIBUTE "local:station"', b'"R-17"'):
                    self.assertIn(attribute, shown)

    def duckdb_rows(self, query, path):
        """What DuckDB answers to a query about a file, with the file closed
        again afterwards: Windows does not replace a file that is open."""
        import duckdb
        with duckdb.connect() as connection:
            return connection.execute(query, [path]).fetchall()

    def test_parquet_with_duckdb(self):
        if not have("duckdb"):
            self.skipTest("DuckDB is not installed")
        for name in ParquetTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                rows = self.duckdb_rows("SELECT * FROM read_parquet(?)", path)
                self.fill(path)
                self.assertEqual(self.duckdb_rows("SELECT * FROM read_parquet(?)", path), rows)
                pairs = dict(self.duckdb_rows("SELECT key, value FROM parquet_kv_metadata(?)",
                                              path))
                self.assertEqual(pairs[b"dc:title"].decode("utf-8"), TRICKY[0][1][0])
                self.assertEqual(pairs[b"local:project"], b"Apollo")

    def test_tiff_with_tiffinfo(self):
        if not shutil.which("tiffinfo"):
            self.skipTest("tiffinfo not installed")
        for name in TiffTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = subprocess.run(["tiffinfo", path], capture_output=True, text=True)
                self.fill(path)
                after = subprocess.run(["tiffinfo", path], capture_output=True, text=True)
                self.assertEqual((after.returncode, after.stderr), (0, ""))
                self.assertEqual(after.stdout.count("TIFF Directory"),
                                 before.stdout.count("TIFF Directory"))
                self.assertIn("XMLPacket", after.stdout)

    def test_svg_drawing_with_an_xml_parser(self):
        """Parsed by the standard library, the drawing is the same but for the packet."""
        for name in SvgTests.SAMPLES:
            with self.subTest(name):
                path = self.copy(name)
                before = self.drawing(ET.fromstring(rb(path)))
                self.fill(path)
                after = self.drawing(ET.fromstring(rb(path)))
                added = ("{http://www.w3.org/2000/svg}metadata", [], "")
                if name == "sample.svg":
                    self.assertEqual(after[1], added)
                    del after[1]
                self.assertEqual(after, before)

    def test_notebook_with_nbformat(self):
        if not have("nbformat"):
            self.skipTest("nbformat not installed")
        import nbformat
        path = self.copy("sample.ipynb")
        before = nbformat.read(path, as_version=4)
        self.fill(path)
        after = nbformat.read(path, as_version=4)
        nbformat.validate(after)
        self.assertEqual(after.metadata["title"], TRICKY[0][1][0])
        self.assertEqual([author["name"] for author in after.metadata["authors"]],
                         ["Jane Doe", "Bob Roe"])
        self.assertEqual(after.cells, before.cells)
        # Saved again by nbformat, as Jupyter would, nothing is lost and nothing moves.
        nbformat.write(after, path)
        self.assertEqual(metacrud.read(path).get("local:long"), ["x" * 5000])
        again = rb(path)
        self.fill(path)
        self.assertEqual(rb(path), again)

    def test_large_jpeg_with_pillow(self):
        if not have("PIL"):
            self.skipTest("Pillow not installed")
        from PIL import Image, ImageChops
        for name in ("sample.jpg", "sample_exif.jpg"):
            with self.subTest(name):
                path, _ = self.large_jpeg(name)
                with Image.open(os.path.join(FIXTURES, name)) as a, Image.open(path) as b:
                    b.load()
                    self.assertIsNone(
                        ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
                    self.assertEqual(dict(a.getexif()), dict(b.getexif()))
                    self.assertIn(b"Jane Doe", b.info.get("xmp"))

    def test_pdf_with_pypdf(self):
        if not have("pypdf"):
            self.skipTest("pypdf not installed")
        import pypdf
        for name in ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf"):
            path = self.copy(name)
            self.fill(path)
            before = pypdf.PdfReader(os.path.join(FIXTURES, name))
            after = pypdf.PdfReader(path)
            self.assertEqual(len(after.pages), len(before.pages))
            self.assertEqual([p.extract_text() for p in after.pages],
                             [p.extract_text() for p in before.pages])
            self.assertEqual(after.metadata.title, TRICKY[0][1][0])
            self.assertEqual(after.metadata.author, "Jane Doe; Bob Roe")
            self.assertEqual(after.xmp_metadata.dc_creator, ["Jane Doe", "Bob Roe"])
            self.assertEqual(sorted(after.xmp_metadata.dc_subject), sorted(TRICKY[2][1]))

    def test_pdf_with_qpdf(self):
        if not shutil.which("qpdf"):
            self.skipTest("qpdf not installed")
        for name in ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf"):
            path = self.copy(name)
            self.fill(path)
            result = subprocess.run(["qpdf", "--check", path], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def after_signing(self, name):
        """Copies of a signed sample changed after signing, by what was done to each."""
        compacted = self.copy(name, "compacted.pdf")
        appended = self.copy(name, "appended.pdf")
        later = self.copy(name, "later.pdf")
        cleared = self.copy(name, "cleared.pdf")
        for value in ("one", "two", "three"):
            for path, compact in ((compacted, True), (appended, False), (later, False),
                                  (cleared, True)):
                md = metacrud.read(path)
                md.set("dc:title", ["Title " + value])
                md.set("local:project", [value])
                metacrud.write(path, md, compact=compact)
        metacrud.compact(later)
        md = metacrud.read(cleared)
        md.clear()
        metacrud.write(cleared, md)
        return {"edited": compacted, "edited without compacting": appended,
                "compacted later": later, "cleared": cleared}

    def test_signed_pdf_with_pdfsig(self):
        if not shutil.which("pdfsig"):
            self.skipTest("pdfsig (poppler-utils) not installed")
        for name in SIGNED_PDFS:
            paths = dict(self.after_signing(name), untouched=os.path.join(FIXTURES, name))
            for label, path in paths.items():
                with self.subTest(file=name, then=label):
                    result = subprocess.run(["pdfsig", "-nocert", path], capture_output=True,
                                            text=True)
                    self.assertEqual(result.stdout.count("Signature Validation:"), 1, result.stdout)
                    self.assertIn("Signature Validation: Signature is Valid.", result.stdout)

    def test_signed_pdf_with_pyhanko(self):
        if not have("pyhanko"):
            self.skipTest("pyHanko not installed")
        for name in SIGNED_PDFS:
            paths = self.after_signing(name)
            verdicts = {label: self.pyhanko_verdict(path) for label, path in paths.items()}
            for label, verdict in verdicts.items():
                with self.subTest(file=name, then=label):
                    self.assertEqual(verdict[:3], (True, True, True), verdict)
                    # Dropping updates must not change what a validator makes of the file.
                    self.assertEqual(verdict, verdicts["edited without compacting"])

    @staticmethod
    def pyhanko_verdict(path):
        """What pyHanko says of the file's one signature: whether the signed
        bytes are intact, the signature valid and the later changes allowed,
        then how it classes those changes."""
        from pyhanko.pdf_utils.reader import PdfFileReader
        from pyhanko.sign.validation import validate_pdf_signature
        from pyhanko_certvalidator import ValidationContext
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with open(path, "rb") as handle:
                signature, = PdfFileReader(handle, strict=False).embedded_signatures
                trusted = ValidationContext(trust_roots=[signature.signer_cert])
                status = validate_pdf_signature(signature, trusted)
        return status.intact, status.valid, status.docmdp_ok, status.modification_level.name

    def compacted(self, name):
        """A copy of a sample changed three times with nothing dropped, then compacted."""
        path = self.copy(name)
        for value in ("one", "two", "three"):
            md = metacrud.read(path)
            md.set("dc:title", ["Title " + value])
            metacrud.write(path, md, compact=False)
        metacrud.compact(path)
        return path

    def test_compacted_pdf_with_qpdf(self):
        if not shutil.which("qpdf"):
            self.skipTest("qpdf not installed")
        for name in ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf") + SIGNED_PDFS:
            with self.subTest(file=name):
                result = subprocess.run(["qpdf", "--check", self.compacted(name)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_compacted_pdf_with_pypdf(self):
        if not have("pypdf"):
            self.skipTest("pypdf not installed")
        import pypdf
        for name in ("sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf") + SIGNED_PDFS:
            with self.subTest(file=name):
                before = pypdf.PdfReader(os.path.join(FIXTURES, name))
                after = pypdf.PdfReader(self.compacted(name))
                self.assertEqual([page.extract_text() for page in after.pages],
                                 [page.extract_text() for page in before.pages])
                self.assertEqual(after.metadata.title, "Title three")

    def test_word_with_python_docx(self):
        if not have("docx"):
            self.skipTest("python-docx not installed")
        import docx
        path = self.copy("sample.docx")
        self.fill(path)
        doc = docx.Document(path)
        self.assertEqual(doc.core_properties.title, TRICKY[0][1][0])
        self.assertEqual(doc.core_properties.author, "Jane Doe; Bob Roe")
        self.assertEqual(doc.core_properties.keywords, "sales; finance; north-west")
        self.assertEqual([p.text for p in doc.paragraphs],
                         ["Sample document", "Body text of the sample Word file."])

    def test_powerpoint_with_python_pptx(self):
        if not have("pptx"):
            self.skipTest("python-pptx not installed")
        import pptx
        path = self.copy("sample.pptx")
        self.fill(path)
        prs = pptx.Presentation(path)
        self.assertEqual(prs.core_properties.title, TRICKY[0][1][0])
        self.assertEqual(prs.slides[0].shapes.title.text, "Sample deck")

    def test_excel_with_openpyxl(self):
        if not have("openpyxl"):
            self.skipTest("openpyxl not installed")
        import openpyxl
        path = self.copy("sample.xlsx")
        self.fill(path)
        wb = openpyxl.load_workbook(path)
        self.assertEqual(wb.properties.title, TRICKY[0][1][0])
        props = {p.name: p.value for p in wb.custom_doc_props.props}
        self.assertEqual(props["local:project"], "Apollo")
        self.assertEqual(props["column[air_temp].qudt:hasUnit"], "unit:DEG_C")
        self.assertEqual([[c.value for c in r] for r in wb.active.rows], [["a", "b"], [1, 2]])

    def test_opendocument_with_odfpy(self):
        if not have("odf"):
            self.skipTest("odfpy not installed")
        from odf import dc, meta
        from odf.opendocument import load
        for name in OdfTests.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                body = dict(OdfTests.parts(self, path))["content.xml"]
                self.fill(path)
                document = load(path)
                self.assertEqual(str(document.getElementsByType(dc.Title)[0]), TRICKY[0][1][0])
                self.assertEqual(str(document.getElementsByType(meta.InitialCreator)[0]),
                                 "Jane Doe; Bob Roe")
                self.assertEqual([str(keyword) for keyword in document.getElementsByType(meta.Keyword)],
                                 ["sales", "finance", "north-west"])
                named = {element.getAttribute("name"): str(element)
                         for element in document.getElementsByType(meta.UserDefined)}
                self.assertEqual(named["local:project"], "Apollo")
                self.assertEqual(named["column[air_temp].qudt:hasUnit"], "unit:DEG_C")
                self.assertEqual(dict(OdfTests.parts(self, path))["content.xml"], body)

    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not available")
    def test_opendocument_saved_again_by_libreoffice(self):
        profile = "-env:UserInstallation=" + pathlib.Path(self.dir, "profile").as_uri()
        saved = os.path.join(self.dir, "saved")
        for name in OdfTests.SAMPLES:
            with self.subTest(file=name):
                path = self.copy(name)
                expected = self.fill(path)
                result = subprocess.run(
                    ["soffice", profile, "--headless", "--convert-to", name.rsplit(".", 1)[1],
                     "--outdir", saved, path],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
                self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
                again = os.path.join(saved, name)
                self.assertNotEqual(rb(again), rb(path))
                got = metacrud.read(again)
                self.assertEqual(got, expected)
                self.assertEqual(got.prefixes, metacrud.read(path).prefixes)

    def test_csv_readable_by_csv_module_when_comments_skipped(self):
        import csv
        path = self.copy("sample.csv")
        self.fill(path)
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(line for line in fh if not line.startswith("#")))
        self.assertEqual(rows[0], ["timestamp", "air_temp", "wind_speed", "pressure"])
        self.assertEqual(len(rows), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
