from __future__ import annotations

import re
from conftest import ROLE_ROOT, _task, role_defaults


def test_prompt_catalog_build_refuses_a_stale_copy() -> None:
    build_task = _task("Build the v1 prompt catalog on the controller")
    stale = re.search(r"search\('([^']+)'\)", build_task["failed_when"])[1]
    assert "--refresh" in build_task["ansible.builtin.command"]["cmd"]
    for warning in (
        "HTTP error 403; using cached version",
        "warning: could not update local clone of Git repository; continuing with the most recent version",
    ):
        assert re.search(stale, warning)


def test_kanban_lifecycle_addendum_file_is_selected_by_profile_data() -> None:
    profiles = {
        profile["name"]: profile
        for profile in role_defaults(ROLE_ROOT)["hermes_agent_profiles"]
    }
    assert profiles["orchestrator"]["soul_addendum_bundle_extra_file"] == "kanban-lifecycle.md"
    assert all(
        "soul_addendum_bundle_extra_file" not in profile
        for name, profile in profiles.items()
        if name != "orchestrator"
    )
