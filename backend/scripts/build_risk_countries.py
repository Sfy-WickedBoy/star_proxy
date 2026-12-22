"""Build the bundled, offline IP index from two local DB-IP Country Lite CSVs.

No network access. See app/data/DBIP-NOTICE.md for provenance and licensing.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from ipaddress import IPv4Address, IPv6Address
from pathlib import Path


def encode_ranges(path: Path, version: int) -> bytes:
    """Each fixed-size record is the start of a range and a two-byte country.
    Explicit gap markers prevent carrying a country across unassigned space.
    """
    address = IPv4Address if version == 4 else IPv6Address
    size = 4 if version == 4 else 16
    data = bytearray()
    next_start = 0
    with path.open(encoding="ascii") as rows:
        for index, line in enumerate(rows, 1):
            first, last, code = line.strip().split(",")
            start, end = address(first), address(last)
            if int(start) < next_start or start > end or not re.fullmatch("[A-Z]{2}", code):
                raise ValueError(f"Invalid or overlapping IPv{version} range at row {index}")
            if int(start) > next_start:
                data.extend(next_start.to_bytes(size, "big") + b"--")
            data.extend(start.packed + code.encode("ascii"))
            next_start = int(end) + 1
    if next_start < (1 << (8 * size)):
        data.extend(next_start.to_bytes(size, "big") + b"--")
    return bytes(data)


def build(source: Path, output: Path) -> None:
    package = json.loads((source / "package.json").read_text(encoding="utf8"))
    month = package["CUSTOME_FIELDS"]["dbip_ym"]
    if package["name"] != "@ip-location-db/dbip-country" or not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", month):
        raise ValueError("Expected DB-IP Country Lite package with a release month")
    parts = []
    for version in (4, 6):
        path = source / f"dbip-country-ipv{version}.csv"
        print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())
        part = encode_ranges(path, version)
        if len(part) < 100_000 * (6 if version == 4 else 18):
            raise ValueError("Incomplete country database")
        parts.append(part)
    header = f"DBIP1 {month} {len(parts[0])} {len(parts[1])}\n".encode("ascii")
    archive = gzip.compress(header + b"".join(parts), compresslevel=9, mtime=0)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(archive)
    print(output.name, month, len(archive), hashlib.sha256(archive).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Directory with package.json and both CSV files")
    parser.add_argument("output", type=Path, help="Destination .gz file")
    args = parser.parse_args()
    build(args.source, args.output)
