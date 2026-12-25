"""The web reader gets the search tool, and only that one, while its switch is on."""

import re

import pytest
import yaml

from conftest import ROLE_ROOT
from _role_files import role_defaults
from test_profile_env_parity import _context, _env_values, _jinja_env


@pytest.mark.parametrize("enabled", [False, True])
def test_search_follows_the_switch(enabled):
    profile = next(p for p in role_defaults(ROLE_ROOT)["hermes_agent_profiles"] if p["name"] == "web-reader")
    env = _jinja_env()
    env.filters["regex_replace"] = lambda value, pattern, new: re.sub(pattern, new, value)
    context = {
        **_context(), "hermes_agent_profile": profile, "hermes_agent_model_base_url": "https://llm.example.test/v1",
        "hermes_agent_profile_toolsets_open": ["search"] if enabled else [], "hermes_agent_web_backend": "",
        "bao_apps_secrets": {"hermes_web_reader_llm_router_key": "reader-key"},
    }
    source = (ROLE_ROOT / "templates/config-profile.yaml.j2").read_text()
    lines = source[source.index("{% set _lifted_toolsets"):source.index("agent:\n")]
    rendered = env.from_string(lines + "disabled: {{ _profile_disabled_toolsets | to_json }}").render(
        **context, _profile_locked=True)
    disabled = set(yaml.safe_load(rendered)["disabled"])
    assert ({"web", "search"} <= disabled) != enabled
    assert disabled.isdisjoint({"web", "search"}) == enabled
    assert {"terminal", "file", "browser", "code_execution"} <= disabled

    values = _env_values(env.get_template("hermes-env-profile.j2").render(**context))
    assert values.get("PERPLEXITY_BASE_URL") == ("https://llm.example.test/search" if enabled else None)
    assert values.get("PERPLEXITY_API_KEY") == ("reader-key" if enabled else None)
