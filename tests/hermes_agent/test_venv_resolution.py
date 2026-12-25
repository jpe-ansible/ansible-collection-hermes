"""A run scoped away from the runtime install still names the venv upstream selected, not a guessed path."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


def _tasks(name: str) -> list[dict]:
    return yaml.safe_load((ROLE_ROOT / "tasks" / name).read_text())


def test_resolver_asks_the_pm_resolver_only_when_the_install_did_not_publish_the_venv() -> None:
    probe, publish = _tasks("resolve_venv.yml")
    command = probe["ansible.builtin.command"]
    assert "selected_venv" in command["argv"][2]
    assert command["chdir"] == "{{ hermes_agent_install_dir }}"
    assert probe["environment"]["HERMES_HOME"] == "{{ hermes_agent_hermes_home }}"
    assert probe["when"] == "hermes_runtime_venv is not defined"
    assert probe["check_mode"] is False
    assert publish["ansible.builtin.set_fact"]["hermes_agent_resolved_venv_path"] == "{{ hermes_agent_resolved_venv.stdout_lines | last }}"
    assert "hermes_agent_resolved_venv.rc == 0" in publish["when"]


def test_resolver_runs_in_each_venv_component_before_the_delivery_probe_ends_the_host() -> None:
    main = _tasks("main.yml")
    resolver_index = next(
        i for i, task in enumerate(main)
        if task.get("ansible.builtin.import_tasks") == "resolve_venv.yml"
    )
    probe_index = next(
        i for i, task in enumerate(main) if task.get("name") == "Probe cron delivery routing and end the host"
    )
    expected_tags = {
        "hermes_patches", "hermes_profiles_env", "hermes_crons", "hermes_delivery_probe", "hermes_units_gateways",
    }
    assert set(main[resolver_index]["tags"]) == expected_tags
    assert all(set(task["tags"]) == expected_tags for task in _tasks("resolve_venv.yml"))
    assert resolver_index < probe_index


def test_a_run_by_tag_hands_the_resolved_venv_to_the_plugin_install(tmp_path: Path) -> None:
    install = next(t for t in _tasks("main.yml") if t.get("ansible.builtin.import_tasks") == "install_plugins.yml")
    (tmp_path / "pm").mkdir()
    (tmp_path / "pm" / "environments.py").write_text("def selected_venv(root):\n    return '/srv/selected-venv'\n")
    play = [{
        "hosts": "localhost", "gather_facts": False,
        "vars": {"ansible_become": False, "hermes_agent_install_dir": str(tmp_path), "hermes_agent_hermes_home": "/srv/h"},
        "tasks": [
            {"ansible.builtin.import_tasks": str(ROLE_ROOT / "tasks" / "resolve_venv.yml")},
            {"ansible.builtin.assert": {"that": "hermes_runtime_venv == '/srv/selected-venv'"},
             "vars": install["vars"], "tags": install["tags"]},
        ],
    }]
    (tmp_path / "play.yml").write_text(yaml.safe_dump(play))
    result = subprocess.run(
        ["ansible-playbook", "-i", "localhost,", "-c", "local", str(tmp_path / "play.yml"),
         "--tags", "hermes_profiles_env"],
        capture_output=True, text=True, timeout=120, check=False,
        env={**os.environ, "ANSIBLE_LOCAL_TEMP": str(tmp_path / "ansible-local")},
    )
    assert result.returncode == 0 and "ok=3" in result.stdout, result.stdout + result.stderr
