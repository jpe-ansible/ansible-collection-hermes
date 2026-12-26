"""Only an agent with curtain_tools installs the drawing plugin and offers its toolset in Slack."""

from __future__ import annotations

import pytest

from _role_files import role_defaults
from test_a2a_config import ROLE_ROOT
from test_slack_scheduling import _evaluate

DEFAULTS = role_defaults(ROLE_ROOT)


@pytest.mark.parametrize(("identity", "offered"), [("jarvis", True), ("hermes", False)])
def test_only_jarvis_gets_the_curtain_tool(identity: str, offered: bool) -> None:
    context = {
        "hermes_agent_capabilities": DEFAULTS["hermes_agent_capabilities_by_identity"][identity],
        "hermes_agent_plugins_core": [],
        "hermes_agent_plugins_curtain": DEFAULTS["hermes_agent_plugins_curtain"],
        "hermes_agent_plugins_langfuse": [],
        "hermes_agent_langfuse_enabled": False,
        "hermes_agent_api_server_toolsets": [],
        "hermes_agent_a2a_peers": [],
        "hermes_agent_slack_scheduling_toolsets": [],
    }
    plugins = _evaluate(DEFAULTS["hermes_agent_plugins"], context)
    assert ("curtain-tools" in [plugin["name"] for plugin in plugins]) is offered
    assert ("curtain-tools" in _evaluate(DEFAULTS["hermes_agent_slack_toolsets"], context)) is offered
