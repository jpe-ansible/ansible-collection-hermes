"""Locked-profile models and the eval shadows that test_locked_profile_contract.py leaves out."""
from __future__ import annotations

import pytest
from test_locked_profile_contract import _locked
from test_profile_contract import _RENDER_CONTEXT, ROLE_ROOT, _defaults, _jinja_env

PRE_SHADOW_MODEL_LINE = (
    "{% set hermes_agent_model = hermes_agent_locked_profile_model if _profile_locked "
    "else hermes_agent_profile.model | default(hermes_agent_model) %}"
)


def _render_text(profile: dict, template: str) -> str:
    defaults = _defaults()
    context = dict(_RENDER_CONTEXT)
    context.update(
        hermes_agent_memory_provider="hindsight",
        hermes_agent_locked_profile_model="local-review-fixture",
        hermes_agent_disabled_toolsets=defaults["hermes_agent_disabled_toolsets"],
        hermes_agent_cron_toolsets=defaults["hermes_agent_api_server_toolsets"],
        hermes_agent_context_limits={},
        hermes_agent_auxiliary_tasks=defaults["hermes_agent_auxiliary_tasks"],
    )
    return _jinja_env().from_string(template).render(hermes_agent_profile=profile, **context)


@pytest.mark.parametrize(
    "profile", [p for p in _locked() if "model" not in p], ids=lambda p: p["name"]
)
def test_locked_profiles_without_a_model_render_as_before(profile: dict) -> None:
    current = (ROLE_ROOT / "templates" / "config-profile.yaml.j2").read_text()
    new_line = (
        "{% set hermes_agent_model = (hermes_agent_profile.model | default(hermes_agent_locked_profile_model)) "
        "if _profile_locked else hermes_agent_profile.model | default(hermes_agent_model) %}"
    )
    assert new_line in current
    before = current.replace(new_line, PRE_SHADOW_MODEL_LINE)
    assert _render_text(profile, current) == _render_text(profile, before)
