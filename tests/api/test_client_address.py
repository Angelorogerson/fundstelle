"""Whom the rate limit counts (threat B-3). Forged headers: `test_rate_limit`."""

import pytest
from starlette.requests import Request

from fundstelle.api.rate_limit import client_address


def counted(address: str) -> str:
    headers = [(b"cf-connecting-ip", address.encode())]
    return client_address(Request({"type": "http", "headers": headers}), behind_proxy=True)


def test_an_ipv6_network_is_one_client() -> None:
    """One connection owns 2^64 addresses and could use a new one for every request."""
    first = counted("2001:db8:1:2::1")
    assert counted("2001:db8:1:2:ffff:ffff:ffff:ffff") == first
    assert counted("2001:0DB8:0001:0002::7") == first
    assert counted("2001:db8:1:3::1") != first


@pytest.mark.parametrize("address", ["203.0.113.1", "::ffff:203.0.113.1", "::ffff:cb00:7101"])
def test_ipv4_addresses_stay_apart(address: str) -> None:
    assert counted(address) == "203.0.113.1"
    assert counted("::ffff:203.0.113.2") == "203.0.113.2"


@pytest.mark.parametrize("address", ["unknown", "203.0.113.1:4711", "fe80::1%eth0", "1" * 5000])
def test_other_values_are_counted_too(address: str) -> None:
    assert counted(address)
