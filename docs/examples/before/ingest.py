#!/usr/bin/env python3
"""Load the hourly weather observations into the archive."""
import csv
import sys


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


if __name__ == "__main__":
    print(len(read_rows(sys.argv[1])), "rows")
