"""Twice-daily home-channel digest jobs and their narrow main-channel exemption."""

from pathlib import Path

from jinja2 import Environment

from _cron_targets_shared import MAIN, _direct_passes, _job
from _role_files import role_defaults

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
DEFAULTS = role_defaults(ROLE)
ENV = Environment(autoescape=False)


def _digest_jobs() -> list[dict]:
    return [
        job for job in DEFAULTS["hermes_agent_direct_cron_jobs"]
        if job.get("name") in {"daily-digest-morning", "daily-digest-evening"}
    ]


def test_digest_and_hourly_watch_jobs_render_expected_schedule_and_scope() -> None:
    jobs = _digest_jobs()
    assert [job["name"] for job in jobs] == ["daily-digest-morning", "daily-digest-evening"]

    allowed_minutes = set(DEFAULTS["hermes_agent_digest_minutes"])
    hours = []
    for job in jobs:
        schedule = str(job["schedule"])
        for dummy in range(3):
            if "{{" not in schedule:
                break
            schedule = ENV.from_string(schedule).render(**DEFAULTS).strip()
        minute, hour = schedule.split()[:2]
        assert int(minute) in allowed_minutes
        hours.append(int(hour))
        assert job["home_channel_digest"] is True

    assert hours == [11, 22]

    watch_jobs = [
        job for job in DEFAULTS["hermes_agent_direct_cron_jobs"]
        if job.get("name") == "hourly-watch"
    ]
    assert len(watch_jobs) == 1
    watch = watch_jobs[0]
    assert watch["identities"] == ["jarvis"]
    assert watch["skill"] == "device-care"
    assert watch["home_channel_digest"] is True
    schedule = str(watch["schedule"])
    for dummy in range(3):
        if "{{" not in schedule:
            break
        schedule = ENV.from_string(schedule).render(**DEFAULTS).strip()
    assert schedule == "14 * * * *"


def test_home_channel_exemption_clears_only_exact_home_channel_deliver_target() -> None:
    assert _direct_passes(_job(deliver=f"slack:{MAIN}", failure_deliver="local",
                               home_channel_digest=True))
    assert not _direct_passes(_job(deliver=f"slack:{MAIN},slack:C0EXAMPLEALL",
                                   failure_deliver="local", home_channel_digest=True))
    assert not _direct_passes(_job(deliver="slack:bad_target", failure_deliver="local",
                                   home_channel_digest=True))
