"""Only a capable agent schedules from Slack, and a deployment leaves those jobs alone."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from ansible.plugins.filter.core import FilterModule as CoreFilters
from ansible.plugins.filter.mathstuff import FilterModule as MathFilters
from ansible.plugins.test.core import TestModule as CoreTests

from _role_files import role_defaults, role_tasks
from test_a2a_config import ROLE_ROOT, _environment, _toolsets_fragment
from test_profile_env_parity import _context, _jinja_env
from test_unmanaged_cron_failure_deliver import _by_name

DEFAULTS = role_defaults(ROLE_ROOT)
POLICY = _by_name(
    role_tasks(ROLE_ROOT, "assert_curriculum_and_policy.yml"),
    "Assert the runner-enforced tool policy excludes what it must exclude",
)
OWNERSHIP_TASKS = role_tasks(ROLE_ROOT, "cron_isolated_ownership.yml")
OWNERSHIP = _by_name(OWNERSHIP_TASKS, "Assert Pepper owns only its declared jobs")
READ_JOBS = _by_name(OWNERSHIP_TASKS, "Read Pepper complete native cron inventory")

CAPABLE = {"slack_scheduling": True}
SLACK = {"platform": "slack", "chat_id": "C_FIXTURE"}
DECLARED = {"id": "1", "name": "declared", "enabled": True}

ENV = _environment()
ENV.filters.update(CoreFilters().filters())
ENV.filters.update(MathFilters().filters())
ENV.tests.update(CoreTests().tests())


def _evaluate(expression: str, context: dict):
    # compile_expression keeps lists and booleans native; it takes the expression without its braces.
    bare = expression.strip().removeprefix("{{").removesuffix("}}")
    return ENV.compile_expression(bare, undefined_to_none=False)(**context)


def _failed(task: dict, context: dict) -> list[str]:
    context = dict(context)
    for name, expression in task.get("vars", {}).items():
        context[name] = _evaluate(expression, context)
    return [c for c in task["ansible.builtin.assert"]["that"] if not _evaluate(c, context)]


def _run_with_jobs(script: str, jobs: list[dict], tmp_path: Path) -> str:
    package = tmp_path / "cron"
    package.mkdir()
    (package / "__init__.py").touch()
    (package / "jobs.py").write_text(
        f"JOBS = {jobs!r}\n"
        "def list_jobs(include_disabled=False):\n"
        "    return [j for j in JOBS if include_disabled or j.get('enabled', True)]\n"
    )
    return subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=30
    ).stdout


def _slack_toolsets(capabilities: dict) -> list[str]:
    context = {**DEFAULTS, "hermes_agent_a2a_peers": [], "hermes_agent_capabilities": capabilities}
    name = "hermes_agent_slack_scheduling_toolsets"
    context[name] = _evaluate(DEFAULTS[name], context)
    return _evaluate(DEFAULTS["hermes_agent_slack_toolsets"], context)


def test_only_donna_and_pepper_schedule_from_slack() -> None:
    scheduling = {
        identity
        for identity in DEFAULTS["hermes_agent_capabilities_by_identity"]
        if "cronjob" in _slack_toolsets(
            _evaluate(DEFAULTS["hermes_agent_capabilities"], {**DEFAULTS, "hermes_agent_identity": identity})
        )
    }
    assert scheduling == {"donna", "pepper"}
    assert "cronjob" not in DEFAULTS["hermes_agent_api_server_toolsets"]
    assert "cronjob" not in DEFAULTS["hermes_agent_cron_toolsets"]


@pytest.mark.parametrize("research", [True, False])
def test_an_isolated_agent_gets_the_tool_in_slack_only(research: bool) -> None:
    lists = yaml.safe_load(_toolsets_fragment(
        _pepper=True,
        _pepper_research=research,
        hermes_agent_pepper_research_toolsets=DEFAULTS["hermes_agent_pepper_research_toolsets"],
        hermes_agent_slack_scheduling_toolsets=["cronjob"],
    ))["platform_toolsets"]
    assert {name for name, tools in lists.items() if "cronjob" in tools} == {"slack"}


@pytest.mark.parametrize(("row", "slack"), [
    pytest.param({"mcp": ["records"], "vision_model": "ocr"}, ["todo", "vision"], id="reads-photos"),
    pytest.param({"mcp": []}, ["todo"], id="no-tools"),
])
def test_a_locked_profile_of_a_capable_agent_never_schedules(row: dict, slack: list[str]) -> None:
    profile = {"name": "desk", "description": "Answers in one channel", "locked": True, **row}
    source = (ROLE_ROOT / "templates/config-profile.yaml.j2").read_text()
    start = source.index("{% set _lifted_toolsets")
    config = yaml.safe_load(_jinja_env().from_string(
        "{% import 'config-context-limits.yaml.j2' as context_limits %}\n"
        + source[start:source.index("\nterminal:", start)]
    ).render({
        **_context(),
        "hermes_agent_run_budget_seconds": 60,
        "hermes_agent_capabilities": CAPABLE,
        "hermes_agent_slack_scheduling_toolsets": ["cronjob"],
        "hermes_agent_isolated_profiles": [profile],
        "hermes_agent_profile": profile,
        "_profile_locked": True,
        "_profile_context_limits": {},
        "_tracker_bank_tools_on": False,
    }))
    assert config["platform_toolsets"]["slack"] == slack
    assert not any("cronjob" in tools for tools in config["platform_toolsets"].values())
    assert "cronjob" in config["agent"]["disabled_toolsets"]


def _policy_failures(**overrides: object) -> list[str]:
    return _failed(POLICY, {
        **DEFAULTS,
        "hermes_agent_capabilities": CAPABLE,
        "hermes_agent_slack_toolsets": _slack_toolsets(CAPABLE),
        "hermes_agent_slack_scheduling_toolsets": ["cronjob"],
        "hermes_agent_slack_bot_token": "fixture-slack-token",
        "hermes_agent_slack_allowed_users": "U_FIXTURE",
        **overrides,
    })


@pytest.mark.parametrize("overrides", [
    pytest.param({}, id="capability-and-allowed-users"),
    pytest.param({"hermes_agent_slack_bot_token": "", "hermes_agent_slack_allowed_users": ""}, id="slack-off"),
])
def test_policy_accepts_scheduling(overrides: dict) -> None:
    assert _policy_failures(**overrides) == []


@pytest.mark.parametrize(("overrides", "refused_by"), [
    pytest.param({"hermes_agent_capabilities": {}}, "slack_scheduling", id="no-capability"),
    pytest.param({"hermes_agent_slack_allowed_users": ""}, "slack_scheduling", id="no-allowed-users"),
    pytest.param({"hermes_agent_slack_allowed_users": " "}, "slack_scheduling", id="blank-allowed-users"),
    pytest.param(
        {"hermes_agent_slack_toolsets": ["todo"], "hermes_agent_slack_allowed_users": ""}, "slack_scheduling",
        id="isolated-agent-with-its-own-slack-list",
    ),
    pytest.param(
        {"hermes_agent_api_server_toolsets": [*DEFAULTS["hermes_agent_api_server_toolsets"], "cronjob"]},
        "intersect(hermes_agent_api_server_toolsets)",
        id="api-server",
    ),
])
def test_policy_refuses_scheduling(overrides: dict, refused_by: str) -> None:
    failures = _policy_failures(**overrides)
    assert len(failures) == 1 and refused_by in failures[0], failures


def _ownership_failures(job: dict, capabilities: dict, tmp_path: Path) -> list[str]:
    reader = READ_JOBS["ansible.builtin.command"]["argv"][2]
    return _failed(OWNERSHIP, {
        "hermes_agent_capabilities": capabilities,
        "hermes_agent_direct_cron_jobs_owned": [{"name": "declared"}],
        "hermes_agent_hermes_home": "/fixture",
        "hermes_agent_pepper_cron_stores": {"files": [{"path": "/fixture/cron/jobs.json"}]},
        "hermes_agent_pepper_digest_deliver": "",
        "hermes_agent_pepper_native_cron": {"stdout": _run_with_jobs(reader, [DECLARED, job], tmp_path)},
    })


@pytest.mark.parametrize("enabled", [True, False], ids=["active", "paused"])
def test_ownership_accepts_a_job_from_slack(enabled: bool, tmp_path: Path) -> None:
    job = {"id": "2", "name": "chat: reminder", "enabled": enabled, "origin": SLACK}
    assert _ownership_failures(job, CAPABLE, tmp_path) == []


@pytest.mark.parametrize(("job", "capabilities", "refused_by"), [
    pytest.param({"name": "stray"}, CAPABLE, "difference(_declared_names)", id="no-origin"),
    pytest.param({"name": "stray", "enabled": False}, CAPABLE, "difference(_declared_names)", id="paused-no-origin"),
    pytest.param({"name": "stray", "origin": None}, CAPABLE, "difference(_declared_names)", id="null-origin"),
    pytest.param(
        {"name": "stray", "origin": {"platform": "api_server"}}, CAPABLE, "difference(_declared_names)",
        id="other-platform",
    ),
    pytest.param({"name": "chat: stray", "origin": SLACK}, {}, "difference(_declared_names)", id="no-capability"),
    pytest.param({"name": "stray", "origin": SLACK}, CAPABLE, "difference(_declared_names)", id="from-the-shell"),
])
def test_ownership_refuses(job: dict, capabilities: dict, refused_by: str, tmp_path: Path) -> None:
    failures = _ownership_failures({"id": "2", **job}, capabilities, tmp_path)
    assert len(failures) == 1 and refused_by in failures[0], failures


def test_scan_lists_a_stray_job_and_skips_one_from_slack(tmp_path: Path) -> None:
    jobs = [
        {"id": "1", "name": "stray"},
        {"id": "2", "name": "null-origin", "origin": None, "enabled": False},
        {"id": "3", "name": "chat: reminder", "origin": SLACK},
        {"id": "4", "name": "routed", "failure_deliver": "local"},
        {"id": "5", "name": "from-the-shell", "origin": SLACK},
    ]
    stdout = _run_with_jobs(DEFAULTS["hermes_agent_cron_missing_failure_deliver_scan"], jobs, tmp_path)
    assert json.loads(stdout) == [
        {"id": "1", "name": "stray"}, {"id": "2", "name": "null-origin"}, {"id": "5", "name": "from-the-shell"},
    ]


@pytest.mark.parametrize(("isolated", "check_mode", "install", "runs"), [
    pytest.param(True, False, {"changed": True}, True, id="real-run-after-an-install"),
    pytest.param(True, True, {"changed": False}, True, id="check-run-on-an-installed-guest"),
    pytest.param(True, True, {"changed": True}, False, id="check-run-before-the-install"),
    pytest.param(False, False, {"changed": False}, False, id="shared-agent"),
])
def test_ownership_check_runs(isolated: bool, check_mode: bool, install: dict, runs: bool) -> None:
    tasks = yaml.safe_load((ROLE_ROOT / "tasks/cron_reconcile.yml").read_text())
    include = _by_name(tasks, "Check that an isolated agent owns only its declared jobs")
    context = {
        "hermes_agent_is_isolated": isolated, "ansible_check_mode": check_mode, "hermes_agent_install": install,
    }
    assert all(_evaluate(condition, context) for condition in include["when"]) is runs
