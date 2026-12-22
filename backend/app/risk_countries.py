"""Offline GeoIP country lookup for risk review only, never authorization.

IP Geolocation by DB-IP (https://db-ip.com). See data/DBIP-NOTICE.md.
"""
from __future__ import annotations

import gzip
import logging
import re
import zlib
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from ipaddress import IPv6Address, ip_address
from pathlib import Path

logger = logging.getLogger(__name__)
INDEX_PATH = Path(__file__).with_name("data") / "dbip-country.gz"


@dataclass(frozen=True)
class CountryIndex:
    version: str
    ipv4: bytes
    ipv6: bytes

    @classmethod
    def load(cls, path: Path) -> CountryIndex:
        with gzip.open(path, "rb") as data:
            header = re.fullmatch(rb"DBIP1 (20[0-9]{2}-(?:0[1-9]|1[0-2])) ([0-9]+) ([0-9]+)\n", data.readline(64))
            if not header:
                raise ValueError("Invalid country index header")
            n4, n6 = int(header[2]), int(header[3])
            if not n4 or not n6 or n4 % 6 or n6 % 18 or n4 + n6 > 32_000_000:
                raise ValueError("Invalid country index size")
            ipv4, ipv6 = data.read(n4), data.read(n6)
            if len(ipv4) != n4 or len(ipv6) != n6 or data.read(1):
                raise ValueError("Country index length mismatch")
            return cls(header[1].decode("ascii"), ipv4, ipv6)

    def country(self, host: str | None) -> str | None:
        if not host or "%" in host:
            return None
        try:
            address = ip_address(host)
        except ValueError:
            return None
        if isinstance(address, IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if not address.is_global or address.is_multicast or address.is_reserved:
            return None
        data = self.ipv4 if address.version == 4 else self.ipv6
        packed = address.packed
        width, size = len(packed), len(packed) + 2
        # The sorted packed addresses are in network byte order. The index is
        # shared read-only across workers, without caching any client addresses.
        offset = bisect_right(range(0, len(data), size), packed, key=lambda pos: data[pos:pos + width])
        if not offset:
            return None
        code = data[offset * size - 2:offset * size]
        return code.decode("ascii") if re.fullmatch(rb"[A-Z]{2}", code) else None


@lru_cache(maxsize=1)
def country_index() -> CountryIndex | None:
    try:
        return CountryIndex.load(INDEX_PATH)
    except (OSError, ValueError, EOFError, zlib.error):
        logger.error("IP 地区库不可用，请核对随服务发布的数据文件并重启。其他风险规则继续运行。")
        return None
