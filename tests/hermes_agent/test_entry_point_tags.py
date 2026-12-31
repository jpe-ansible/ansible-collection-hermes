"""The Hermes entry-tag wiring is static and covers every task file once."""

from __future__ import annotations

import yaml

from _role_files import _task_items, include_file
from _collection_files import role_dir
ROLE = role_dir("hermes_agent")
TASKS = ROLE / "tasks"
COMPONENT_TAGS = {
    "hermes_runtime_install",
    "hermes_delivery_probe",
    "hermes_content_scripts",
    "hermes_patches",
    "hermes_profiles_env",
    "hermes_crons",
    "hermes_units_gateways",
    "hermes_agent_logging",
    "hermes_cron_doctor",
    "hermes_soul_drill",
}
PROBE_TAG = "hermes_delivery_probe"
EGRESS_FILES = {"egress.yml", "egress_domains.yml", "egress_host.yml"}


def _as_tag_list(task: dict) -> list[str]:
    tags = task.get("tags", [])
    return [tags] if isinstance(tags, str) else list(tags or [])


def _entry_calls(filename: str) -> list[tuple[dict, str]]:
    tasks = yaml.safe_load((TASKS / filename).read_text()) or []
    calls = []
    for task in _task_items(tasks):
        for key in ("ansible.builtin.import_tasks", "ansible.builtin.include_tasks"):
            target = include_file(task, key)
            if isinstance(target, str) and target.endswith(".yml"):
                calls.append((task, target))
    return calls


def test_main_task_files_have_static_tags_and_one_owner_tag_each() -> None:
    main = yaml.safe_load((TASKS / "main.yml").read_text()) or []
    direct_calls = [
        (task, target)
        for task in _task_items(main)
        for key in ("ansible.builtin.import_tasks", "ansible.builtin.include_tasks")
        if isinstance((target := include_file(task, key)), str) and target.endswith(".yml")
    ]

    assert direct_calls
    owner_tags: dict[str, set[str]] = {}
    for task, target in direct_calls:
        tags = set(_as_tag_list(task))
        # Tags are literal: a variable-rendered tag cannot gate a static
        # import (ansible resolves it before role defaults exist).
        assert not any("{{" in tag for tag in tags), task["name"]
        component = tags & COMPONENT_TAGS
        if target == "pepper_profiles.yml":
            # Identity guard: unconditional, guarded in-line by the pepper
            # identity condition instead of by a component tag.
            assert tags == {"always"}
            continue
        assert component, f"{target} carries no component tag"
        assert component <= COMPONENT_TAGS
        owner_tags.setdefault(target, set()).update(component)
    # One entry point per file — a file is reached through a single call site
    # in main.yml, whatever list of components consumes it.
    call_sites = [call_site[1] for call_site in direct_calls]
    assert len(call_sites) == len(set(call_sites))

    # prompt_catalog feeds the cron fleet, the content scripts, and the
    # public-gateway webhook config consumed under the units component.
    assert owner_tags["prompt_catalog.yml"] == {
        "hermes_content_scripts",
        "hermes_crons",
        "hermes_units_gateways",
    }
    # The content bundle serves the plugins, the profiles and the public gateway.
    assert owner_tags["bundle_build.yml"] == {"hermes_patches", "hermes_profiles_env", "hermes_units_gateways"}
    # The probe stays scoped to its own read-only component.
    assert owner_tags["delivery_probe.yml"] == {PROBE_TAG}
    assert owner_tags["syslog_route.yml"] == {
        "hermes_agent_logging",
        "hermes_units_gateways",
    }
    for task in _task_items(main):
        if any(
            include_file(task, key) == "delivery_probe.yml"
            for key in ("ansible.builtin.import_tasks", "ansible.builtin.include_tasks")
        ) or task.get("ansible.builtin.meta"):
            assert set(_as_tag_list(task)) == {PROBE_TAG}

    reachable: set[str] = set()
    pending = [call_site[1] for call_site in direct_calls]
    while pending:
        filename = pending.pop()
        if filename in reachable:
            continue
        reachable.add(filename)
        owner = owner_tags.get(filename)
        for task, target in _entry_calls(filename):
            pending.append(target)
            tags = set(_as_tag_list(task))
            assert not any("{{" in tag for tag in tags), task["name"]
            if owner is not None:
                # Sub-includes stay inside their file's owner component.
                assert tags & COMPONENT_TAGS <= owner, (filename, target)

    every_file = {p.name for p in TASKS.glob("*.yml")} - {"main.yml"}
    assert reachable == every_file - EGRESS_FILES
