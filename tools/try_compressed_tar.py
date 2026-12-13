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

"""Try compressed tar archives with metacrud's header as a first member.

A development tool, not part of the application: metacrud does not handle
compressed archives. This tries the way of doing it explored on GitHub
issue 98. The pax global header that holds metacrud's block is compressed
as a member of its own and put before the archive's original compressed
stream, which gzip, bzip2 and xz all allow. The tool builds such an
archive in each of the three forms, and in a fourth, the uncompressed tar
metacrud writes today, which shows a reader's trouble with metacrud's header
apart from trouble with compression. It builds a control archive in each
form without metacrud's header, and has each reader named list and extract them,
comparing the files with the originals. A reader that fails on a control
archive is at fault itself, whatever it does with the others.

    python tools/try_compressed_tar.py READER...

A reader is a tar program (tar, bsdtar, or a path to one), 7z, or one of
the library readers in LIBRARIES: a small program written the way the
library's users usually write it, which some libraries need told to read
past the first compressed member. Prints a line for each reader and
archive. Exit status 1 when any of them failed.
"""

import bz2
import gzip
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from typing import Callable, Dict, List, NamedTuple, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import metacrud  # noqa: E402  (found through ROOT, added above)

# The files in the trial archive.
MEMBERS = {
    "data.csv": b"time,depth\n2026-12-13T10:00,4.2\n",
    "notes/readme.txt": b"A trial archive.\n" * 40,
}


def stored(data: bytes) -> bytes:
    """The uncompressed form: the tar bytes as they are."""
    return data


# How each form the trial builds is made from tar bytes.
FORMS: Dict[str, Callable[[bytes], bytes]] = {
    ".tar": stored,
    ".tar.gz": gzip.compress,
    ".tar.bz2": bz2.compress,
    ".tar.xz": lzma.compress,
}
Files = List[Tuple[str, bytes]]
# A library reader's command before the archive, and what it is.
Prepared = Tuple[List[str], str]

JAVA_READER = """\
// Reads ARCHIVE into OUT with Apache Commons Compress. MODE "usual" uses
// the constructors most code calls; "concatenated" asks for every member.
import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.apache.commons.compress.archivers.tar.TarArchiveEntry;
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream;
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream;
import org.apache.commons.compress.compressors.gzip.GzipCompressorInputStream;
import org.apache.commons.compress.compressors.xz.XZCompressorInputStream;

public class Read {
    public static void main(String[] args) throws IOException {
        Path out = Paths.get(args[1]);
        boolean all = args[2].equals("concatenated");
        try (InputStream file = new BufferedInputStream(Files.newInputStream(Paths.get(args[0])));
             TarArchiveInputStream tar = new TarArchiveInputStream(decompressed(file, args[0], all))) {
            TarArchiveEntry entry;
            while ((entry = tar.getNextEntry()) != null) {
                if (!entry.isFile()) {
                    continue;
                }
                Path target = out.resolve(entry.getName());
                Files.createDirectories(target.getParent());
                Files.copy(tar, target);
            }
        }
    }

    static InputStream decompressed(InputStream in, String name, boolean all) throws IOException {
        if (name.endsWith(".tar")) {
            return in;
        }
        if (all) {
            if (name.endsWith(".gz")) {
                return GzipCompressorInputStream.builder()
                        .setInputStream(in).setDecompressConcatenated(true).get();
            }
            if (name.endsWith(".bz2")) {
                return new BZip2CompressorInputStream(in, true);
            }
            return XZCompressorInputStream.builder()
                    .setInputStream(in).setDecompressConcatenated(true).get();
        }
        if (name.endsWith(".gz")) {
            return new GzipCompressorInputStream(in);
        }
        if (name.endsWith(".bz2")) {
            return new BZip2CompressorInputStream(in);
        }
        return new XZCompressorInputStream(in);
    }
}
"""

