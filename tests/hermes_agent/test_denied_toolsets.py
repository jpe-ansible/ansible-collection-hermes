"""An agent's denied toolsets reach the global deny floor of its configuration."""

from __future__ import annotations

import pytest
import yaml

from _role_files import role_defaults
from test_a2a_config import ROLE_ROOT, _environment

DEFAULTS = role_defaults(ROLE_ROOT)
DENIABLE = {"terminal", "code_execution", "file"}
LINE = next(
    line.strip()
    for line in (ROLE_ROOT / "templates/config.yaml.j2").read_text().splitlines()
    if line.strip().startswith("disabled_toolsets:")
)


@pytest.mark.parametrize(("identity", "denied"), [("jarvis", DENIABLE), ("hermes", set())])
def test_only_jarvis_loses_the_shell_code_and_file_toolsets(identity: str, denied: set[str]) -> None:
    rendered = _environment().from_string(LINE).render(
        hermes_agent_capabilities=DEFAULTS["hermes_agent_capabilities_by_identity"][identity],
        hermes_agent_disabled_toolsets=[],
        _disabled_web_toolsets=[],
        _pepper=False,
    )
    assert DENIABLE & set(yaml.safe_load(rendered)["disabled_toolsets"]) == denied
