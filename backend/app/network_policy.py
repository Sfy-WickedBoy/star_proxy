"""One source of client addresses for authentication, throttles and audit."""
from __future__ import annotations

from functools import lru_cache
from ipaddress import IPv4Address, IPv6Address, collapse_addresses, ip_address, ip_network

from starlette.datastructures import Headers
from starlette.types import Scope

from .errors import ApiError


def _address(value: str) -> IPv4Address | IPv6Address:
    if "%" in value:
        raise ValueError("不能指定接口区域")
    address = ip_address(value)
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


def canonical_ip(host: str) -> str:
    """Normalize using the same address rules as the allowlist."""
    return str(_address(host))


def normalize_networks(values: list[str]) -> list[str]:
    if len(values) > 64:
        raise ValueError("最多填写 64 条 IP 或 CIDR 网段")
    result: dict[str, None] = {}
    for entry in values:
        raw = entry.strip()
        if not raw or len(raw) > 64 or "%" in raw:
            raise ValueError("请输入有效的 IPv4、IPv6 或 CIDR 网段")
        try:
            network = ip_network(raw, strict=True)
        except ValueError:
            raise ValueError("请输入有效的 IP 或从网络地址开始的 CIDR 网段") from None
        if network.num_addresses == 1:
            normalized = str(_address(str(network.network_address)))
        else:
            if network.version == 6 and network.network_address.ipv4_mapped:
                raise ValueError("请直接使用 IPv4 网段")
            normalized = str(network)
        result[normalized] = None
    return list(result)


def covers_all_addresses(networks: list[str]) -> bool:
    """Even several narrower CIDRs can allow an entire address family."""
    parsed = [ip_network(entry) for entry in networks]
    return any(
        network.prefixlen == 0
        for version in (4, 6)
        for network in collapse_addresses(item for item in parsed if item.version == version)
    )


def require_business_ip_policy(networks: list[str], confirm_unrestricted: bool) -> None:
    """Only an explicit, unambiguous decision can open a business Key to all sources."""
    if networks and (confirm_unrestricted or covers_all_addresses(networks)):
        raise ApiError("请提供有限的出口 IP 或网段。全部放行请单独确认不限制 IP。", 422, "invalid_key_allowlist")
    if not networks and not confirm_unrestricted:
        raise ApiError("请填写客户出口 IP，或明确确认允许任何 IP 使用这把 Key", 422, "key_ip_policy_required")


@lru_cache(maxsize=512)
def _networks(csv: str):
    return tuple(ip_network(value) for value in csv.split(","))


def allowed(host: str | None, csv: str) -> bool:
    if not csv:
        return True
    try:
        address = _address(host or "")
        return any(address in network for network in _networks(csv))
    except ValueError:
        return False


def resolve_client(scope: Scope, trusted_proxies: str) -> str | None:
    """Only the direct, explicitly trusted gateway may supply one X-Real-IP."""
    peer = scope.get("client")
    host = peer[0] if peer else None
    if trusted_proxies and allowed(host, trusted_proxies):
        headers = Headers(scope=scope)
        values = headers.getlist("x-real-ip")
        if headers.getlist("x-forwarded-proto") == ["https"]:
            scope["scheme"] = "https"
        try:
            host = str(_address(values[0].strip())) if len(values) == 1 else None
        except ValueError:
            host = None
        scope["client"] = (host, 0) if host else None
    return host
