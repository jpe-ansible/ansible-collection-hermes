"""Clerk profiles get a shorter agent loop than sweeping profiles."""

from __future__ import annotations

import yaml

from test_profile_contract import _defaults
from test_vikunja_agent_profile_config import _render_profile

A2A_CALLER_TIMEOUT_SECONDS = 120


def _agent(name: str) -> dict:
    profile = next(p for p in _defaults()["hermes_agent_profiles"] if p["name"] == name)
    return yaml.safe_load(_render_profile(profile))["agent"]


def test_clerk_profiles_use_the_clerk_limits() -> None:
    defaults = _defaults()
    clerk_cap = defaults["hermes_agent_clerk_max_turns"]
    clerk_budget = defaults["hermes_agent_clerk_run_budget_seconds"]
    assert clerk_cap < defaults["hermes_agent_max_turns"]
    assert clerk_budget < A2A_CALLER_TIMEOUT_SECONDS
    clerks = [
        p["name"]
        for p in defaults["hermes_agent_profiles"]
        if p["name"].endswith("-clerk") or "-clerk-" in p["name"]
    ]
    assert {"youtrack-clerk", "vikunja-clerk", "zammad-clerk", "vikunja-clerk-inbox"} <= set(clerks)
    for name in clerks:
        agent = _agent(name)
        assert (agent["max_turns"], agent["run_budget_seconds"]) == (clerk_cap, clerk_budget), name


def test_sweeping_and_open_profiles_keep_the_fleet_limits() -> None:
    defaults = _defaults()
    for name in ("vikunja-triage", "vikunja-nightly", "vikunja-windows", "splunk-admin"):
        agent = _agent(name)
        assert agent["max_turns"] == defaults["hermes_agent_max_turns"], name
        assert agent["run_budget_seconds"] > defaults["hermes_agent_clerk_run_budget_seconds"], name


def test_the_served_web_reader_gets_one_tool_round() -> None:
    """Hermes takes an A2A request's turn limit from the served profile's own config.

    The page's text arrives after the only round, so it can cause no further tool call.
    """
    served = next(p for p in _defaults()["hermes_agent_profiles"] if p["name"] == "web-reader")
    assert served["a2a"]["advertised_toolsets"] == served["mcp"] == ["crawl4ai"]
    assert "a2a" not in {tool for tools in served["toolsets"].values() for tool in tools}
    assert _agent("web-reader")["max_turns"] == 1
