"""The Inbox A2A peer is limited to Pepper and its own gateway key."""

from pathlib import Path

import pytest
import yaml
from jinja2.nativetypes import NativeEnvironment
from _role_files import role_defaults
from test_a2a_config import _environment

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


INBOX_GATE = "llm_router_hermes_vikunja_clerk_variants_enabled"


@pytest.mark.parametrize(("identity", "key", "gates", "expected_names"), [
    ("pepper", "fixture-key", [INBOX_GATE], ["vikunja-clerk-inbox"]),
    ("pepper", "fixture-key", [], []),
    ("pepper", "", [INBOX_GATE], []),
    ("donna", "fixture-key", [INBOX_GATE], []),
])
def test_inbox_peer_is_keyed_gated_and_pepper_only(
    identity: str, key: str, gates: list[str], expected_names: list[str]
) -> None:
    defaults = role_defaults(ROLE_ROOT)
    peers = yaml.safe_load(_environment().from_string(
        defaults["hermes_agent_a2a_peers"]
    ).render(
        hermes_agent_id=identity,
        hermes_agent_bao={"caller_key_field": key},
        hermes_agent_memory_gateway_key_field="caller_key_field",
        _hermes_agent_profiles_core=defaults["_hermes_agent_profiles_core"],
        hermes_agent_a2a_public_url="https://gateway.example.invalid/a2a/hermes",
        hermes_agent_a2a_homelab_check_identities=defaults["hermes_agent_a2a_homelab_check_identities"],
        lookup=lambda _kind, gate, default=False: gate in gates,
    ))

    assert [peer["name"] for peer in peers] == expected_names
    assert [peer["token"] for peer in peers] == [key] * len(expected_names)


def test_every_research_job_holding_a2a_is_inbox_only() -> None:
    defaults = role_defaults(ROLE_ROOT)
    env = NativeEnvironment()
    env.filters["difference"] = lambda values, excluded: [v for v in values if v not in excluded]
    context = {
        "hermes_agent_id": "pepper",
        "hermes_agent_ai_news_hourly_cron_name": defaults["hermes_agent_ai_news_hourly_cron_name"],
        "hermes_agent_pepper_research_toolsets": defaults["hermes_agent_pepper_research_toolsets"],
    }
    holding_a2a = [
        env.from_string(row["name"]).render(**context)
        for group in ("ai_news_hourly", "pepper_daily_runs")
        for row in defaults[f"hermes_agent_direct_cron_jobs_{group}"]
        if "a2a" in env.from_string(row["enabled_toolsets"]).render(**context)
    ]
    limited = [env.from_string(name).render(**context) for name in defaults["hermes_agent_a2a_inbox_only_jobs"]]

    assert sorted(limited) == sorted(holding_a2a)
    assert len(limited) == 3
