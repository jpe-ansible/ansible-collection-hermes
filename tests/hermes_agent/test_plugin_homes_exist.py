"""The plugin install stops before it creates the home of a profile that does not exist yet."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

TASKS = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent" / "tasks" / "install_plugins.yml"


@pytest.mark.parametrize(("home", "returncode"), [("present", 0), ("linked", 0), ("absent", 2)])
def test_plugin_install_requires_the_home(tmp_path: Path, home: str, returncode: int) -> None:
    (tmp_path / "present").mkdir()
    (tmp_path / "linked").symlink_to(tmp_path / "present")
    play = [{
        "hosts": "localhost", "gather_facts": False,
        "vars": {"hermes_agent_plugin_homes_selected": [str(tmp_path / home)]},
        "tasks": yaml.safe_load(TASKS.read_text())[:1],
    }]
    (tmp_path / "play.yml").write_text(yaml.safe_dump(play))
    result = subprocess.run(
        ["ansible-playbook", "-i", "localhost,", "-c", "local", str(tmp_path / "play.yml")],
        capture_output=True, text=True, timeout=120, check=False,
        env={**os.environ, "ANSIBLE_LOCAL_TEMP": str(tmp_path / "ansible-local")},
    )
    assert result.returncode == returncode, result.stdout + result.stderr
