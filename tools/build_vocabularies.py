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

"""Generate the bundled vocabulary indexes in metacrud/vocabularies/.

A development tool, not part of the application. It needs rdflib
(`pip install rdflib`) to read the published Turtle files; the application
only ever reads the small JSON indexes this script writes.

    python tools/build_vocabularies.py                 download the published files
    python tools/build_vocabularies.py --from-dir DIR  read them from a folder instead

Run it when a vocabulary is to be updated for a release, after changing the
version and address in SOURCES, and commit the JSON files it writes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(ROOT, "metacrud", "vocabularies")

DC = Namespace("http://purl.org/dc/elements/1.1/")
DCTERMS = Namespace("http://purl.org/dc/terms/")
DCAM = Namespace("http://purl.org/dc/dcam/")
DCMITYPE = Namespace("http://purl.org/dc/dcmitype/")
QUDT = Namespace("http://qudt.org/schema/qudt/")
CSVW = Namespace("http://www.w3.org/ns/csvw#")

# Every specific kind of date in Dublin Core is a sub-property of one of these.
DATE_PROPERTIES = (DC.date, DCTERMS.date)

CC_BY = "CC BY 4.0"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"

# The notice DCMI requires in software that uses its schemas, followed by the
# statement CC BY asks for when the material has been changed.  Each notice
# begins with the name of what it covers, so a reader can tell them apart.
DCMI_ATTRIBUTION = (
    "Dublin Core - Portions of this software may use RDF schemas Copyright © 2011 DCMI, the "
    "Dublin Core™ Metadata Initiative (http://dublincore.org/). These are licensed "
    "under the Creative Commons 4.0 Attribution license (" + CC_BY_URL + "). "
    "This index is derived from them: it keeps each term's name, label and "
    "definition and, for a property, the kind of value it expects."
)
# The credit line QUDT asks for, with the release and what is kept filled in per source.
QUDT_ATTRIBUTION = (
    "QUDT — Quantities, Units, Dimensions and Types, by QUDT.org (https://qudt.org), "
    "release %s, licensed under CC BY 4.0 (" + CC_BY_URL + "). Changed: trimmed to "
    "each term's name, English label, %s; deprecated terms are left out."
)
# QUDT gives each unit its UCUM codes, which are not QUDT's to license: they are
# under the UCUM license.  That license asks for a copyright notice, a reference
# to the license and to its disclaimer of warranties, and its text or address;
# the notice below follows the one the license's own appendix gives for that
# purpose, in the wording the project's owner settled.  It is a paragraph of its
# own after the QUDT credit.  The license forbids changing UCUM's content, so the codes are
# copied exactly as QUDT gives them.  A program that only communicates and
# interoperates with unmodified UCUM is not a derivative work (section 1.3).
# The license's full text is metacrud/vocabularies/UCUM-LICENSE.md.
UCUM_LICENSE = "UCUM License 1.1"
# The address the license gives for itself; it leads to https://ucum.org/license.
UCUM_LICENSE_URL = "https://unitsofmeasure.org/license"
# Recorded in the unit index beside QUDT's own license, so that both are shown.
UCUM_OTHER_LICENSE = {"covers": "UCUM codes", "license": UCUM_LICENSE,
                      "license_url": UCUM_LICENSE_URL}
UCUM_ATTRIBUTION = (
    "\n\nUCUM - The UCUM code of each unit is given exactly as QUDT gives it. UCUM "
    "Copyright 1999-2024 Regenstrief Institute, Inc. All rights reserved. Licensed "
    "under the UCUM License, Version 1.1; you may not use this file except in "
    "compliance with the License. You may obtain a copy of the License at "
    + UCUM_LICENSE_URL + ". Unless required by applicable law or agreed to in "
    "writing, software distributed under the License is distributed on an “AS IS” "
    "BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. "
    "See the License for the specific language governing permissions and limitations "
    "under the License. (The long form of the UCUM License is printed, as stored, by "
    "running \"metacrud terms --ucum-license\".)"
)
QUDT_RELEASE = "3.5.4"
# DCMI's files carry no version of their own. This is the issue date of the
# current DCMI Metadata Terms recommendation, which both namespaces belong to.
DCMI_ISSUED = "2020-01-20"
DCMI_FILES = "https://www.dublincore.org/specifications/dublin-core/dcmi-terms/"
# The CSV on the Web namespace document is published under the W3C Document
# License, which allows portions of a document in software when they carry the
# document's link, copyright notice and status, and the license's own notice.
W3C_DOCUMENT_LICENSE = "W3C Document License (2023)"
W3C_DOCUMENT_LICENSE_URL = "https://www.w3.org/copyright/document-license-2023/"
CSVW_DOCUMENT = "https://www.w3.org/ns/csvw"
# The date the namespace document declares for itself.
CSVW_ISSUED = "2017-06-06"
CSVW_ATTRIBUTION = (
    "CSVW - Copyright © 2017 W3C® (MIT, ERCIM, Keio, Beihang). W3C liability, trademark and "
    "permissive document license rules apply (" + W3C_DOCUMENT_LICENSE_URL + "). "
    "Copyright © 2023 W3C®. This software or document includes material copied from "
    "or derived from CSVW Namespace Vocabulary Terms (" + CSVW_DOCUMENT + "). "
    "Status of that document: This document is merely a W3C-internal document. It has "
    "no official standing of any kind and does not represent consensus of the W3C "
    "Membership. This index is a selection from it: each property's name, label and "
    "definition, with the wording unchanged and line breaks folded onto one line."
)
# dublincore.org refuses urllib's default client name, so the script gives its own.
REQUEST_HEADERS = {"Accept": "text/turtle", "User-Agent": "vocabulary-index-builder/1.0"}


@dataclass(frozen=True)
class Source:
    """One published vocabulary file and how to turn it into a bundled index."""

    prefix: str
    namespace: str
    title: str
    version: str
    url: str
    filename: str
    license: str
    license_url: str
    attribution: str
    read_terms: Callable[[Graph, "Source"], List[dict]]
    # Licenses of parts of the index that are not under the vocabulary's own.
    other_licenses: Tuple[dict, ...] = ()


def english(graph: Graph, subject: URIRef, predicate: URIRef) -> str:
    """The English value of a property, else the untagged one, on one line."""
    values = sorted(graph.objects(subject, predicate), key=str)
    for language in ("en", None):
        for value in values:
            if isinstance(value, Literal) and value.language == language:
                return " ".join(str(value).split())
    return ""


def local_name(iri: URIRef, namespace: str) -> str:
    """The part of an IRI after its vocabulary's namespace."""
    return str(iri)[len(namespace):]


