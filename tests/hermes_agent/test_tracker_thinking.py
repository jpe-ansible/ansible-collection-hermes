"""Tracker profiles think at level low, every other gateway and profile at the default level."""

from __future__ import annotations

import pytest
import yaml

from test_cron_job_provider_labels import _projection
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


def test_config_templates_render_supported_reasoning_effort() -> None:
    limits = _sample_limits()
    gateway_config = _render("config.yaml.j2", limits)[1]
    assert gateway_config["agent"]["reasoning_effort"] == "xhigh"

    profiles = _profiles_by_name()
    thinking_profile = dict(profiles["splunk-admin"], thinking=True)
    thinking_config = _render(
        "config-profile.yaml.j2", limits, hermes_agent_profile=thinking_profile
    )[1]
    assert thinking_config["agent"]["reasoning_effort"] == "xhigh"

    no_thinking_config = _render(
        "config-profile.yaml.j2",
        limits,
        hermes_agent_profile=dict(profiles["splunk-admin"], thinking=False),
    )[1]
    assert no_thinking_config["agent"]["reasoning_effort"] == "none"


@pytest.mark.parametrize("profile_name", [
    "vikunja-clerk", "vikunja-pm", "vikunja-triage", "vikunja-windows",
    "vikunja-nightly", "vikunja-nightly-acceptance", "zammad-ops", "zammad-clerk", "youtrack-clerk",
])
def test_tracker_profiles_think_low_in_every_provider(profile_name: str) -> None:
    profile = _profiles_by_name()[profile_name]
    assert "thinking" not in profile
    rendered, telemetry = _render_profile_with_cron_providers(profile)
    config = yaml.safe_load(rendered)
    providers = {provider["name"]: provider for provider in config["custom_providers"]}

    low = {"chat_template_kwargs": {"reasoning_effort": "low"}}
    assert config["agent"]["reasoning_effort"] == "low"
    assert providers["hermes-shared"]["extra_body"] == low
    cron_provider_name = telemetry[CRON_JOB_NAME]["provider"]
    assert providers[cron_provider_name]["extra_body"] == {
        "metadata": {"hermes_job": CRON_JOB_NAME}, **low
    }
