"""Notion egress follows the declared read-only leaf, and the Notion MCP server has its Node.js runtime."""

import yaml

from _collection_files import role_dir
ROLE = role_dir("hermes_agent")


def test_node_runtime_is_installed_when_the_notion_mcp_server_is_enabled():
    install = next(
        entry for entry in yaml.safe_load((ROLE / "tasks/script_deploys.yml").read_text())
        if entry.get("ansible.builtin.apt", {}).get("name") == ["nodejs", "npm"]
    )
    assert "hermes_agent_notion_mcp_enabled | bool" in install["when"]
