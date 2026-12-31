"""Each requested Hermes identity has its scheduled run rows."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from jinja2 import Environment, StrictUndefined
from jinja2.nativetypes import NativeEnvironment

from _role_files import role_defaults

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
DEFAULTS = role_defaults(ROLE)

_JINJA = Environment(autoescape=False)

EXPECTED_RUNS = {
    "donna": {
        "four times a day": ("assistant-pulse", "39 12,16,20,0 * * *"),
        "morning": ("assistant-daily-brief", "57 10 * * *"),
        "evening": ("assistant-evening-wrap", "10 23 * * *"),
        "nightly": ("assistant-nightly-research", "40 2 * * *"),
    },
    "pepper": {
        "hourly": ("ai-news-hourly", "18 * * * *"),
        "morning": ("pepper-ai-news-digest", "11 12 * * *"),
        "midday": ("pepper-open-items-follow-up", "11 17 * * *"),
        "marketplace": ("pepper-marketplace-watch", "7 14 * * *"),
        "evening": ("pepper-daily-summary", "19 23 * * *"),
        "nightly": ("pepper-intake-memory-tidy", "19 7 * * *"),
    },
    "vikunja": {
        "hourly": ("vikunja-triage-sweep", "12 * * * *"),
        "morning": ("vikunja-windows-sweep", "50 6 * * *"),
        "nightly": ("vikunja-nightly-maintenance", "31 7 * * *"),
    },
}

OWNERS = {"donna": "donna", "pepper": "pepper", "vikunja": "hermes"}

NEW_ROWS = {
    "pepper-ai-news-digest",
    "pepper-open-items-follow-up",
    "pepper-daily-summary",
    "pepper-intake-memory-tidy",
    "pepper-marketplace-watch",
}

QUARTER_HOUR_MINUTES = {0, 15, 30, 45}

# Rows whose own catalog prompt states the quiet-run rules, so they carry no
# prompt_tail of their own.
OWN_PROMPT_ROWS = {
    "pepper-open-items-follow-up": "hermes_agent_pepper_follow_up_cron_prompt",
    "pepper-daily-summary": "hermes_agent_pepper_daily_summary_cron_prompt",
    "pepper-marketplace-watch": "hermes_agent_pepper_marketplace_watch_cron_prompt",
}


WATCH_CHANNELS = {
    "pepper-marketplace-watch": "hermes_agent_slack_muse_channel",
    "pepper-computer-use-watch": "hermes_agent_ai_news_hourly_channel",
}


def _owned_jobs(identity: str) -> dict[str, dict]:
    context = dict(DEFAULTS, hermes_agent_id=identity, ai_agent_owner={})
    rendered = _JINJA.from_string(
        DEFAULTS["hermes_agent_direct_cron_jobs_owned"]
    ).render(**context)
    rows = ast.literal_eval(rendered)
    return {
        _JINJA.from_string(row["name"]).render(**context): row
        for row in rows
    }


def _render_schedule(row: dict) -> str:
    return _JINJA.from_string(row["schedule"]).render(**DEFAULTS)


def test_each_identity_owns_its_rows() -> None:
    for identity, categories in EXPECTED_RUNS.items():
        # Tracker rows retain the role's existing default [hermes] owner.
        owned = _owned_jobs(OWNERS[identity])
        for category, (name, expected_schedule) in categories.items():
            assert name in owned, f"{identity} is missing its {category} run"
            assert _render_schedule(owned[name]) == expected_schedule


def test_pepper_rows_do_not_use_donnas_assistant_prompts() -> None:
    pepper_rows = _owned_jobs(OWNERS["pepper"]).values()
    assert all(
        not row["prompt_var"].startswith("hermes_agent_assistant_")
        for row in pepper_rows
    )


def test_pepper_daily_runs_deliver_to_the_news_channel_and_each_watch_to_its_own() -> None:
    for row in DEFAULTS["hermes_agent_direct_cron_jobs_pepper_daily_runs"]:
        channel = WATCH_CHANNELS.get(row["name"], "hermes_agent_ai_news_hourly_channel")
        assert row["deliver"] == f"slack:{{{{ {channel} }}}}", row["name"]


def test_no_pepper_scheduled_job_delivers_to_the_status_channel() -> None:
    pepper_rows = _owned_jobs(OWNERS["pepper"])
    assert pepper_rows
    for name, row in pepper_rows.items():
        assert "hermes_agent_slack_status_channel" not in row.get("deliver", ""), name


@pytest.mark.parametrize(
    ("news_channel", "status_channel", "expected"),
    [("", "CSTATUS", False), ("CNEWS", "", True)],
)
def test_pepper_news_runs_require_their_delivery_channel(
    news_channel: str, status_channel: str, expected: bool
) -> None:
    env = NativeEnvironment(undefined=StrictUndefined)
    env.filters["bool"] = bool
    context = {
        "hermes_agent_ai_news_hourly_enabled": True,
        "hermes_agent_pepper_release_watch_enabled": True,
        "hermes_agent_pepper_research_enabled": True,
        "hermes_agent_ai_news_hourly_channel": news_channel,
        "hermes_agent_slack_status_channel": status_channel,
        "hermes_agent_slack_bot_token": "fixture-bot-token",
        "hermes_agent_slack_app_token": "fixture-app-token",
    }
    rows = (
        DEFAULTS["hermes_agent_direct_cron_jobs_ai_news_hourly"]
        + DEFAULTS["hermes_agent_direct_cron_jobs_pepper_release_watch"]
        + DEFAULTS["hermes_agent_direct_cron_jobs_pepper_daily_runs"]
    )
    for row in rows:
        if row["name"] in WATCH_CHANNELS:
            continue
        assert env.from_string(row["enabled"]).render(**context) is expected, row["name"]


@pytest.mark.parametrize(("name", "variable"), WATCH_CHANNELS.items())
def test_each_watch_requires_its_channel(name: str, variable: str) -> None:
    env = NativeEnvironment(undefined=StrictUndefined)
    env.filters["bool"] = bool
    row = next(
        row for row in DEFAULTS["hermes_agent_direct_cron_jobs_pepper_daily_runs"] if row["name"] == name
    )
    for channel in ("", "CFIXTURE"):
        assert env.from_string(row["enabled"]).render(
            hermes_agent_pepper_research_enabled=True,
            hermes_agent_slack_bot_token="fixture-bot-token",
            hermes_agent_slack_app_token="fixture-app-token",
            **{variable: channel},
        ) is bool(channel)


def test_new_daily_rows_use_staggered_non_quarter_hour_start_times() -> None:
    jobs = {
        _JINJA.from_string(row["name"]).render(**DEFAULTS): row
        for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    }
    fire_minutes = set()
    for name in NEW_ROWS:
        schedule = _render_schedule(jobs[name])
        minute_field, hour_field, day, month, weekday = schedule.split()
        minute = int(minute_field)
        hour = int(hour_field)
        assert minute not in QUARTER_HOUR_MINUTES, (name, schedule)
        assert (day, month, weekday) == ("*", "*", "*"), (name, schedule)
        fire_minute = hour * 60 + minute
        assert fire_minute not in fire_minutes, (name, schedule)
        fire_minutes.add(fire_minute)


def test_new_prompts_end_quietly_and_check_their_sent_record() -> None:
    jobs = {
        _JINJA.from_string(row["name"]).render(**DEFAULTS): row
        for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    }
    for name in NEW_ROWS - set(OWN_PROMPT_ROWS):
        tail = " ".join(jobs[name]["prompt_tail"].split())
        assert "check this job's sent record" in tail, name
        assert "once in a rolling 24-hour period" in tail, name
        assert tail.endswith(
            "If nothing changed since the last run, reply exactly [SILENT]."
        ), name


def test_pepper_rows_with_their_own_prompt_use_the_catalog() -> None:
    jobs = {
        _JINJA.from_string(row["name"]).render(**DEFAULTS): row
        for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    }
    for name, prompt_var in OWN_PROMPT_ROWS.items():
        row = jobs[name]
        assert row["prompt_var"] == prompt_var, name
        assert prompt_var in DEFAULTS["hermes_agent_catalog_prompt_sources"], prompt_var
        assert "prompt_tail" not in row, name


def test_pepper_weekly_scouting_row_uses_the_scouting_prompt_on_the_research_gate() -> None:
    jobs = {
        _JINJA.from_string(row["name"]).render(**DEFAULTS): row
        for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    }
    row = jobs["pepper-weekly-scouting"]
    assert _render_schedule(row) == "33 3 * * 0"
    assert row["prompt_var"] == "hermes_agent_pepper_scouting_cron_prompt"
    assert row["identities"] == ["pepper"]
    assert row["deliver"] == "slack:{{ hermes_agent_ai_news_hourly_channel }}"
    assert "hermes_agent_pepper_scouting_cron_prompt" in DEFAULTS["hermes_agent_catalog_prompt_sources"]


def test_only_ai_news_and_weekly_scouting_runs_get_the_inbox_a2a_toolset() -> None:
    env = NativeEnvironment()
    env.filters["difference"] = lambda values, excluded: [
        value for value in values if value not in excluded
    ]
    jobs = {
        _JINJA.from_string(row["name"]).render(**DEFAULTS): row
        for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    }
    context = {
        "hermes_agent_pepper_research_toolsets": ["web", "file", "skills", "memory", "todo", "kanban"]
    }
    for name in ("ai-news-hourly", "pepper-ai-news-digest"):
        rendered = env.from_string(jobs[name]["enabled_toolsets"]).render(**context)
        assert rendered == ["web", "file", "skills", "memory", "todo", "a2a"]
    scouting = env.from_string(jobs["pepper-weekly-scouting"]["enabled_toolsets"]).render(**context)
    assert scouting == ["web", "file", "skills", "memory", "todo", "kanban", "a2a"]
    for name in ("pepper-open-items-follow-up", "pepper-daily-summary"):
        rendered = env.from_string(jobs[name]["enabled_toolsets"]).render(**context)
        assert "a2a" not in rendered


def test_pepper_computer_use_watch_runs_twice_a_week_from_the_catalog() -> None:
    row = next(
        row for row in DEFAULTS["hermes_agent_direct_cron_jobs"] if row["name"] == "pepper-computer-use-watch"
    )
    assert row["schedule"] == "37 14 * * 1,4"
    assert row["prompt_var"] in DEFAULTS["hermes_agent_catalog_prompt_sources"]


def test_tracker_nightly_maintenance_is_not_hourly() -> None:
    tracker = _owned_jobs(OWNERS["vikunja"])
    schedule = _render_schedule(tracker["vikunja-nightly-maintenance"])
    assert schedule == "31 7 * * *"
    assert schedule.split()[1] != "*"
