"""The Inbox A2A peer is limited to Pepper and its own gateway key."""

from pathlib import Path

import pytest
import yaml
from jinja2 import Environment
from _role_files import role_defaults

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


@pytest.mark.parametrize(
    ("identity", "key", "expected_names"),
    [
        pytest.param(
            "pepper",
            "fixture-key",
            ["vikunja-clerk", "zammad-clerk", "vikunja-clerk-inbox"],
        ),
        pytest.param("pepper", "", []),
        pytest.param("donna", "fixture-key", ["vikunja-clerk", "zammad-clerk"]),
    ],
)
def test_inbox_peer_is_keyed_and_pepper_only(
    identity: str, key: str, expected_names: list[str]
) -> None:
    defaults = role_defaults(ROLE_ROOT)
    peers = yaml.safe_load(Environment().from_string(
        defaults["hermes_agent_a2a_peers"]
    ).render(
        hermes_agent_id=identity,
        hermes_agent_bao={"caller_key_field": key},
        hermes_agent_memory_gateway_key_field="caller_key_field",
        _hermes_agent_profiles_core=defaults["_hermes_agent_profiles_core"],
        hermes_agent_a2a_public_url="https://gateway.example.invalid/a2a/hermes",
    ))

    assert [peer["name"] for peer in peers] == expected_names
    assert [peer["token"] for peer in peers] == [key] * len(expected_names)
