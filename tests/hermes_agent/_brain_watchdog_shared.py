"""Shared fixtures for the brain-watchdog safety contract checks.

The watchdog pauses and resumes seeded cron jobs. Tests assert that transitions
are debounced and recovery does not leave jobs paused.
"""

from pathlib import Path

from _role_files import role_defaults_text

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
WATCHDOG = (ROLE / "templates" / "hermes-brain-watchdog.sh.j2").read_text()
DEFAULTS = role_defaults_text(ROLE)
