"""The tracker clerks' system prompt names the web address that item links start with."""

from pathlib import Path

import pytest
from _role_files import role_defaults
from jinja2 import Environment

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


@pytest.mark.parametrize(("clerk", "variable"), [
    ("vikunja-clerk", "hermes_agent_vikunja_bridge_url"),
    ("zammad-clerk", "hermes_agent_zammad_url"),
])
@pytest.mark.parametrize("url", ["https://tracker.example.com", ""])
def test_clerk_hint_carries_the_web_base_address(clerk: str, variable: str, url: str) -> None:
    profiles = role_defaults(ROLE_ROOT)["_hermes_agent_profiles_core"]
    profile = next(p for p in profiles if p["name"] == clerk)
    template = Environment().from_string(profile["platform_hints"]["a2a"]["replace"])
    hint = template.render(hermes_agent_clerk_a2a_platform_hint="hint", **{variable: url})

    assert hint.splitlines()[2:] == ([f"Web base address: {url}"] if url else [])
