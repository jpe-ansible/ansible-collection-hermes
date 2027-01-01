"""The tracker clerks' system prompt names the web address that item links start with."""

from pathlib import Path

import pytest
from _role_files import role_defaults
from jinja2 import Environment

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


@pytest.mark.parametrize("app", ["vikunja", "zammad"])
@pytest.mark.parametrize("url", ["https://tracker.example.com", ""])
def test_clerk_hint_carries_the_web_base_address(app: str, url: str) -> None:
    defaults = role_defaults(ROLE_ROOT)
    profile = next(p for p in defaults["_hermes_agent_profiles_core"] if p["name"] == f"{app}-clerk")
    line = f"hermes_agent_{app}_web_base_address_line"
    rendered_line = Environment().from_string(defaults[line]).render(**{f"hermes_agent_{app}_url": url})
    template = Environment().from_string(profile["platform_hints"]["a2a"]["replace"])
    hint = template.render(hermes_agent_clerk_a2a_platform_hint="hint", **{line: rendered_line})

    assert hint.splitlines()[2:] == ([f"Web base address: {url}"] if url else [])
