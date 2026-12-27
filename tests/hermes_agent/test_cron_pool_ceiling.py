"""The shared cron deadline stays below the cadence and router limits."""

from __future__ import annotations

import pytest

from _cron_pool_ceiling_shared import (
    min_job_interval_seconds,
    render_wall_timeout_seconds,
    resolved_defaults,
    wall_timeout_seconds,
)
from cron_schedule import cron_min_gap_minutes


@pytest.mark.parametrize(
    ("schedule", "expected_minutes"),
    [
        ("7 * * * *", 60),  # hourly at a fixed minute
        ("4 8-22 * * *", 60),  # hourly within a range
        ("19 0,12,16,19 * * *", 180),  # uneven hour list, tightest gap wins
        ("22 */6 * * *", 360),  # every-6-hours step
        ("*/15 * * * *", 15),  # every-15-minutes step
        ("0 2 * * *", 1440),  # once a day
        ("* * * * *", 1),  # fires every minute
    ],
)
def test_cron_min_gap_minutes(schedule: str, expected_minutes: int) -> None:
    assert cron_min_gap_minutes(schedule) == expected_minutes


def test_cron_min_gap_minutes_ignores_dow_conservatively() -> None:
    """A Monday-only job (dow=1) is read as if it fired every day at that
    minute/hour — the gap comes out SMALLER than the job's true weekly
    cadence, never larger. That direction is the safe one: this filter feeds
    a divisor for a safety ceiling, and under-estimating a gap only makes the
    derived ceiling tighter than strictly necessary, never lets it exceed a
    job's real cadence.
    """
    every_day = cron_min_gap_minutes("13 8 * * *")
    monday_only = cron_min_gap_minutes("13 8 * * 1")
    assert every_day == monday_only == 1440


def test_min_job_interval_matches_the_tightest_known_schedule() -> None:
    """Several jobs in hermes_agent_direct_cron_jobs fire hourly (e.g.
    splunk-triage, splunk-error-triage-v2, daily-status within its window);
    nothing in that list is tighter. 3600s is the real floor today, not a
    fixture value invented for this test.
    """
    assert min_job_interval_seconds() == 3600


def test_job_with_own_wall_clock_does_not_set_store_wide_cadence() -> None:
    defaults = resolved_defaults()
    fast_job = {
        "name": "fixture-fast",
        "schedule": "*/5 * * * *",
        "wall_clock_seconds": 120,
    }
    with_override = {
        **defaults,
        "hermes_agent_direct_cron_jobs": [
            *defaults["hermes_agent_direct_cron_jobs"],
            fast_job,
        ],
    }

    assert min_job_interval_seconds(with_override) == 3600
    assert wall_timeout_seconds(
        with_override, router_timeout_seconds=min_job_interval_seconds(with_override)
    ) == 1800

    without_override = {
        **defaults,
        "hermes_agent_direct_cron_jobs": [
            *defaults["hermes_agent_direct_cron_jobs"],
            {"name": "fixture-fast", "schedule": "*/5 * * * *"},
        ],
    }
    assert min_job_interval_seconds(without_override) == 300


@pytest.mark.parametrize("interval, factor, timeout, expected", [
    (1000, 0.5, 100000, 500),
    (999999, 1.0, 100, 99),
])
def test_tighter_limit_caps_the_cron_deadline(interval, factor, timeout, expected):
    assert render_wall_timeout_seconds(interval, factor, timeout) == expected


def test_router_timeout_input_changes_the_real_ceiling() -> None:
    defaults = resolved_defaults()
    schedule_ceiling = int(
        min_job_interval_seconds(defaults)
        * defaults["hermes_agent_cron_pool_safety_factor"]
    )

    assert wall_timeout_seconds(
        defaults, router_timeout_seconds=schedule_ceiling
    ) == schedule_ceiling - 1
    assert wall_timeout_seconds(
        defaults, router_timeout_seconds=schedule_ceiling + 2
    ) == schedule_ceiling


def test_a_looser_safety_factor_widens_the_ceiling_but_stays_under_cadence() -> None:
    """Mutation check on the formula's shape: raising the safety factor (a
    role var, not a constant baked into the formula) should move the ceiling
    up while the `< min_interval` invariant keeps holding on its own — proof
    the bound comes from the factor being < 1.0, not from 0.5 specifically.
    """
    defaults = resolved_defaults()
    loose = {**defaults, "hermes_agent_cron_pool_safety_factor": 0.9}
    router_timeout_seconds = min_job_interval_seconds(defaults)
    baseline_ceiling = wall_timeout_seconds(
        defaults, router_timeout_seconds=router_timeout_seconds
    )
    loose_ceiling = wall_timeout_seconds(
        loose, router_timeout_seconds=router_timeout_seconds
    )
    min_interval = min_job_interval_seconds(defaults)

    assert loose_ceiling > baseline_ceiling
    assert loose_ceiling < min_interval
