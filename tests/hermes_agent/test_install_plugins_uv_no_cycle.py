"""Plugin installs never pass the runtime uv path back from the agent uv path."""
from pathlib import Path

import yaml

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


def test_install_plugins_sets_no_runtime_uv_override() -> None:
    """hermes_agent_uv_bin defaults to hermes_runtime_uv_bin, so an override back would loop."""
    tasks = yaml.safe_load((ROLE / "tasks" / "install_plugins.yml").read_text())
    for task in tasks:
        assert "hermes_runtime_uv_bin" not in (task.get("vars") or {}), task.get("name")
