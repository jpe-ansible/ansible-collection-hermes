"""Shared fixtures for the brain-watchdog safety contract checks.

The watchdog pauses and resumes seeded cron jobs. Tests assert that transitions
are debounced and recovery does not leave jobs paused.
"""

import re
from pathlib import Path

from _group_vars import load_group_vars_all
from _role_files import role_defaults_text

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
REPO_ROOT = ROLE.parents[1]
WATCHDOG = (ROLE / "templates" / "hermes-brain-watchdog.sh.j2").read_text()
DEFAULTS = role_defaults_text(ROLE)
ROUTER_DEFAULTS = role_defaults_text(REPO_ROOT / "roles" / "llm_router")
ALL_VARS = load_group_vars_all()


def _int_var(pattern: str, haystack: str, what: str) -> int:
    """Extract one integer setting, failing loudly when the key is gone.

    A bare `re.search(...).group(1)` raises AttributeError on a renamed or
    removed key, which reads as a broken test rather than a broken contract.
    """
    match = re.search(pattern, haystack, re.M)
    assert match is not None, f"could not find {what} — was it renamed or templated away?"
    return int(match.group(1))