RUST_MANIFEST = """\
[package]
name = "read"
version = "0.1.0"
edition = "2021"

[dependencies]
bzip2 = "0.6"
flate2 = "1.1"
tar = "0.4"
xz2 = "0.1"
"""

RUST_READER = """\
// Reads ARCHIVE into OUT with the tar crate. MODE "usual" uses the
// decoders most code uses; "multi" the ones that read every member.
use std::env;
use std::fs::File;
use std::io::{BufReader, Read};

use bzip2::read::{BzDecoder, MultiBzDecoder};
use flate2::read::{GzDecoder, MultiGzDecoder};
use xz2::read::XzDecoder;

fn decompressed(path: &str, multi: bool) -> Box<dyn Read> {
    let file = BufReader::new(File::open(path).expect("open the archive"));
    if path.ends_with(".tar") {
        Box::new(file)
    } else if path.ends_with(".gz") {
        if multi {
            Box::new(MultiGzDecoder::new(file))
        } else {
            Box::new(GzDecoder::new(file))
        }
    } else if path.ends_with(".bz2") {
        if multi {
            Box::new(MultiBzDecoder::new(file))
        } else {
            Box::new(BzDecoder::new(file))
        }
    } else if multi {
        Box::new(XzDecoder::new_multi_decoder(file))
    } else {
        Box::new(XzDecoder::new(file))
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut archive = tar::Archive::new(decompressed(&args[1], args[3] == "multi"));
    archive.unpack(&args[2]).expect("unpack the archive");
}
"""

NODE_READER = """\
// Reads ARCHIVE into OUT with node-tar, the package npm unpacks with.
"use strict";
const path = require("path");
const [, , root, archive, out] = process.argv;
const tar = require(path.join(root, "tar"));
tar.x({
  file: archive,
  cwd: out,
  sync: true,
  onwarn: (code, message) => {
    console.error(code + ": " + message);
    process.exitCode = 1;
  },
});
"""

GO_READER = """\
// Reads ARCHIVE into OUT with Go's standard library.
package main

import (
	"archive/tar"
	"compress/bzip2"
	"compress/gzip"
	"io"
	"os"
	"path/filepath"
	"strings"
)

func decompressed(path string, file io.Reader) (io.Reader, error) {
	if strings.HasSuffix(path, ".tar") {
		return file, nil
	}
	if strings.HasSuffix(path, ".gz") {
		return gzip.NewReader(file)
	}
	return bzip2.NewReader(file), nil
}

func main() {
	file, err := os.Open(os.Args[1])
	check(err)
	defer file.Close()
	stream, err := decompressed(os.Args[1], file)
	check(err)
	reader := tar.NewReader(stream)
	for {
		header, err := reader.Next()
		if err == io.EOF {
			return
		}
		check(err)
		if header.Typeflag != tar.TypeReg {
			continue
		}
		target := filepath.Join(os.Args[2], filepath.FromSlash(header.Name))
		check(os.MkdirAll(filepath.Dir(target), 0o755))
		content, err := io.ReadAll(reader)
		check(err)
		check(os.WriteFile(target, content, 0o644))
	}
}

func check(err error) {
	if err != nil {
		panic(err)
	}
}
"""

DOTNET_READER = """\
# Reads ARCHIVE into OUT with System.Formats.Tar, through GZipStream for .gz.
param([string]$Archive, [string]$Out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression, System.Formats.Tar
$file = [System.IO.File]::OpenRead($Archive)
try {
    $stream = $file
    if ($Archive.EndsWith('.gz')) {
        $stream = [System.IO.Compression.GZipStream]::new(
            $file, [System.IO.Compression.CompressionMode]::Decompress)
    }
    [System.Formats.Tar.TarFile]::ExtractToDirectory($stream, $Out, $false)
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 1
} finally {
    $file.Dispose()
}
"""


class Unavailable(Exception):
    """A library reader that cannot be run on this machine."""


