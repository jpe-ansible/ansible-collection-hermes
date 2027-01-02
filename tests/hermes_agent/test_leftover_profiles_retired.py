"""An identity that runs no profiles moves leftover profile directories out of Hermes's scan path."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path

import pytest
import yaml

from _role_files import role_defaults

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
MAIN = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
TASKS = yaml.safe_load((ROLE / "tasks/skills_and_profiles.yml").read_text())
DEFAULTS = role_defaults(ROLE)


def _task(tasks: list, name: str) -> dict:
    return next(task for task in tasks if task.get("name") == name)


def test_only_the_profile_guard_turns_retirement_on():
    assert DEFAULTS["hermes_agent_profiles_forced_off"] is False
    guard = _task(MAIN, "Keep operational profiles off the private identity")
    assert guard["ansible.builtin.set_fact"] == {"hermes_agent_profiles": [], "hermes_agent_profiles_forced_off": True}
    # The feature-gate filter may also empty the list, but must never retire a profile.
    gate = _task(MAIN, "Keep feature-gated profiles off until their gate is on")
    assert "hermes_agent_profiles_forced_off" not in gate["ansible.builtin.set_fact"]


def test_leftover_profiles_move_and_are_never_deleted():
    names = [task.get("name") for task in TASKS]
    loop_at = names.index("Reconcile named Hermes operating profiles")
    find_at = names.index("Find profile directories to retire")
    move_at = names.index("Move leftover profile directories out of the profile scan")
    assert loop_at < find_at < move_at
    move = TASKS[move_at]
    argv = move["ansible.builtin.command"]["argv"]
    assert argv[:3] == ["mv", "--no-target-directory", "{{ item.path }}"]
    assert argv[3].startswith("{{ hermes_agent_retired_profiles_dir }}/{{ item.path | basename }}-")
    assert "now(utc=true" in argv[3]
    assert move["ansible.builtin.command"]["removes"] == "{{ item.path }}"
    assert DEFAULTS["hermes_agent_retired_profiles_dir"] == "{{ hermes_agent_hermes_home }}/retired-profiles"
    assert not any(
        (task.get("ansible.builtin.file") or {}).get("state") == "absent"
        and "profiles" in str((task.get("ansible.builtin.file") or {}).get("path", ""))
        for task in TASKS
    )


@pytest.mark.parametrize(
    ("forced_off", "retired", "moved"),
    [
        (False, ["old", "kept"], {"old"}),
        (False, ["kept"], set()),
        (False, [], set()),
        (True, [], {"old", "kept", "other"}),
    ],
)
def test_only_undeclared_retired_profiles_move(tmp_path, forced_off, retired, moved):
    for name in ("old", "kept", "other"):
        (tmp_path / "profiles" / name).mkdir(parents=True)
    names = [task.get("name") for task in TASKS]
    tasks = copy.deepcopy(TASKS[names.index("Find profile directories to retire"):])
    for key in ("owner", "group"):  # only root may set them
        del _task(tasks, "Ensure the retired profiles directory exists")["ansible.builtin.file"][key]
    play = {
        "hosts": "localhost",
        "gather_facts": False,
        "vars": {
            "hermes_agent_hermes_home": str(tmp_path),
            "hermes_agent_retired_profiles_dir": str(tmp_path / "retired-profiles"),
            "hermes_agent_profiles": [] if forced_off else [{"name": "kept"}, {"name": "other"}],
            "hermes_agent_profiles_forced_off": forced_off,
            # A run limited to one profile must not retire the declared profiles it leaves out.
            "hermes_agent_profile_select": ["other"],
            "hermes_agent_retired_profile_names": retired,
        },
        "tasks": tasks,
    }
    playbook = tmp_path / "play.json"
    playbook.write_text(json.dumps([play]))
    run = subprocess.run(
        ["ansible-playbook", "-i", "localhost,", "-c", "local", str(playbook)],
        capture_output=True, text=True, check=False,
    )
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-2000:]
    assert {path.name for path in (tmp_path / "profiles").iterdir()} == {"old", "kept", "other"} - moved
    assert {path.name.rsplit("-", 1)[0] for path in (tmp_path / "retired-profiles").glob("*")} == moved