def subjects_in(graph: Graph, rdf_type: URIRef, namespace: str) -> List[URIRef]:
    """Everything of one type that the vocabulary itself defines, in name order."""
    found = {s for s in graph.subjects(RDF.type, rdf_type) if str(s).startswith(namespace)}
    return sorted(found, key=str)


def dublin_core_value_kind(graph: Graph, subject: URIRef) -> str:
    """What a Dublin Core property expects: a date, text, a described resource, or unstated."""
    parents = set(graph.objects(subject, RDFS.subPropertyOf))
    if subject in DATE_PROPERTIES or parents.intersection(DATE_PROPERTIES):
        return "date"
    if (subject, RDFS.range, RDFS.Literal) in graph:
        return "text"
    if (subject, DCAM.rangeIncludes, None) in graph:
        return "resource"
    return ""


def property_entry(graph: Graph, subject: URIRef, namespace: str) -> dict:
    """A property's name, label and definition, the definition on one line."""
    return {
        "name": local_name(subject, namespace),
        "label": english(graph, subject, RDFS.label),
        "definition": english(graph, subject, RDFS.comment),
    }


def dublin_core_terms(graph: Graph, source: Source) -> List[dict]:
    """The properties of a Dublin Core namespace. Classes and encoding schemes are not keys."""
    terms = []
    for subject in subjects_in(graph, RDF.Property, source.namespace):
        term = property_entry(graph, subject, source.namespace)
        kind = dublin_core_value_kind(graph, subject)
        if kind:
            term["value"] = kind
        terms.append(term)
    return terms


