"""The gh wrapper (files/hermes-gh.py) refuses text that carries a private or shared address."""
import ipaddress
import runpy
import types
from pathlib import Path

import pytest

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
MOD = types.SimpleNamespace(**runpy.run_path(str(ROLE / "files" / "hermes-gh.py"), run_name="helper"))


def _addr(first: int, second: int) -> str:
    """Build a sample address from its first two octets, so no private address appears literally in the repository."""
    return str(ipaddress.IPv4Address((first << 24) + (second << 16) + (3 << 8) + 4))


@pytest.mark.parametrize(
    "address",
    [_addr(10, 1), _addr(172, 20), _addr(192, 168), _addr(100, 64), _addr(169, 254)],
)
def test_refuses_private_and_shared_ranges(address):
    assert MOD.scan(f"see {address} for details", [], []) == "private-address"


def test_allows_a_public_address():
    assert MOD.scan(f"resolver {_addr(8, 8)}", [], []) is None
