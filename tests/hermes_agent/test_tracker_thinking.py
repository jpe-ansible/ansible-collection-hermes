"""Every gateway and profile thinks at the one configured level, in the agent setting and in every provider."""

from __future__ import annotations

import pytest
import yaml

from test_cron_job_provider_labels import LOW, _projection
from test_context_limits import _render, _sample_limits
from test_profile_contract import _defaults
from test_vikunja_agent_profile_config import _render_profile

CRON_JOB_NAME = "vikunja-triage-sweep"


def _profiles_by_name() -> dict[str, dict]:
    return {profile["name"]: profile for profile in _defaults()["hermes_agent_profiles"]}


def _render_profile_with_cron_providers(profile: dict) -> tuple[str, dict]:
    projection = _projection()
    jobs, telemetry = projection[1:3]
    rendered = _render_profile(
        profile,
        hermes_agent_direct_cron_jobs=jobs,
        hermes_agent_direct_cron_telemetry=telemetry,
    )
    return rendered, telemetry


def test_gateway_thinks_at_the_configured_level() -> None:
    gateway_config = _render("config.yaml.j2", _sample_limits())[1]
    assert gateway_config["agent"]["reasoning_effort"] == "low"


@pytest.mark.parametrize(("profile_name", "override", "level", "body"), [
    ("vikunja-triage", {}, "low", LOW),
    ("youtrack-clerk", {}, "low", LOW),
    ("splunk-admin", {}, "low", LOW),
    ("splunk-admin", {"thinking": False}, "none", {"chat_template_kwargs": {"enable_thinking": False}}),
])
def test_profiles_send_their_level_with_every_provider(profile_name: str, override: dict, level: str, body: dict) -> None:
    rendered, telemetry = _render_profile_with_cron_providers(_profiles_by_name()[profile_name] | override)
    config = yaml.safe_load(rendered)
    providers = {provider["name"]: provider for provider in config["custom_providers"]}

    assert config["agent"]["reasoning_effort"] == level
    assert providers["hermes-shared"]["extra_body"] == body
    cron_provider_name = telemetry[CRON_JOB_NAME]["provider"]
    assert providers[cron_provider_name]["extra_body"] == {"metadata": {"hermes_job": CRON_JOB_NAME}, **body}