def dublin_core_types(graph: Graph, source: Source) -> List[dict]:
    """The classes of the DCMI Type Vocabulary: the kinds of thing a resource can be."""
    return [property_entry(graph, subject, source.namespace)
            for subject in subjects_in(graph, RDFS.Class, source.namespace)]


def check_csvw_date(graph: Graph, source: Source) -> None:
    """Refuse a CSV on the Web file that is not the edition the index will claim to be."""
    declared = sorted(str(date) for date in graph.objects(URIRef(source.namespace), DCTERMS.date))
    if declared != [source.version]:
        raise SystemExit("%s: expected the CSV on the Web vocabulary dated %s, but the file "
                         "declares %s" % (source.filename, source.version,
                                          ", ".join(declared) or "no date"))


def csvw_terms(graph: Graph, source: Source) -> List[dict]:
    """The properties of CSV on the Web. Classes and datatypes are not keys."""
    check_csvw_date(graph, source)
    return [property_entry(graph, subject, source.namespace)
            for subject in subjects_in(graph, RDF.Property, source.namespace)]


def check_qudt_release(graph: Graph, source: Source) -> None:
    """Refuse a QUDT file that is not the release the index will claim to be."""
    declared = [str(iri) for iri in graph.objects(None, OWL.versionIRI)]
    if not any("/%s/" % source.version in iri for iri in declared):
        raise SystemExit("%s: expected QUDT release %s, but the file declares %s"
                         % (source.filename, source.version, ", ".join(declared) or "no version"))


def qudt_terms(graph: Graph, source: Source, rdf_type: URIRef) -> List[dict]:
    """The trimmed entries for QUDT units or quantity kinds that are not deprecated."""
    check_qudt_release(graph, source)
    terms = []
    for subject in subjects_in(graph, rdf_type, source.namespace):
        if (subject, QUDT.deprecated, None) in graph:
            continue
        term = {
            "name": local_name(subject, source.namespace),
            "label": english(graph, subject, RDFS.label),
        }
        symbol = english(graph, subject, QUDT.symbol)
        if symbol:
            term["symbol"] = symbol
        kinds = sorted(str(kind).rsplit("/", 1)[1]
                       for kind in graph.objects(subject, QUDT.hasQuantityKind))
        if kinds:
            term["quantity_kinds"] = kinds
        terms.append(term)
    return terms


def qudt_units(graph: Graph, source: Source) -> List[dict]:
    """Every current QUDT unit, with its UCUM codes exactly as QUDT gives them."""
    terms = qudt_terms(graph, source, QUDT.Unit)
    for term in terms:
        subject = URIRef(source.namespace + term["name"])
        codes = sorted(str(code) for code in graph.objects(subject, QUDT.ucumCode))
        if codes:
            term["ucum_codes"] = codes
    return terms


def qudt_quantity_kinds(graph: Graph, source: Source) -> List[dict]:
    """Every current QUDT quantity kind."""
    return qudt_terms(graph, source, QUDT.QuantityKind)


