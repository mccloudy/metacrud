#!/usr/bin/env python3
# ---metacrud 1.0---
# @prefix dc = http://purl.org/dc/elements/1.1/
# @prefix xmpRights = http://ns.adobe.com/xap/1.0/rights/
# @prefix dcterms = http://purl.org/dc/terms/
# dc:title = Weather ingest job
# xmpRights:Owner = Data team
# dcterms:license = https://spdx.org/licenses/MIT
# dc:creator = Jane Doe
# dc:creator = Bob Roe
# ---end---

"""Load the hourly weather observations into the archive."""
import csv
import sys


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


if __name__ == "__main__":
    print(len(read_rows(sys.argv[1])), "rows")
