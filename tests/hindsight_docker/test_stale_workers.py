"""The filter names only the workers that are absent from the inventory and dead."""
import runpy
from pathlib import Path

MOD = runpy.run_path(str(Path(__file__).resolve().parents[2] / "plugins" / "filter" / "hindsight_stale_workers.py"))
hindsight_stale_worker_ids = MOD["hindsight_stale_worker_ids"]
_timedelta_str_to_seconds = MOD["_timedelta_str_to_seconds"]


def test_only_dead_workers_outside_the_inventory_are_stale():
    sample = (
        "Processing tasks across 4 worker(s):\n\n"
        "Worker: alive-present (1 task(s))\n"
        "  a1b2c3d4  retain               bank=demo  running=0:05:00  last_update=0:05:00 ago\n\n"
        "Worker: alive-absent (1 task(s))\n"
        "  b2c3d4e5  retain               bank=demo  running=0:05:00  last_update=0:05:00 ago\n\n"
        "Worker: dead-absent (1 task(s))\n"
        "  c3d4e5f6  consolidation        bank=demo  running=2:10:00  last_update=2:10:00 ago\n\n"
        "Worker: present-but-stale (1 task(s))\n"
        "  d4e5f6a7  reflect              bank=demo  running=5:00:00  last_update=5:00:00 ago\n\n"
    )
    inventory = ["alive-present", "present-but-stale"]
    got = hindsight_stale_worker_ids(sample, inventory, dead_threshold_seconds=4800)
    assert got == ["dead-absent"], got


def test_ages_of_a_day_or_more_are_read():
    # str(timedelta) embeds its own ", " at >=1 day — both the
    # singular ("1 day, ...") and plural ("N days, ...") forms, plus
    # microseconds, must still parse instead of being silently read as 0.
    day_sample = (
        "Processing tasks across 2 worker(s):\n\n"
        "Worker: dead-one-day (1 task(s))\n"
        "  e5f6a7b8  retain               bank=demo  running=1 day, 0:00:00  last_update=1 day, 0:00:00 ago\n\n"
        "Worker: dead-two-days (1 task(s))\n"
        "  f6a7b8c9  retain               bank=demo  running=2 days, 3:04:05.123456"
        "  last_update=2 days, 3:04:05.123456 ago\n\n"
    )
    got_days = hindsight_stale_worker_ids(day_sample, [], dead_threshold_seconds=4800)
    assert set(got_days) == {"dead-one-day", "dead-two-days"}, got_days
    assert _timedelta_str_to_seconds("1 day, 0:00:00") == 86400
    assert _timedelta_str_to_seconds("2 days, 3:04:05.123456") == 2 * 86400 + 3 * 3600 + 4 * 60 + 5
