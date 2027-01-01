"""Tracker sweeps, summaries and hourly activity reports.

The rows live in 45-tracker-agent-cron-jobs.yml and reach the gateway through
the ``hermes_agent_direct_cron_jobs`` join in 43-direct-cron-jobs-core.yml.
What is pinned here is the part the generic fleet tests cannot express for
these rows: each row names its agent's public router model, one switch gates
all rows, schedules avoid quarter-hour ticks and remain at least four minutes
apart, the nightly run fires once a day, and prompts come from the catalog.

The fleet-wide half of the minute choice — no start minute any other enabled
job already uses — is test_cron_stagger.py; the minutes in the defaults file
were chosen so both that guard and the assertions here hold together.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

from _role_files import role_defaults
from jinja2 import Environment
from test_profile_slack_routes import _profile_deliver_targets

REPO_ROOT = Path(__file__).resolve().parents[2]
ROLE = REPO_ROOT / "roles" / "hermes_agent"
DEFAULTS = role_defaults(ROLE)

_JINJA_ENV = Environment(autoescape=False)
_JINJA_ENV.filters["bool"] = bool  # an Ansible filter, not a plain-Jinja one

SWITCH = "hermes_agent_tracker_cron_enabled"

ROWS = {
    "vikunja-triage-sweep": {
        "schedule_var": "hermes_agent_tracker_triage_cron_schedule",
        "prompt_var": "hermes_agent_tracker_triage_cron_prompt",
        "model": "agent-vikunja-triage",
    },
    "vikunja-split": {
        "schedule_var": "hermes_agent_tracker_split_cron_schedule",
        "prompt_var": "hermes_agent_tracker_split_cron_prompt",
        "enabled": (
            "{{ hermes_agent_vikunja_pm_cron_enabled | bool\n"
            "   and hermes_agent_coding_repositories | trim | length > 0 }}"
        ),
        "model": "{{ hermes_agent_cron_model }}",
        "toolsets": ["mcp-vikunja_triage"],
        "skill": "mattpocock/to-tickets",
    },
    "vikunja-nightly-maintenance": {
        "schedule_var": "hermes_agent_tracker_nightly_cron_schedule",
        "prompt_var": "hermes_agent_tracker_nightly_cron_prompt",
        "model": "agent-vikunja-nightly",
    },
    "vikunja-windows-sweep": {
        "schedule_var": "hermes_agent_tracker_windows_cron_schedule",
        "prompt_var": "hermes_agent_tracker_windows_cron_prompt",
        "model": "agent-vikunja-windows",
    },
    "vikunja-activity": {
        "schedule_var": "hermes_agent_vikunja_activity_cron_schedule",
        "prompt_var": "hermes_agent_tracker_activity_cron_prompt",
        "model": "{{ hermes_agent_cron_model }}",
        "toolsets": ["mcp-vikunja_triage"],
    },
}

QUARTER_HOUR_MINUTES = {0, 15, 30, 45}


def _rows() -> dict[str, dict]:
    return {
        row["name"]: row
        for row in DEFAULTS["hermes_agent_tracker_cron_jobs"]
        if row["name"].startswith("vikunja-")
    }


def _render(value: object, **overrides) -> str:
    context = {**DEFAULTS, **overrides}
    return _JINJA_ENV.from_string(str(value)).render(**context).strip()


def _minute_of_day(schedule: str) -> set[int]:
    minute_field, hour_field = schedule.split()[:2]
    minutes = {int(part) for part in minute_field.split(",")}
    hours = set(range(24)) if hour_field == "*" else {
        int(part) for part in hour_field.split(",")
    }
    return {hour * 60 + minute for hour in hours for minute in minutes}


def test_rows_name_their_agent_model_prompt_and_shared_switch() -> None:
    rows = _rows()
    assert set(rows) == set(ROWS)
    for name, expected in ROWS.items():
        row = rows[name]
        assert row["schedule"] == "{{ " + expected["schedule_var"] + " }}"
        assert row["prompt_var"] == expected["prompt_var"]
        assert row["model"] == expected["model"]
        assert row["skill"] == expected.get("skill", "")
        assert row["enabled_toolsets"] == expected.get("toolsets", [])
        assert row["deliver"] == "{{ hermes_agent_tracker_cron_deliver }}"
        assert row["enabled"] == expected.get("enabled", "{{ hermes_agent_vikunja_pm_cron_enabled }}")
        if name.endswith("-sweep"):
            assert row["append_generic_footer"] is False
            assert "[SILENT]" in DEFAULTS[row["prompt_var"]]


def test_the_split_skill_is_deployed_to_the_home_its_job_runs_in() -> None:
    profile, = [p for p in DEFAULTS["_hermes_agent_tracker_profiles"] if p["name"] == "vikunja-pm"]
    assert _rows()["vikunja-split"]["skill"] in profile["skills"]


@pytest.mark.parametrize(("gate", "repositories", "enabled"), [
    (True, "org/app, org/web", True), (True, " ", False), (False, "org/app", False),
    (True, DEFAULTS["hermes_agent_coding_repositories"], False),
])
def test_the_split_job_runs_only_with_repositories(gate: bool, repositories: str, enabled: bool) -> None:
    variables = {
        "hermes_agent_vikunja_pm_cron_enabled": gate,
        "hermes_agent_coding_repositories": repositories,
    }
    value = Templar(loader=DataLoader(), variables=variables).template(
        trust_as_template(_rows()["vikunja-split"]["enabled"])
    )
    # The pause task reads the value without the bool filter, so a text "False" would count as on.
    assert value is enabled


def test_vikunja_reports_require_the_profile_and_first_channel() -> None:
    assert DEFAULTS[SWITCH] is True
    gate = DEFAULTS["hermes_agent_vikunja_pm_cron_enabled"]
    context = dict(llm_router_hermes_vikunja_pm_key_enabled=True,
                   hermes_agent_slack_profile_deliver_targets={"vikunja-pm": "slack:reports"})
    assert _render(DEFAULTS["hermes_agent_tracker_cron_deliver"], **context) == "slack:reports"
    assert _render(gate, **context) == "True"
    assert _render(gate, **context, **{SWITCH: False}) == "False"
    assert _render(gate, **{**context, "llm_router_hermes_vikunja_pm_key_enabled": False}) == "False"
    assert _render(gate, **{**context, "hermes_agent_slack_profile_deliver_targets": {}}) == "False"


def test_every_row_takes_its_shared_keys_from_one_anchor() -> None:
    common = DEFAULTS["hermes_agent_tracker_cron_common"]
    source = (ROLE / "defaults" / "main" / "45-tracker-agent-cron-jobs.yml").read_text()
    # The Vikunja rows and the Zammad anchor.
    assert source.count("<<: *tracker_cron_common") == len(ROWS) + 1
    for name, row in _rows().items():
        for key, value in common.items():
            expected_value = ROWS[name].get(
                "toolsets" if key == "enabled_toolsets" else key, value
            )
            assert row[key] == expected_value, key


def test_moved_rows_run_on_vikunja_pm_and_their_root_copies_are_withdrawn() -> None:
    withdrawn = DEFAULTS["hermes_agent_tracker_moved_off_default_home_cron_names"]
    for name in ROWS:
        assert _rows()[name]["hermes_home"] == (
            "{{ hermes_agent_hermes_home }}/profiles/vikunja-pm"
        ), name
        assert name in withdrawn, name


def test_each_schedule_uses_one_non_quarter_hour_minute() -> None:
    for name in ROWS:
        schedule = _render(_rows()[name]["schedule"])
        minutes = {int(part) for part in schedule.split()[0].split(",")}
        assert len(minutes) == 1, f"{name}: {schedule!r} uses more than one minute"
        assert not minutes & QUARTER_HOUR_MINUTES, f"{name}: {schedule!r}"


def test_any_two_tracker_rows_start_at_least_four_minutes_apart() -> None:
    schedules = [
        sorted(_minute_of_day(_render(_rows()[name]["schedule"]))) for name in ROWS
    ]
    for index, first in enumerate(schedules):
        for second in schedules[index + 1 :]:
            for a in first:
                for b in second:
                    gap = min((a - b) % 1440, (b - a) % 1440)
                    assert gap >= 4, (
                        f"{first} vs {second}: minutes-of-day {a} and {b} "
                        f"are only {gap} apart"
                    )


def test_tracker_nightly_schedule_fires_once_a_day() -> None:
    schedule = _render(_rows()["vikunja-nightly-maintenance"]["schedule"])
    minute, hour, day, month, weekday = schedule.split()
    assert minute.isdigit(), schedule
    assert hour.isdigit(), schedule
    assert (day, month, weekday) == ("*", "*", "*"), schedule


def test_the_joined_fleet_list_carries_each_row_exactly_once() -> None:
    joined_names = [
        entry["name"] for entry in DEFAULTS["hermes_agent_direct_cron_jobs"]
    ]
    for name in ROWS:
        assert joined_names.count(name) == 1, name
    assert {"vikunja-round", "zammad-round"}.isdisjoint(joined_names)


def test_each_prompt_comes_from_the_prompt_catalog() -> None:
    sources = DEFAULTS["hermes_agent_catalog_prompt_sources"]
    for expected in ROWS.values():
        assert sources[expected["prompt_var"]]["prompt_file"].startswith(("hermes-vikunja-", "hermes-tracker-"))


@pytest.mark.parametrize(("name", "profile"), [
    ("vikunja-activity", "vikunja-pm"),
    ("zammad-activity", "zammad-ops"),
])
def test_activity_reports_go_to_the_first_channel_of_their_agent(name, profile):
    row, = [job for job in DEFAULTS["hermes_agent_direct_cron_jobs"] if job["name"] == name]
    assert row["hermes_home"].endswith(f"/profiles/{profile}")
    assert row["prompt_var"] == "hermes_agent_tracker_activity_cron_prompt"
    target = _render(
        DEFAULTS[row["deliver"].strip("{} ")],
        hermes_agent_slack_profile_deliver_targets={profile: "slack:first"},
    )
    assert target == "slack:first"


def test_tracker_warning_names_the_missing_channel_once_per_enabled_profile():
    tasks = yaml.safe_load((ROLE / "tasks/cron_reconcile.yml").read_text())
    warning, = [task for task in tasks if task["name"].startswith("Warn when a tracker")]
    assert warning["loop"] == "{{ _hermes_agent_tracker_profiles }}"
    assert any("item.feature_gate" in condition for condition in warning["when"])
    for value, missing in (([], "report"), (["reports"], "question"), (["reports", "questions"], "")):
        item = {"name": "vikunja-pm"}
        channels = {item["name"]: value}
        context = dict(item=item, hermes_agent_slack_profile_channel_lists=channels,
                       hermes_agent_slack_profile_deliver_targets=_profile_deliver_targets(channels))
        context["has_report"] = _render(warning["vars"]["has_report"], **context) == "True"
        assert _render("{{ " + warning["when"][-1] + " }}", **context) == str(bool(missing))
        if missing:
            assert f"no {missing} channel" in _render(warning["ansible.builtin.debug"]["msg"], **context)
