"""Test suite.  Standard library only:

    python -m unittest discover -s tests -v

Extra checks with independent parsers (Pillow, pypdf, python-docx, python-pptx,
openpyxl, qpdf) run automatically when those are installed and are skipped
otherwise.
"""
import contextlib
import hashlib
import importlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

import imprint                                    # noqa: E402
from imprint import Metadata, ImprintError, parse_key   # noqa: E402
from imprint.cli import main as cli               # noqa: E402
from imprint import export, xmp                   # noqa: E402
from imprint.handlers import png as png_mod, jpeg as jpeg_mod  # noqa: E402

ALL = ["sample.txt", "sample.csv", "sample.png", "sample.jpg", "sample_exif.jpg",
       "sample.pdf", "sample_xrefstream.pdf", "sample_with_xmp.pdf",
       "sample.docx", "sample.pptx", "sample.xlsx"]

# One sample per comment style, plus the placement special cases.
TEXT_FAMILY = ["sample.py", "sample.sh", "sample_script", "sample.c", "sample.go", "sample.js",
               "sample.php", "sample.rs", "Sample.java", "sample.rb", "sample.pl", "sample.sql",
               "sample.rkt", "sample.bat", "sample.md", "sample_plain.md", "sample.html",
               "sample.css", "sample.ml", "sample.tex", "sample.f90", "sample.vb", "sample.ini",
               "Makefile", "sample.yaml", "sample.toml"]
ALL += TEXT_FAMILY

TRICKY = [
    ("dc:title", ["Q3 Sales \u2014 caf\u00e9 \u2603 \U0001F4C8"]),
    ("dc:creator", ["Jane Doe", "Bob Roe"]),
    ("dc:subject", ["sales", "finance", "north-west"]),
    ("dc:description", ["Line one\nLine two\n\twith a tab and <xml> & \"quotes\" = signs"]),
    ("xmpRights:Owner", ["Finance"]),
    ("imprint:project", ["Apollo"]),
    ("imprint:padded", ["  leading and trailing spaces  "]),
    ("imprint:empty", [""]),
    ("imprint:backslash", ["C:\\temp\\new file.txt \\n literal"]),
    ("imprint:long", ["x" * 5000]),
    ("qudt:hasUnit", ["unit:DEG_C"]),
    ("imprint:terminators", ["a --> b */ c *) d \\x3e e --\\x3e f"]),
]
SCOPED = [
    (("column", "air_temp"), "qudt:hasUnit", ["unit:DEG_C"]),
    (("column", "air_temp"), "dc:description", ["Air temperature at 2 m"]),
    (("column", "weird ] name = x"), "imprint:note", ["brackets and equals in the column name"]),
    (("sheet", "Summary"), "imprint:reviewed", ["yes"]),
]


