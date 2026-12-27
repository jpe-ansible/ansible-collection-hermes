"""Web search through the router reaches the profiles its switches name, and no other locked profile."""

import pytest
import yaml

from conftest import ROLE_ROOT
from _role_files import role_defaults
from test_profile_env_parity import _context, _env_values, _jinja_env

URL = "https://llm.example.test/search"


@pytest.mark.parametrize(
    ("name", "via_router", "toolsets_open", "searches"),
    [
        ("web-reader", False, [], False),
        ("web-reader", False, ["search"], True),
        ("orchestrator", False, [], False),
        ("orchestrator", True, [], True),
        ("vikunja-clerk", True, ["search"], False),
    ],
)
def test_search_follows_the_switches(name, via_router, toolsets_open, searches):
    profile = next(p for p in role_defaults(ROLE_ROOT)["hermes_agent_profiles"] if p["name"] == name)
    env = _jinja_env()
    context = {
        **_context(), "hermes_agent_profile": profile, "hermes_agent_web_search_url": URL,
        "hermes_agent_web_search_via_router": via_router, "hermes_agent_profile_toolsets_open": toolsets_open,
        "hermes_agent_web_backend": "",
        "bao_apps_secrets": {f"hermes_{name.replace('-', '_')}_llm_router_key": "profile-key"},
    }
    source = (ROLE_ROOT / "templates/config-profile.yaml.j2").read_text()
    lines = source[source.index("{% set _lifted_toolsets"):source.index("agent:\n")]
    rendered = env.from_string(lines + "disabled: {{ _profile_disabled_toolsets | to_json }}").render(
        **context, _profile_locked=profile.get("locked", False))
    disabled = set(yaml.safe_load(rendered)["disabled"])
    assert disabled.isdisjoint({"web", "search"}) == searches
    if profile.get("locked"):
        assert {"terminal", "file", "browser", "code_execution"} <= disabled

    values = _env_values(env.get_template("hermes-env-profile.j2").render(**context))
    assert values["PERPLEXITY_BASE_URL"] == (URL if searches else "")
    assert values["PERPLEXITY_API_KEY"] == ("profile-key" if searches else "")


@pytest.mark.parametrize("enabled", [False, True])
def test_open_configs_name_the_router_backend(enabled):
    web = yaml.safe_load(_jinja_env().get_template("config-web.yaml.j2").render(
        hermes_agent_web_backend="ddgs", hermes_agent_web_extract_backend="",
        hermes_agent_web_search_via_router=enabled))["web"]
    assert web == {"backend": "ddgs", **({"search_backend": "perplexity"} if enabled else {})}
