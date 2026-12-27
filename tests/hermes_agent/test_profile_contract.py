from __future__ import annotations

import json
import re
from typing import Any

import pytest
import yaml
from ansible.plugins.filter.core import combine
from jinja2 import Environment, FileSystemLoader

from _role_files import role_default_subset, role_defaults, role_tasks, template_text
from _cron_pool_ceiling_shared import (
    min_job_interval_seconds,
    run_budget_seconds,
    wall_timeout_seconds,
)
from _collection_files import role_dir
ROLE_ROOT = role_dir("hermes_agent")

_RENDER_CONTEXT: dict[str, Any] = {
    "hermes_agent_plugins_enabled": ["dryvist-guardrails", "hindsight"],
    "hermes_agent_guardrails_github_readonly_profiles": ["github-maint"],
    "ansible_managed": "managed",
    "hermes_agent_model": "hermes-default",
    "hermes_agent_locked_profile_model": "local-review-fixture",
    "hermes_agent_model_provider": "custom",
    "hermes_agent_model_shared_provider_name": "hermes-shared",
    "hermes_agent_model_shared_provider": "custom:hermes-shared",
    "hermes_agent_model_base_url": "https://llm.example.com/v1",
    "hermes_agent_web_backend": "ddgs",
    "hermes_agent_web_extract_backend": "",
    "hermes_agent_model_api_mode": "chat_completions",
    "hermes_agent_model_context_length": 65536,
    "hermes_agent_model_max_tokens": 8192,
    "hermes_agent_memory_provider": "hindsight",
    "hermes_agent_log_level": "DEBUG",
    "hermes_agent_max_turns": 90,
    "hermes_agent_cron_wall_timeout_seconds": wall_timeout_seconds(
        router_timeout_seconds=min_job_interval_seconds()
    ),
    "hermes_agent_run_budget_seconds": run_budget_seconds(
        router_timeout_seconds=min_job_interval_seconds()
    ),
    "hermes_agent_context_compression_enabled": True,
    "hermes_agent_context_compression_threshold": 0.75,
    "hermes_agent_compression_model": "hermes-default",
    "hermes_agent_kanban_goal_mode": True,
    "hermes_agent_slack_scheduling_toolsets": [],
    "hermes_agent_kanban_goal_judge_model": "judge",
    "hermes_agent_kanban_goal_judge_timeout_seconds": 60,
    "hermes_agent_session_reset_at_hour": 4,
    "hermes_agent_session_reset_idle_minutes": 1440,
    "hermes_agent_session_auto_prune": True,
    "hermes_agent_session_retention_days": 90,
    "hermes_agent_mcp_tool_timeout_seconds": 180,
    "hermes_agent_docs_mcp_url": "https://mcp.example.com/docs",
    "hermes_agent_grep_mcp_url": "https://grep.example.test",
    "hermes_agent_vikunja_mcp_url": "https://mcp.example.com/vikunja",
    "hermes_agent_vikunja_api_token": "",
    "hermes_agent_nautobot_mcp_url": "https://mcp.example.com/nautobot",
    "hermes_agent_splunk_mcp_enabled": True,
    "hermes_agent_splunk_access": True,
    "hermes_agent_splunk_mcp_url": "https://mcp.example.com/splunk",
    "hermes_agent_docs_mcp_enabled": True,
    "hermes_agent_grep_mcp_enabled": True,
    "hermes_agent_vikunja_mcp_enabled": True,
    "hermes_agent_nautobot_mcp_enabled": False,
    "hermes_agent_timezone": "UTC",
}

_RENDER_CONTEXT.update(
    role_default_subset(
        ROLE_ROOT,
        "hermes_agent_browser_auto_local_for_private_urls",
        "hermes_agent_browser_args",
        "hermes_agent_browser_inactivity_timeout",
        "hermes_agent_chromium_executable",
    )
)


def _jinja_env() -> Environment:
    # A loader, so `{% include %}` in an env template resolves out of the
    # role's templates/ dir the way Ansible's own template action resolves it.
    env = Environment(autoescape=False, loader=FileSystemLoader(ROLE_ROOT / "templates"))
    env.filters["to_json"] = json.dumps
    env.filters["bool"] = bool
    # Ansible's own filter: a stand-in that ignored `recursive` hid a repeated key in locked profiles.
    env.filters["combine"] = combine
    env.filters["comment"] = lambda v: f"# {v}"
    # A stable test-only key derived from the full descriptor. Runtime uses the
    # dryvist.homelab filter to select these exact OpenBao fields.
    env.filters["dryvist.homelab.secret_path"] = lambda descriptor, form="field": json.dumps(
        {"form": form, **descriptor}, sort_keys=True
    )
    # Passthrough: this module isn't testing router-key selection (that's
    # test_profile_router_key_selection.py), just credential blanking, so a
    # missing bao_apps_secrets field should render blank here, not raise.
    env.filters["mandatory"] = lambda v, msg="": v
    env.filters["regex_replace"] = lambda value, pattern, replacement: re.sub(pattern, replacement, str(value))
    env.tests["contains"] = lambda seq, item: item in seq
    return env


def _defaults() -> dict[str, Any]:
    return role_defaults(ROLE_ROOT)


def _managed_learning_render_context(memory_provider: str) -> dict[str, Any]:
    defaults = _defaults()
    return {
        "hermes_agent_skills_creation_nudge_interval": defaults[
            "hermes_agent_skills_creation_nudge_interval"
        ],
        "hermes_agent_skills_write_approval": defaults[
            "hermes_agent_skills_write_approval"
        ],
        "hermes_agent_memory_nudge_interval": int(
            _jinja_env()
            .from_string(str(defaults["hermes_agent_memory_nudge_interval"]))
            .render(hermes_agent_memory_provider=memory_provider)
        ),
        "hermes_agent_curator_enabled": defaults["hermes_agent_curator_enabled"],
    }