def have(module):
    try:
        importlib.import_module(module)
        return True
    except Exception:
        return False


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
        self.dir = tempfile.mkdtemp(prefix="imprint-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def copy(self, name, as_name=None):
        dst = os.path.join(self.dir, as_name or name)
        shutil.copyfile(os.path.join(FIXTURES, name), dst)
        return dst

    def fill(self, path):
        md = imprint.read(path)
        md.declare_prefix("ex", "http://example.org/ns#")
        for key, values in TRICKY:
            md.set(key, values)
        for scope, key, values in SCOPED:
            md.set(key, values, scope)
        md.set("ex:custom", ["declared prefix"])
        imprint.write(path, md)
        return md

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli(list(argv))
        return code, out.getvalue(), err.getvalue()


class ModelTests(unittest.TestCase):
    def test_key_parsing(self):
        self.assertEqual(parse_key("title"), (None, "dc:title"))
        self.assertEqual(parse_key("project"), (None, "imprint:project"))
        self.assertEqual(parse_key("qudt:hasUnit"), (None, "qudt:hasUnit"))
        self.assertEqual(parse_key("column[air_temp].qudt:hasUnit"),
                         (("column", "air_temp"), "qudt:hasUnit"))
        self.assertEqual(parse_key(r"column[a \] b].owner"),
                         (("column", "a ] b"), "xmpRights:Owner"))
        for bad in ("has space", "1abc", "a:b:c", ""):
            with self.assertRaises(ImprintError):
                parse_key(bad)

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
        with self.assertRaises(ImprintError):
            md.set("nope:thing", ["x"])
        md.declare_prefix("nope", "http://example.org/nope/")
        md.set("nope:thing", ["x"])

    def test_single_valued_keys(self):
        md = Metadata()
        with self.assertRaises(ImprintError):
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


class CrudTests(Base):
    """Create, read, update and delete on every supported format."""

    def test_crud_every_format(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                before = imprint.read(path)
                expected = self.fill(path)

                got = imprint.read(path)                       # read
                self.assertEqual(got, expected)
                for key, values in TRICKY:
                    self.assertEqual(got.get(key), values, key)
                for scope, key, values in SCOPED:
                    self.assertEqual(got.get(key, scope), values)
                self.assertEqual(got.prefixes.get("ex"), "http://example.org/ns#")
                self.assertEqual(got.prefixes.get("unit"), "http://qudt.org/vocab/unit/")

                got.set("dc:title", ["Updated title"])            # update
                got.add("dc:creator", "Third Author")
                imprint.write(path, got)
                got = imprint.read(path)
                self.assertEqual(got.get("dc:title"), ["Updated title"])
                self.assertEqual(got.get("dc:creator"), ["Jane Doe", "Bob Roe", "Third Author"])

                self.assertEqual(got.delete("imprint:project"), 1)     # delete
                got.delete("qudt:hasUnit", ("column", "air_temp"))
                imprint.write(path, got)
                got = imprint.read(path)
                self.assertEqual(got.get("imprint:project"), [])
                self.assertEqual(got.get("qudt:hasUnit", ("column", "air_temp")), [])
                self.assertEqual(got.get("imprint:long"), ["x" * 5000])

                got.clear()                                      # delete everything
                imprint.write(path, got)
                self.assertEqual(imprint.read(path).entries, [])
                del before

    def test_clear_restores_original_bytes(self):
        """For formats where our slot is the only change, clearing gives back the exact original."""
        for name in ["sample.txt", "sample.csv", "sample.png", "sample.jpg",
                     "sample_exif.jpg"] + TEXT_FAMILY:
            with self.subTest(file=name):
                path = self.copy(name)
                original = sha(path)
                self.fill(path)
                self.assertNotEqual(sha(path), original)
                md = imprint.read(path)
                md.clear()
                imprint.write(path, md)
                self.assertEqual(sha(path), original)

    def test_write_is_idempotent(self):
        for name in ALL:
            with self.subTest(file=name):
                path = self.copy(name)
                md = self.fill(path)
                first = sha(path)
                imprint.write(path, imprint.read(path))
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
            self.assertTrue(data.startswith(b"# ---imprint 1.0---"))

    def test_csv_line_endings_and_bom(self):
        path = os.path.join(self.dir, "bom.csv")
        body = b"\xef\xbb\xbfa,b\r\n1,2\r\n"
        wb(path, body)
        self.fill(path)
        data = rb(path)
        self.assertTrue(data.startswith(b"\xef\xbb\xbf# ---imprint"))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertTrue(data.endswith(body[3:]))

    def test_utf16_text(self):
        path = os.path.join(self.dir, "wide.txt")
        wb(path, "\ufeffhello\r\nworld\r\n".encode("utf-16-le"))
        md = self.fill(path)
        self.assertEqual(imprint.read(path), md)
        text = rb(path).decode("utf-16")
        self.assertTrue(text.endswith("hello\r\nworld\r\n"))
        self.assertIn("# dc:creator = Jane Doe\r\n", text)

    def test_empty_text_file(self):
        path = os.path.join(self.dir, "empty.txt")
        wb(path, b"")
        md = self.fill(path)
        self.assertEqual(imprint.read(path), md)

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
        md = imprint.read(path)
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
            self.assertEqual(sorted(imprint.read(path).opaque), ["Budget", "Department"])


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
        "sample.md": ["---", "title: Front matter title", "tags: [a, b]", "---"],
        "sample.html": ["<!DOCTYPE html>"],
        "sample.css": ['@charset "UTF-8";'],
    }

    def test_required_first_lines_stay_first(self):
        for name, first in self.FIRST_LINES.items():
            with self.subTest(file=name):
                path = self.copy(name)
                self.fill(path)
                lines = rb(path).decode("utf-8").splitlines()
                self.assertEqual(lines[:len(first)], first)
                self.assertIn("---imprint 1.0---", lines[len(first)])

    def test_body_follows_block_unchanged(self):
        for name in TEXT_FAMILY:
            with self.subTest(file=name):
                path = self.copy(name)
                original = rb(path)
                self.fill(path)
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
        compilers = {
            "sample.c": (["gcc", "sample.c", "-o", "prog"], ["./prog"]),
            "sample.rs": (["rustc", "sample.rs", "-o", "prog"], ["./prog"]),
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
            self.assertEqual(yaml.safe_load(front), {"title": "Front matter title", "tags": ["a", "b"]})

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

    def test_script_without_extension_detected_by_shebang(self):
        path = self.copy("sample_script")
        self.assertEqual(imprint.handler_for(path).name, "code-hash")
        self.assertEqual(imprint.handler_for(self.copy("Makefile")).name, "code-hash")

    def test_php_without_opening_tag_is_refused(self):
        path = os.path.join(self.dir, "page.php")
        wb(path, b"<html><?php echo 1; ?></html>\n")
        self.assertEqual(imprint.read(path).entries, [])
        with self.assertRaises(ImprintError):
            self.fill(path)
        self.assertEqual(rb(path), b"<html><?php echo 1; ?></html>\n")

    def test_block_found_after_lines_are_added_above_it(self):
        path = self.copy("sample.c")
        expected = self.fill(path)
        wb(path, b"/* licence header added later */\n// another line\n" + rb(path))
        self.assertEqual(imprint.read(path), expected)
        md = imprint.read(path)
        md.set("dc:title", ["Moved"])
        imprint.write(path, md)
        data = rb(path)
        self.assertTrue(data.startswith(b"/* licence header added later */\n// another line\n// ---imprint"))
        self.assertEqual(data.count(b"---imprint 1.0---"), 1)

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
                md = imprint.read(path)
                self.assertEqual(md.get("dc:title"), ["Legacy title"])
                self.assertEqual(md.get("imprint:project"), ["Apollo"])
                self.assertEqual(md.get("qudt:hasUnit", ("column", "air_temp")), ["unit:DEG_C"])
                self.assertEqual(md.get("imprint:note", ("column", "air_temp")),
                                 ["scoped default-namespace key"])
                self.assertFalse([e for e in md.entries if e.key.startswith("fm" + ":")])
                self.assertNotIn("fm", md.prefixes)
                self.assertEqual(md.prefixes["imprint"], "urn:imprint:1.0/")

    def test_old_files_are_upgraded_on_save(self):
        for name in self.FILES:
            with self.subTest(file=name):
                path = self.copy(name)
                md = imprint.read(path)
                md.set("imprint:project", ["Artemis"])
                imprint.write(path, md)
                again = imprint.read(path)
                self.assertEqual(again, md)
                self.assertEqual(again.get("imprint:project"), ["Artemis"])
                if name.endswith(".docx"):
                    with zipfile.ZipFile(path) as z:
                        stored = z.read("docProps/custom.xml")
                elif name.endswith(".pdf"):
                    # A PDF keeps earlier revisions; only the newest one must be clean.
                    stored = rb(path)[len(rb(os.path.join(FIXTURES, name))):]
                else:
                    stored = rb(path)
                stored = stored.replace(b"written by " + self.OLD, b"")   # a value, not a marker
                self.assertNotIn(self.OLD, stored)
                self.assertIn(b"imprint", stored)


class SafetyTests(Base):
    def test_encrypted_pdf_refused_and_unchanged(self):
        path = self.copy("sample_encrypted.pdf")
        before = sha(path)
        with self.assertRaises(ImprintError):
            md = Metadata()
            md.set("dc:title", ["x"])
            imprint.write(path, md)
        self.assertEqual(sha(path), before)

    def test_wrong_extension_detected_by_content(self):
        path = self.copy("sample.png", "actually_png.txt")
        self.assertEqual(imprint.handler_for(path).name, "png")
        fake = os.path.join(self.dir, "fake.png")
        wb(fake, b"not an image")
        with self.assertRaises(ImprintError):
            imprint.handler_for(fake)

    def test_unsupported_format(self):
        path = os.path.join(self.dir, "thing.xyz")
        wb(path, b"\x00\x01\x02")
        with self.assertRaises(ImprintError):
            imprint.read(path)

    def test_truncated_files_refused(self):
        for name in ("sample.png", "sample.jpg", "sample.docx"):
            path = self.copy(name)
            data = rb(path)
            # A JPEG cut inside its image data still has an intact header, which is
            # all we touch, so cut that one inside the header instead.
            wb(path, data[:100] if name.endswith(".jpg") else data[:len(data) // 2])
            with self.assertRaises(ImprintError):
                self.fill(path)

    def test_jpeg_size_limit(self):
        path = self.copy("sample.jpg")
        before = sha(path)
        md = Metadata()
        md.set("imprint:big", ["y" * 70000])
        with self.assertRaises(ImprintError):
            imprint.write(path, md)
        self.assertEqual(sha(path), before)

    def test_many_pdf_updates_stay_readable(self):
        for name in ("sample.pdf", "sample_xrefstream.pdf"):
            path = self.copy(name)
            for i in range(12):
                md = imprint.read(path)
                md.set("imprint:counter", [str(i)])
                md.set("dc:title", ["Revision %d" % i])
                imprint.write(path, md)
            md = imprint.read(path)
            self.assertEqual(md.get("imprint:counter"), ["11"])
            self.assertEqual(md.get("dc:title"), ["Revision 11"])

    def test_backup_option(self):
        path = self.copy("sample.png")
        before = sha(path)
        md = Metadata()
        md.set("dc:title", ["x"])
        imprint.write(path, md, backup=True)
        self.assertEqual(sha(path + ".bak"), before)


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
                self.assertEqual(imprint.read(plain), expected)

                zpath = os.path.join(self.dir, name + ".zip")
                with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                    z.write(path, name)
                out = os.path.join(self.dir, "unzipped")
                with zipfile.ZipFile(zpath) as z:
                    z.extract(name, out)
                self.assertEqual(sha(os.path.join(out, name)), digest)
                self.assertEqual(imprint.read(os.path.join(out, name)), expected)

                tpath = os.path.join(self.dir, name + ".tar")
                with tarfile.open(tpath, "w") as t:
                    t.add(path, name)
                out = os.path.join(self.dir, "untarred")
                os.makedirs(out, exist_ok=True)
                with tarfile.open(tpath) as t:
                    member = t.getmember(name)
                    with t.extractfile(member) as src, open(os.path.join(out, name), "wb") as dst:
                        dst.write(src.read())
                self.assertEqual(imprint.read(os.path.join(out, name)), expected)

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
                    "imprint:formula=a=b+c")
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
            got = imprint.read(dst)
            for key, values in TRICKY:
                self.assertEqual(got.get(key), values, (name, key))
            for scope, key, values in SCOPED:
                self.assertEqual(got.get(key, scope), values)

    def test_errors_are_reported_cleanly(self):
        code, _, err = self.run_cli("list", os.path.join(self.dir, "missing.png"))
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("imprint:"))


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
        self.assertEqual(props["imprint:project"], "Apollo")
        self.assertEqual(props["column[air_temp].qudt:hasUnit"], "unit:DEG_C")
        self.assertEqual([[c.value for c in r] for r in wb.active.rows], [["a", "b"], [1, 2]])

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
