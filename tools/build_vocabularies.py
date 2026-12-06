"""Generate the bundled vocabulary indexes in imprint/vocabularies/.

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
from typing import Callable, Dict, List, Optional

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(ROOT, "imprint", "vocabularies")

DC = Namespace("http://purl.org/dc/elements/1.1/")
DCTERMS = Namespace("http://purl.org/dc/terms/")
DCAM = Namespace("http://purl.org/dc/dcam/")
QUDT = Namespace("http://qudt.org/schema/qudt/")

# Every specific kind of date in Dublin Core is a sub-property of one of these.
DATE_PROPERTIES = (DC.date, DCTERMS.date)

CC_BY = "CC BY 4.0"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"

# The notice DCMI requires in software that uses its schemas, followed by the
# statement CC BY asks for when the material has been changed.
DCMI_ATTRIBUTION = (
    "Portions of this software may use RDF schemas Copyright © 2011 DCMI, the "
    "Dublin Core™ Metadata Initiative (http://dublincore.org/). These are licensed "
    "under the Creative Commons 4.0 Attribution license (" + CC_BY_URL + "). "
    "This index is derived from them: it keeps each property's name, label, "
    "definition and the kind of value it expects."
)
# The credit line QUDT asks for, with the release filled in per source.
QUDT_ATTRIBUTION = (
    "QUDT — Quantities, Units, Dimensions and Types, by QUDT.org (https://qudt.org), "
    "release %s, licensed under CC BY 4.0 (" + CC_BY_URL + "). Changed: trimmed to "
    "each term's name, English label, symbol and quantity kinds; deprecated terms "
    "and UCUM codes are left out."
)
QUDT_RELEASE = "3.5.4"
# DCMI's files carry no version of their own. This is the issue date of the
# current DCMI Metadata Terms recommendation, which both namespaces belong to.
DCMI_ISSUED = "2020-01-20"
DCMI_FILES = "https://www.dublincore.org/specifications/dublin-core/dcmi-terms/"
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
    licence: str
    licence_url: str
    attribution: str
    read_terms: Callable[[Graph, "Source"], List[dict]]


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


def dublin_core_terms(graph: Graph, source: Source) -> List[dict]:
    """The properties of a Dublin Core namespace. Classes and encoding schemes are not keys."""
    terms = []
    for subject in subjects_in(graph, RDF.Property, source.namespace):
        term = {
            "name": local_name(subject, source.namespace),
            "label": english(graph, subject, RDFS.label),
            "definition": english(graph, subject, RDFS.comment),
        }
        kind = dublin_core_value_kind(graph, subject)
        if kind:
            term["value"] = kind
        terms.append(term)
    return terms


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
    """Every current QUDT unit."""
    return qudt_terms(graph, source, QUDT.Unit)


def qudt_quantity_kinds(graph: Graph, source: Source) -> List[dict]:
    """Every current QUDT quantity kind."""
    return qudt_terms(graph, source, QUDT.QuantityKind)


SOURCES = (
    Source("dc", str(DC), "Dublin Core Metadata Element Set, Version 1.1", DCMI_ISSUED,
           DCMI_FILES + "dublin_core_elements.ttl", "dublin_core_elements.ttl",
           CC_BY, CC_BY_URL, DCMI_ATTRIBUTION, dublin_core_terms),
    Source("dcterms", str(DCTERMS), "DCMI Metadata Terms", DCMI_ISSUED,
           DCMI_FILES + "dublin_core_terms.ttl", "dublin_core_terms.ttl",
           CC_BY, CC_BY_URL, DCMI_ATTRIBUTION, dublin_core_terms),
    Source("quantitykind", "http://qudt.org/vocab/quantitykind/", "QUDT Quantity Kinds",
           QUDT_RELEASE, "https://qudt.org/%s/vocab/quantitykind" % QUDT_RELEASE,
           "quantitykind.ttl", CC_BY, CC_BY_URL, QUDT_ATTRIBUTION % QUDT_RELEASE,
           qudt_quantity_kinds),
    Source("unit", "http://qudt.org/vocab/unit/", "QUDT Units of Measure",
           QUDT_RELEASE, "https://qudt.org/%s/vocab/unit" % QUDT_RELEASE,
           "unit.ttl", CC_BY, CC_BY_URL, QUDT_ATTRIBUTION % QUDT_RELEASE, qudt_units),
)


def source_for(prefix: str) -> Source:
    """The source that produces the index for one prefix."""
    for source in SOURCES:
        if source.prefix == prefix:
            return source
    raise KeyError(prefix)


def build_document(source: Source, graph: Graph) -> dict:
    """The index for one vocabulary: where it came from, then its terms."""
    return {
        "prefix": source.prefix,
        "namespace": source.namespace,
        "title": source.title,
        "version": source.version,
        "source": source.url,
        "licence": source.licence,
        "licence_url": source.licence_url,
        "attribution": source.attribution,
        "terms": source.read_terms(graph, source),
    }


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
                        help="where to write the indexes (default: imprint/vocabularies)")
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