_RENDER_CONTEXT.update(
    _managed_learning_render_context(str(_RENDER_CONTEXT["hermes_agent_memory_provider"]))
)

_RENDER_CONTEXT["hermes_agent_vikunja_mcp_available"] = yaml.safe_load(
    _jinja_env()
    .from_string(str(_defaults()["hermes_agent_vikunja_mcp_available"]))
    .render(**_RENDER_CONTEXT)
)


def _profiles() -> list[dict[str, Any]]:
    return _defaults()["hermes_agent_profiles"]


def _regular_profiles() -> list[dict[str, Any]]:
    """Enabled profiles with the regular config shape; test_locked_profile_contract.py owns the locked shape."""
    return [p for p in _profiles() if not p.get("locked", False)]


@pytest.mark.parametrize("field, forbidden", [
    ("env", {
        "splunk-admin": {"zammad", "github"},
        "homelab-admin": {"splunk", "github"},
        "github-maint": {"splunk", "zammad"},
        "zammad-ops": {"splunk", "github", "homeassistant"},
    }),
    ("mcp", {
        "splunk-admin": {"codex", "context7", "vikunja", "nautobot"},
        "homelab-admin": {"splunk", "codex", "context7", "vikunja"},
        "github-maint": {"splunk", "codex", "context7", "vikunja", "nautobot"},
        "zammad-ops": {"splunk", "codex", "context7", "vikunja", "nautobot"},
    }),
    ("skills", {
        "splunk-admin": {"dryvist/github-issues", "dryvist/zammad-incidents", "dryvist/docs-pr"},
        "homelab-admin": {"dryvist/splunk-monitor", "dryvist/github-issues", "dryvist/docs-pr"},
        "github-maint": {"dryvist/splunk-monitor", "dryvist/zammad-incidents", "dryvist/docs-pr"},
        "zammad-ops": {"dryvist/splunk-monitor", "dryvist/github-issues", "dryvist/docs-pr"},
    }),
])
def test_profile_grants_exclude_forbidden_entries(field, forbidden) -> None:
    profiles = _profiles()
    assert forbidden.keys() <= {profile["name"] for profile in profiles}
    for profile in profiles:
        granted = profile[field] if field == "mcp" else profile.get(field, [])
        overlap = set(granted) & forbidden.get(profile["name"], set())
        assert not overlap, f"{profile['name']} grants forbidden {field} entries {sorted(overlap)}"


def test_llm_wiki_skill_is_materializable_into_any_profile_that_opts_in() -> None:
    # research/llm-wiki ships from hermes_agent_install_dir, not the dryvist
    # bundle the scoped-skills loop copies from, so it needs its own copy task
    # or a profile naming it would silently get no skill. Gated on
    # hermes_agent_wiki_enabled like the default profile's copy.
    profiles_tasks = (ROLE_ROOT / "tasks" / "profiles.yml").read_text()
    assert "Materialize the llm-wiki skill for profile" in profiles_tasks
    assert "{{ hermes_agent_install_dir }}/optional-skills/research/llm-wiki" in profiles_tasks
    assert (
        "- hermes_agent_wiki_enabled | bool and 'research/llm-wiki' in (item.skills | default([]))"
        in profiles_tasks
    )


def test_github_maint_cron_runs_in_its_own_profile_behind_the_read_token() -> None:
    """The job's read-only property comes from WHERE it runs, not its prompt.

    Two things carry it: the job must point HERMES_HOME at the github-maint
    profile (whose .env holds the read-only token and blanks everything else),
    and it must stay disabled until that token is actually seeded. Drop either
    and the job silently becomes an ordinary default-profile job.
    """
    defaults = _defaults()
    jobs = {
        entry["name"]: entry for entry in defaults["hermes_agent_direct_cron_jobs"]
    }
    entry = jobs["{{ hermes_agent_github_maint_cron_name }}"]

    assert entry["hermes_home"].endswith("/profiles/github-maint")
    assert "hermes_agent_github_read_token | length > 0" in entry["enabled"]
    assert "hermes_agent_github_issues_pat" not in entry["enabled"]
    assert defaults["hermes_agent_github_read_token"] == ""

    # Least-shared tier: the read token belongs in one profile's .env, not in
    # the default profile's .env.
    default_env = template_text(ROLE_ROOT, "hermes-env.j2")
    assert "hermes_agent_github_read_token" not in default_env


def test_default_issue_crons_use_the_short_lived_github_identity() -> None:
    jobs = {entry["name"]: entry for entry in _defaults()["hermes_agent_direct_cron_jobs"]}
    for name in (
        "{{ hermes_agent_bot_pr_triage_cron_name }}",
        "{{ hermes_agent_promotion_drift_cron_name }}",
        "{{ hermes_agent_docs_study_cron_name }}",
        "{{ hermes_agent_secrets_audit_cron_name }}",
        "{{ hermes_agent_daily_innovation_cron_name }}",
        "{{ hermes_agent_app_seeding_cron_name }}",
    ):
        job = jobs[name]
        assert job["skill"] == "hermes_agent/github-issues-api"
        assert "hermes_agent_github_identity_enabled | bool" in job["enabled"]

    skill_task = next(
        task for task in role_tasks(ROLE_ROOT)
        if task["name"] == "Deploy the Hermes GitHub issue API skill"
    )
    copy = skill_task["ansible.builtin.copy"]
    assert copy["src"] == "github-issues-api/"
    assert copy["dest"].endswith("/skills/hermes_agent/github-issues-api/")
    skill = (ROLE_ROOT / "files" / "github-issues-api" / "SKILL.md").read_text()
    assert "HERMES_GH_TOKEN_SET=author" in skill
