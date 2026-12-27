"""Retired scripts stay available until the cron store proves they are unused."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest
import yaml
from jinja2 import Environment, StrictUndefined


REPO_ROOT = Path(__file__).resolve().parents[2]
TASKS_PATH = REPO_ROOT / "roles/hermes_agent/tasks/script_deploys.yml"
RETIRED_SCRIPTS = (
    "splunk-digest.py",
    "splunk-error-digest.py",
    "splunk-security-digest.py",
    "splunk-wired-trajectory.py",
)


@pytest.mark.parametrize(
    ("cron_store", "preserved"),
    [
        pytest.param(None, set(RETIRED_SCRIPTS), id="cron-store-not-read"),
        pytest.param(
            {
                "content": base64.b64encode(
                    b"Name: saved digest\nCommand: splunk-error-digest.py\n"
                ).decode()
            },
            {"splunk-error-digest.py"},
            id="cron-store-still-references-script",
        ),
    ],
)
def test_managed_retired_scripts_are_removed_only_after_cron_store_confirms(
    cron_store: dict | None, preserved: set[str]
) -> None:
    tasks = yaml.safe_load(TASKS_PATH.read_text())
    task = next(
        entry
        for entry in tasks
        if entry.get("ansible.builtin.file", {}).get("state") == "absent"
        and set(RETIRED_SCRIPTS).issubset(entry.get("loop", []))
    )
    facts = {}
    if cron_store is not None:
        facts["hermes_agent_cron_store"] = cron_store

    environment = Environment(undefined=StrictUndefined)
    environment.filters["b64decode"] = lambda value: base64.b64decode(value).decode()
    conditions = task.get("when", [])
    if isinstance(conditions, str):
        conditions = [conditions]
    should_remove = {
        item
        for item in task["loop"]
        if all(environment.compile_expression(condition)(item=item, **facts)
               for condition in conditions)
    }

    expected_remove = {"zammad-auto-close.py"} | (set(RETIRED_SCRIPTS) - preserved)
    assert should_remove == expected_remove