class Library(NamedTuple):
    """A reader that is a small program using a library."""

    program: str                              # its folder, shared by its readers
    files: Dict[str, str]                     # the program's files by path
    command: Callable[[str], Prepared]        # writes nothing, may build
    offered: Tuple[str, ...]                  # the archive forms it reads
    arguments: Tuple[str, ...]                # after the archive and folder


def plain_archive() -> bytes:
    """The trial files as a tar archive in pax form."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name, content in MEMBERS.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mtime = 1797163200
            archive.addfile(info, io.BytesIO(content))
    return out.getvalue()


def metacrud_header(plain: bytes, folder: str) -> bytes:
    """The bytes metacrud puts before a plain archive when it is given a title."""
    path = os.path.join(folder, "plain.tar")
    with open(path, "wb") as handle:
        handle.write(plain)
    md = metacrud.read(path)
    md.set("dc:title", ["Trial"])
    metacrud.write(path, md)
    with open(path, "rb") as handle:
        whole = handle.read()
    if not whole.endswith(plain):
        raise SystemExit("try_compressed_tar: metacrud changed the archive itself")
    return whole[:len(whole) - len(plain)]


def build(folder: str) -> List[str]:
    """Write the trial archives into folder and return their paths."""
    plain = plain_archive()
    header = metacrud_header(plain, folder)
    paths = []
    for suffix, compress in FORMS.items():
        path = os.path.join(folder, "trial" + suffix)
        with open(path, "wb") as handle:
            handle.write(compress(header) + compress(plain))
        paths.append(path)
    return paths


def controls(folder: str) -> List[str]:
    """Write the trial files without metacrud's header, in each form, into
    folder and return their paths."""
    plain = plain_archive()
    paths = []
    for suffix, compress in FORMS.items():
        path = os.path.join(folder, "control" + suffix)
        with open(path, "wb") as handle:
            handle.write(compress(plain))
        paths.append(path)
    return paths


def files_in(folder: str) -> Files:
    """Every file under folder, as (name with forward slashes, content)."""
    found = []
    for where, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(where, name)
            with open(path, "rb") as handle:
                found.append((os.path.relpath(path, folder).replace(os.sep, "/"), handle.read()))
    return sorted(found)


def run(argv: List[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a reader, giving up after two minutes or the time given."""
    return subprocess.run(argv, capture_output=True, timeout=timeout)


def said(output: bytes) -> str:
    """The first lines a program wrote, on one line."""
    lines = [line.strip() for line in output.decode("utf-8", "replace").splitlines()
             if line.strip()]
    return " | ".join(lines[:3])[:400]


def with_tar(program: str, archive: str, out: str) -> List[str]:
    """Have a tar program list and extract the archive; what went wrong."""
    problems = []
    for argv in ([program, "-tvf", archive], [program, "-xf", archive, "-C", out]):
        result = run(argv)
        if result.returncode != 0 or result.stderr:
            problems.append("%s: exit %d: %s" % (argv[1], result.returncode,
                                                 result.stderr.decode("utf-8", "replace").strip()))
    return problems


def with_7z(program: str, archive: str, out: str) -> List[str]:
    """Have 7-Zip test the archive and take it apart in its two steps, the
    compressed file to a tar and the tar to files; what went wrong."""
    if archive.endswith(".tar"):
        result = run([program, "x", "-y", "-o" + out, archive])
        return [] if result.returncode == 0 else ["x: exit %d" % result.returncode]
    middle = out + "-tar"
    problems = []
    tested = run([program, "t", archive])
    if tested.returncode != 0:
        problems.append("t: exit %d" % tested.returncode)
    result = run([program, "x", "-y", "-o" + middle, archive])
    tars = os.listdir(middle) if os.path.isdir(middle) else []
    if result.returncode != 0 or len(tars) != 1:
        return problems + ["x: exit %d, made %s" % (result.returncode, tars)]
    result = run([program, "x", "-y", "-o" + out, os.path.join(middle, tars[0])])
    if result.returncode != 0:
        problems.append("x of the tar: exit %d" % result.returncode)
    return problems


