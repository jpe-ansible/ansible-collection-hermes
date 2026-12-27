"""No reconciled cron name is part of another job's name."""
import itertools
from pathlib import Path

from _role_files import role_defaults

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


def test_no_reconciled_cron_name_is_a_substring_of_another_job():
    """The enqueuer reconciler looks for `name in cron_list_stdout`, so a contained name reads as installed."""
    defaults = role_defaults(ROLE)
    reconciled = {job["name"] for job in defaults["hermes_agent_direct_cron_jobs"]}
    reconciled.add(defaults["hermes_agent_kanban_digest_cron_name"])
    listed = reconciled | {v for k, v in defaults.items() if k.endswith("_cron_name") and isinstance(v, str)}
    assert not [(a, b) for a, b in itertools.product(sorted(reconciled), sorted(listed)) if a != b and a in b]
