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

"""Regenerate the signed PDF samples in tests/fixtures from sample.pdf.

Needs pyHanko and cryptography.  The files are committed, so the test suite
itself needs neither.  Each run signs with a new certificate made for the
purpose, whose key is thrown away.

    sample_signed.pdf                 signed as it is
    sample_signed_after_metadata.pdf  given metadata twice, nothing dropped,
                                      and then signed
"""
import datetime
import os
import shutil
import sys
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import signers

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import metacrud                                    # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SIGNED = "sample_signed.pdf"
SIGNED_AFTER_METADATA = "sample_signed_after_metadata.pdf"


def throwaway_signer(folder: str) -> signers.SimpleSigner:
    """A signer with a self-signed certificate; its key is kept only in folder."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "metacrud test signer")])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    key_file, certificate_file = os.path.join(folder, "key.pem"), os.path.join(folder, "cert.pem")
    with open(key_file, "wb") as handle:
        handle.write(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    with open(certificate_file, "wb") as handle:
        handle.write(certificate.public_bytes(serialization.Encoding.PEM))
    return signers.SimpleSigner.load(key_file, certificate_file)


def sign(path: str, signer: signers.SimpleSigner) -> None:
    """Sign the PDF at path in place, as an incremental update."""
    with open(path, "rb") as handle:
        writer = IncrementalPdfFileWriter(handle, strict=False)
        signed = signers.sign_pdf(writer, signers.PdfSignatureMetadata(field_name="Signature"),
                                  signer=signer).getvalue()
    with open(path, "wb") as handle:
        handle.write(signed)


def describe(path: str, number: int) -> None:
    """Give the PDF a title and a description, keeping its earlier updates."""
    md = metacrud.read(path)
    md.set("dc:title", ["Title before signing %d" % number])
    md.set("dc:description", ["Described before signing %d" % number])
    metacrud.write(path, md, compact=False)


def main() -> None:
    plain = os.path.join(FIXTURES, SIGNED)
    described = os.path.join(FIXTURES, SIGNED_AFTER_METADATA)
    for target in (plain, described):
        shutil.copyfile(os.path.join(FIXTURES, "sample.pdf"), target)
    for number in (1, 2):
        describe(described, number)
    with tempfile.TemporaryDirectory() as folder:
        signer = throwaway_signer(folder)
        for target in (plain, described):
            sign(target, signer)
            print("wrote", target)


if __name__ == "__main__":
    main()