SOURCES = (
    Source("csvw", str(CSVW), "CSVW Namespace Vocabulary Terms", CSVW_ISSUED,
           CSVW_DOCUMENT + ".ttl", "csvw.ttl", W3C_DOCUMENT_LICENSE,
           W3C_DOCUMENT_LICENSE_URL, CSVW_ATTRIBUTION, csvw_terms),
    Source("dc", str(DC), "Dublin Core Metadata Element Set, Version 1.1", DCMI_ISSUED,
           DCMI_FILES + "dublin_core_elements.ttl", "dublin_core_elements.ttl",
           CC_BY, CC_BY_URL, DCMI_ATTRIBUTION, dublin_core_terms),
    Source("dcmitype", str(DCMITYPE), "DCMI Type Vocabulary", DCMI_ISSUED,
           DCMI_FILES + "dublin_core_type.ttl", "dublin_core_type.ttl",
           CC_BY, CC_BY_URL, DCMI_ATTRIBUTION, dublin_core_types),
    Source("dcterms", str(DCTERMS), "DCMI Metadata Terms", DCMI_ISSUED,
           DCMI_FILES + "dublin_core_terms.ttl", "dublin_core_terms.ttl",
           CC_BY, CC_BY_URL, DCMI_ATTRIBUTION, dublin_core_terms),
    Source("quantitykind", "http://qudt.org/vocab/quantitykind/", "QUDT Quantity Kinds",
           QUDT_RELEASE, "https://qudt.org/%s/vocab/quantitykind" % QUDT_RELEASE,
           "quantitykind.ttl", CC_BY, CC_BY_URL,
           QUDT_ATTRIBUTION % (QUDT_RELEASE, "symbol and quantity kinds"),
           qudt_quantity_kinds),
    Source("unit", "http://qudt.org/vocab/unit/", "QUDT Units of Measure",
           QUDT_RELEASE, "https://qudt.org/%s/vocab/unit" % QUDT_RELEASE,
           "unit.ttl", CC_BY, CC_BY_URL,
           QUDT_ATTRIBUTION % (QUDT_RELEASE, "symbol, quantity kinds and UCUM codes")
           + UCUM_ATTRIBUTION, qudt_units, (UCUM_OTHER_LICENSE,)),
)


def source_for(prefix: str) -> Source:
    """The source that produces the index for one prefix."""
    for source in SOURCES:
        if source.prefix == prefix:
            return source
    raise KeyError(prefix)


def build_document(source: Source, graph: Graph) -> dict:
    """The index for one vocabulary: where it came from, then its terms."""
    document = {
        "prefix": source.prefix,
        "namespace": source.namespace,
        "title": source.title,
        "version": source.version,
        "source": source.url,
        "license": source.license,
        "license_url": source.license_url,
    }
    if source.other_licenses:
        document["other_licenses"] = list(source.other_licenses)
    document["attribution"] = source.attribution
    document["terms"] = source.read_terms(graph, source)
    return document


def check_quantity_kinds(documents: Dict[str, dict]) -> None:
    """Every quantity kind a unit names must be in the quantity-kind index."""
    known = {term["name"] for term in documents["quantitykind"]["terms"]}
    for term in documents["unit"]["terms"]:
        unknown = sorted(set(term.get("quantity_kinds", ())) - known)
        if unknown:
            raise SystemExit("unit:%s names quantity kinds that are not in the index: %s"
                             % (term["name"], ", ".join(unknown)))


def render(document: dict) -> str:
    """The index as JSON with one term per line, so a change shows as a small diff."""
    lines = ["{"]
    for key, value in document.items():
        if key != "terms":
            lines.append(" %s: %s," % (json.dumps(key), json.dumps(value, ensure_ascii=False)))
    lines.append(' "terms": [')
    lines.append(",\n".join("  " + json.dumps(term, ensure_ascii=False)
                            for term in document["terms"]))
    lines.append(" ]")
    lines.append("}")
    return "\n".join(lines) + "\n"


def read_source(source: Source, from_dir: Optional[str]) -> bytes:
    """The published file, from a folder if one was given, otherwise downloaded."""
    if from_dir:
        with open(os.path.join(from_dir, source.filename), "rb") as handle:
            return handle.read()
    request = urllib.request.Request(source.url, headers=REQUEST_HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.URLError as exc:
        raise SystemExit("cannot download %s: %s" % (source.url, exc))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-dir", metavar="DIR",
                        help="read the published files from DIR (named %s) instead of "
                             "downloading them" % ", ".join(s.filename for s in SOURCES))
    parser.add_argument("--output-dir", metavar="DIR", default=OUTPUT_DIR,
                        help="where to write the indexes (default: metacrud/vocabularies)")
    args = parser.parse_args(argv)
    documents = {}
    for source in SOURCES:
        graph = Graph()
        graph.parse(data=read_source(source, args.from_dir), format="turtle")
        documents[source.prefix] = build_document(source, graph)
    check_quantity_kinds(documents)
    os.makedirs(args.output_dir, exist_ok=True)
    for prefix, document in documents.items():
        path = os.path.join(args.output_dir, prefix + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(render(document))
        print("wrote %s (%d terms)" % (path, len(document["terms"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