def output_folder(reader: str, archive: str, folder: str) -> str:
    """A new, empty folder for what reader takes out of archive."""
    out = os.path.join(folder, "%s-%s" % (os.path.basename(reader), os.path.basename(archive)))
    os.mkdir(out)
    return out


def compared(out: str) -> List[str]:
    """Nothing when every file came out whole and nothing else came out."""
    found = files_in(out)
    if found != sorted(MEMBERS.items()):
        return ["extracted %s" % [name for name, _ in found]]
    return []


def check(reader: str, archive: str, folder: str) -> List[str]:
    """What went wrong when a tar program or 7-Zip read archive."""
    program = shutil.which(reader)
    if program is None:
        return ["not found"]
    out = output_folder(reader, archive, folder)
    is_7z = os.path.basename(program).lower().startswith("7z")
    problems = (with_7z if is_7z else with_tar)(program, archive, out)
    return problems + compared(out)


def check_library(name: str, command: List[str], archive: str, folder: str) -> List[str]:
    """What went wrong when a library reader read archive."""
    out = output_folder(name, archive, folder)
    result = run(command + [archive, out] + list(LIBRARIES[name].arguments))
    problems = [] if result.returncode == 0 else [
        "exit %d: %s" % (result.returncode, said(result.stderr))]
    return problems + compared(out)


def program_at(name: str) -> str:
    """The path of a program on PATH; Unavailable when there is none."""
    program = shutil.which(name)
    if program is None:
        raise Unavailable("needs " + name)
    return program


def java_command(folder: str) -> Prepared:
    """Read.java, run against the jars in the folder COMMONS_COMPRESS_JARS names."""
    jars = os.environ.get("COMMONS_COMPRESS_JARS", "")
    if not os.path.isdir(jars):
        raise Unavailable("needs the Commons Compress jars in COMMONS_COMPRESS_JARS")
    names = sorted(name[:-len(".jar")] for name in os.listdir(jars) if name.endswith(".jar"))
    return ([program_at("java"), "-cp", os.path.join(jars, "*"),
             os.path.join(folder, "Read.java")], ", ".join(names))


def rust_command(folder: str) -> Prepared:
    """The Rust reader, built with cargo; crates.io must be reachable."""
    built = run([program_at("cargo"), "build", "--release", "--quiet",
                 "--manifest-path", os.path.join(folder, "Cargo.toml")], timeout=900)
    if built.returncode != 0:
        raise Unavailable("cargo build failed: " + said(built.stderr))
    with open(os.path.join(folder, "Cargo.lock"), encoding="utf-8") as handle:
        crates = re.findall(r'name = "(bzip2|flate2|tar|xz2)"\nversion = "([^"]+)"',
                            handle.read())
    return ([os.path.join(folder, "target", "release", "read")],
            ", ".join("%s %s" % crate for crate in crates))


def node_command(folder: str) -> Prepared:
    """read.js, with the tar package that npm installed globally."""
    node, npm = program_at("node"), program_at("npm")
    root = run([npm, "root", "-g"]).stdout.decode("utf-8").strip()
    package = os.path.join(root, "tar", "package.json")
    if not os.path.isfile(package):
        raise Unavailable("needs the tar package: npm install -g tar")
    with open(package, encoding="utf-8") as handle:
        release = json.load(handle)["version"]
    return [node, os.path.join(folder, "read.js"), root], "tar " + release


def go_command(folder: str) -> Prepared:
    """read.go, run by the go command."""
    go = program_at("go")
    return [go, "run", os.path.join(folder, "read.go")], said(run([go, "version"]).stdout)


