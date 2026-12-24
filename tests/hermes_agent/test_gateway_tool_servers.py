"""A shared tool server opens by its route name, and opens nothing else."""

import re

import pytest
import yaml
from conftest import ROLE_ROOT
from jinja2 import Environment, FileSystemLoader

SWITCHES = (
    "pepper_vault_enabled notion_mcp_enabled homeassistant_mcp_enabled bambuddy_mcp_enabled youtrack_mcp_enabled "
    "splunk_access context7_mcp_enabled docs_mcp_enabled grep_mcp_enabled vikunja_mcp_enabled crawl4ai_mcp_enabled "
    "nautobot_mcp_enabled"
).split()


@pytest.mark.parametrize("routes", [[], ["vendor-docs"]])
def test_an_isolated_agent_gets_only_the_named_servers(routes: list[str]) -> None:
    environment = Environment(loader=FileSystemLoader(ROLE_ROOT / "templates"), trim_blocks=True)
    environment.filters["bool"] = bool
    environment.filters["regex_replace"] = lambda value, old, new: re.sub(old, new, value)
    environment.filters["to_json"] = lambda value: str(value).lower()
    source = (ROLE_ROOT / "templates" / "config.yaml.j2").read_text()
    fragment = source[source.index("{% set _mcp_youtrack"):source.index("\ntimezone:")]
    config = yaml.safe_load(environment.from_string(
        "{% import 'config-mcp-common.yaml.j2' as mcp with context %}\n" + fragment
    ).render(
        {f"hermes_agent_{switch}": False for switch in SWITCHES},
        hermes_agent_is_isolated=True,
        hermes_agent_mcp_tool_timeout_seconds=60,
        hermes_agent_docs_mcp_url="https://mcp.example.test/docs",
        hermes_agent_gateway_tool_servers=routes,
    )) or {}

    servers = config.get("mcp_servers", {})
    assert {name: server["url"] for name, server in servers.items()} == {
        route: f"https://mcp.example.test/{route}" for route in routes
    }