def dotnet_command(folder: str) -> Prepared:
    """read.ps1, run by PowerShell 7 on the .NET it is built on."""
    pwsh = program_at("pwsh")
    framework = run([pwsh, "-NoProfile", "-Command",
                     "[System.Runtime.InteropServices.RuntimeInformation]::FrameworkDescription"])
    return ([pwsh, "-NoProfile", "-File", os.path.join(folder, "read.ps1")],
            said(framework.stdout))


ALL_FORMS = tuple(FORMS)
RUST_FILES = {"Cargo.toml": RUST_MANIFEST, "src/main.rs": RUST_READER}
LIBRARIES: Dict[str, Library] = {
    "commons-compress": Library(
        "java", {"Read.java": JAVA_READER}, java_command, ALL_FORMS, ("usual",)),
    "commons-compress-concatenated": Library(
        "java", {"Read.java": JAVA_READER}, java_command, ALL_FORMS, ("concatenated",)),
    "rust": Library("rust", RUST_FILES, rust_command, ALL_FORMS, ("usual",)),
    "rust-multi": Library("rust", RUST_FILES, rust_command, ALL_FORMS, ("multi",)),
    "node-tar": Library("node", {"read.js": NODE_READER}, node_command, (".tar", ".tar.gz"), ()),
    "go": Library("go", {"read.go": GO_READER}, go_command, (".tar", ".tar.gz", ".tar.bz2"), ()),
    "dotnet": Library("dotnet", {"read.ps1": DOTNET_READER}, dotnet_command,
                      (".tar", ".tar.gz"), ()),
}


def prepared(library: Library, folder: str, done: Dict[str, Prepared]) -> Prepared:
    """A library reader's command, its program written and built the first
    time one of its readers is asked for."""
    if library.program not in done:
        where = os.path.join(folder, library.program)
        for name, text in library.files.items():
            path = os.path.join(where, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        done[library.program] = library.command(where)
    return done[library.program]


def version(reader: str) -> str:
    """The first line a reader prints about itself."""
    program = shutil.which(reader)
    if program is None:
        return reader + ": not found"
    is_7z = os.path.basename(program).lower().startswith("7z")
    result = run([program] if is_7z else [program, "--version"])
    lines = [line for line in result.stdout.decode("utf-8", "replace").splitlines()
             if line.strip()]
    return "%s: %s" % (reader, lines[0].strip() if lines else "no version")


def reported(archive: str, problems: List[str]) -> bool:
    """Print how a reader did with archive; whether it failed."""
    print("  %s: %s" % (os.path.basename(archive), "; ".join(problems) or "ok"))
    return bool(problems)


def read_with_program(reader: str, archives: List[str], folder: str) -> bool:
    """Have a tar program or 7-Zip read each archive; whether any failed."""
    print(version(reader))
    results = [reported(archive, check(reader, archive, folder)) for archive in archives]
    return any(results)


def read_with_library(name: str, archives: List[str], folder: str,
                      done: Dict[str, Prepared]) -> bool:
    """Have a library reader read each archive it offers; whether any failed."""
    library = LIBRARIES[name]
    try:
        command, about = prepared(library, folder, done)
    except Unavailable as reason:
        print("%s: %s" % (name, reason))
        return True
    print("%s: %s" % (name, about))
    failed = False
    for archive in archives:
        if not archive.endswith(library.offered):
            print("  %s: not offered" % os.path.basename(archive))
            continue
        failed = reported(archive, check_library(name, command, archive, folder)) or failed
    return failed


def main(readers: List[str]) -> int:
    """Build the archives, have each reader read each, print the results."""
    if not readers:
        raise SystemExit("usage: try_compressed_tar.py READER...")
    failed = False
    done: Dict[str, Prepared] = {}
    with tempfile.TemporaryDirectory() as folder:
        archives = build(folder) + controls(folder)
        for reader in readers:
            if reader in LIBRARIES:
                failed = read_with_library(reader, archives, folder, done) or failed
            else:
                failed = read_with_program(reader, archives, folder) or failed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
