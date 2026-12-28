"""Roster-owned MCP routes use the roster owner's gateway key."""

from __future__ import annotations

import yaml
from jinja2 import Environment

from test_profile_contract import ROLE_ROOT, _RENDER_CONTEXT, _defaults, _jinja_env

ROSTER = {"splunk": "example-agent", "cribl": "example-agent"}
GATEWAY_KEY_FIELD = "example_agent_agentgateway_key"
GATEWAY_KEY = "example-agent-gateway-key"
SPLUNK_FALLBACK = "example-splunk-token"


def _gateway_key_field(identity: str) -> str:
    defaults = yaml.safe_load((ROLE_ROOT / "defaults" / "main" / "165-owned-mcp.yml").read_text())
    return Environment().from_string(defaults["hermes_agent_gateway_key_field"]).render(
        hermes_agent_id=identity,
        ai_agent_gateway_key_fields={"example-agent": GATEWAY_KEY_FIELD},
    )


def _owned_slugs(
    identity: str, roster: dict[str, str] | None = None
) -> list[str]:
    roster = ROSTER if roster is None else roster
    defaults = yaml.safe_load((ROLE_ROOT / "defaults" / "main" / "165-owned-mcp.yml").read_text())
    env = Environment()
    env.filters["dict2items"] = lambda values: [
        {"key": key, "value": value} for key, value in values.items()
    ]
    rendered = env.from_string(defaults["hermes_agent_owned_mcp_slugs"]).render(
        ai_agent_owner=roster,
        hermes_agent_id=identity,
    )
    return yaml.safe_load(rendered)


def _splunk_access(identity: str, owner_map: dict[str, str]) -> bool:
    raw = _defaults()["hermes_agent_splunk_access"]
    env = Environment()
    env.filters["bool"] = bool
    rendered = env.from_string(raw).render(
        ai_agent_owner=owner_map,
        hermes_agent_id=identity,
        hermes_agent_is_isolated=False,
    )
    return yaml.safe_load(rendered)


def _render_setting(raw: str, **context: object) -> str:
    env = Environment()
    env.filters["bool"] = bool
    env.globals["lookup"] = lambda plugin, name: (
        "example.com" if name == "PROXMOX_SUBDOMAIN" else SPLUNK_FALLBACK
    )

    def undefined(message: str) -> None:
        raise ValueError(message)

    env.globals["undef"] = undefined
    return env.from_string(raw).render(**context)


def _splunk_url(identity: str, owner_map: dict[str, str]) -> str:
    access = _splunk_access(identity, owner_map)
    return _render_setting(
        _defaults()["hermes_agent_splunk_mcp_url"],
        hermes_agent_splunk_access=access,
    )


def _config_context(
    identity: str, owner_map: dict[str, str] | None = None
) -> dict:
    owner_map = ROSTER if owner_map is None else owner_map
    context = dict(_defaults())
    context.update(_RENDER_CONTEXT)
    context["hermes_agent_notion_mcp_enabled"] = False
    context["hermes_agent_homeassistant_mcp_enabled"] = False
    context["hermes_agent_bambuddy_mcp_enabled"] = False
    access = _splunk_access(identity, owner_map)
    context.update(
        hermes_agent_id=identity,
        hermes_agent_context_limits={},
        hermes_agent_a2a_peers=[],
        hermes_agent_splunk_access=access,
        hermes_agent_splunk_mcp_url=_splunk_url(identity, owner_map),
        hermes_agent_owned_mcp_slugs=_owned_slugs(identity, owner_map),
        hermes_agent_gateway_key_field=_gateway_key_field(identity),
    )
    return context


def _mcp_servers(rendered: str) -> dict:
    section = rendered.split("mcp_servers:\n", 1)[1].split("\ntimezone:", 1)[0]
    servers = yaml.safe_load("mcp_servers:\n" + section)["mcp_servers"]
    for server in servers.values():
        assert server["lazy"] is False
        assert server["connect_timeout"] == 20
    return servers


def test_slack_bot_gets_only_member_channels_history_and_replies() -> None:
    template = _jinja_env().get_template("config.yaml.j2")
    context = _config_context("example-agent")
    context.update(hermes_agent_slack_bot_token="", hermes_agent_proxy_only=False)
    assert "slack" not in _mcp_servers(template.render(**context))

    context["hermes_agent_slack_bot_token"] = "fixture-bot-token"
    rendered = template.render(**context)
    assert "fixture-bot-token" not in rendered
    server = _mcp_servers(rendered)["slack"]
    tools = ["channels_me", "conversations_history", "conversations_replies"]
    assert server["command"] == "/usr/local/bin/slack-mcp-server"
    assert server["args"] == ["--transport", "stdio", "--no-cache"]
    assert server["env"] == {
        "SLACK_MCP_XOXB_TOKEN": "${SLACK_BOT_TOKEN}",
        "SLACK_MCP_ENABLED_TOOLS": ",".join(tools),
    }
    assert server["tools"] == {"include": tools, "resources": False, "prompts": False}


def test_notion_mcp_is_presence_gated_and_read_only() -> None:
    env = _jinja_env()
    context = _config_context("example-agent")
    context.update(
        hermes_agent_notion_mcp_enabled=True,
        hermes_agent_notion_mcp_version="2.6.2",
        hermes_agent_notion_mcp_command="/usr/local/bin/notion-mcp-server",
        hermes_agent_notion_mcp_tools=[
            "API-post-search",
            "API-retrieve-a-page",
            "API-retrieve-page-markdown",
            "API-get-block-children",
            "API-retrieve-a-database",
            "API-retrieve-a-data-source",
            "API-query-data-source",
            "API-retrieve-a-page-property",
        ],
    )

    servers = _mcp_servers(env.get_template("config.yaml.j2").render(**context))
    server = servers["notion"]
    assert server["command"] == "/usr/local/bin/notion-mcp-server"
    assert server["args"] == []
    assert server["env"] == {"NOTION_TOKEN": "${NOTION_TOKEN}"}
    assert server["tools"]["include"] == context["hermes_agent_notion_mcp_tools"]
    assert not any(
        forbidden in name.lower()
        for name in server["tools"]["include"]
        for forbidden in ("create", "update", "patch", "delete", "comment")
    )

    context["hermes_agent_notion_mcp_enabled"] = False
    servers = _mcp_servers(env.get_template("config.yaml.j2").render(**context))
    assert "notion" not in servers


def test_homeassistant_mcp_needs_url_and_token_and_keeps_them_out_of_the_config() -> None:
    env = _jinja_env()
    defaults = _defaults()

    def enabled(leaf: dict[str, str]) -> bool:
        values = {
            name: env.from_string(defaults[name]).render(hermes_agent_bao=leaf)
            for name in ("hermes_agent_homeassistant_mcp_url", "hermes_agent_homeassistant_mcp_token")
        }
        return env.from_string(defaults["hermes_agent_homeassistant_mcp_enabled"]).render(**values) == "True"

    leaf = {
        "HOMEASSISTANT_MCP_RW_URL": "https://ha.example.test/api/mcp/assist",
        "HOMEASSISTANT_MCP_RW_API_TOKEN": "fixture",
    }
    assert enabled(leaf)
    assert not any(enabled({name: leaf[name]}) for name in leaf)

    context = _config_context("example-agent")
    template = env.get_template("config.yaml.j2")
    assert "smart_home" not in _mcp_servers(template.render(**context))
    context["hermes_agent_homeassistant_mcp_enabled"] = True
    servers = _mcp_servers(template.render(**context))
    assert not servers.keys() & set(defaults["hermes_agent_disabled_toolsets"])
    server = servers["smart_home"]
    assert server["url"] == "${HOMEASSISTANT_MCP_URL}"
    assert server["headers"] == {"Authorization": "Bearer ${HOMEASSISTANT_MCP_TOKEN}"}


def test_notion_token_uses_the_agent_secret_grammar_field() -> None:
    rendered = _jinja_env().from_string(_defaults()["hermes_agent_notion_token"]).render(
        hermes_agent_env_prefix="EXAMPLE_AGENT",
        hermes_agent_bao={
            "NOTION_EXAMPLE_AGENT_RO_API_TOKEN": "tok",
            "NOTION_TOKEN": "wrong",
        },
    )

    assert rendered == "tok"


def test_owned_splunk_route_uses_the_roster_agents_key() -> None:
    env = _jinja_env()
    owner = _config_context("example-agent")
    rendered = env.get_template("config.yaml.j2").render(**owner)
    servers = _mcp_servers(rendered)
    server = servers["splunk"]

    assert server["url"] == "${SPLUNK_MCP_URL}"
    assert server["headers"] == {
        "Authorization": "Bearer ${SPLUNK_MCP_TOKEN}",
        "X-Agent-Key": "${HERMES_AGENT_GATEWAY_KEY}",
    }
    assert "cribl" not in servers
    assert GATEWAY_KEY not in rendered

    profile = {
        "name": "splunk-admin",
        "description": "fixture",
        "mcp": ["splunk", "cribl"],
        "env": ["splunk"],
    }
    profile_context = _config_context("example-agent")
    profile_context["hermes_agent_profile"] = profile
    profile_servers = yaml.safe_load(
        env.get_template("config-profile.yaml.j2").render(**profile_context)
    )["mcp_servers"]
    profile_server = profile_servers["splunk"]
    assert profile_server["headers"]["X-Agent-Key"] == "${HERMES_AGENT_GATEWAY_KEY}"
    assert "cribl" not in profile_servers

    profile_context["hermes_agent_profile"] = {
        "name": "github-maint", "description": "fixture", "mcp": ["docs"], "env": []
    }
    ungranted_servers = yaml.safe_load(
        env.get_template("config-profile.yaml.j2").render(**profile_context)
    )["mcp_servers"]
    assert "splunk" not in ungranted_servers


def test_notion_mcp_server_is_installed_at_its_pin_before_launch() -> None:
    tasks = yaml.safe_load((ROLE_ROOT / "tasks/script_deploys.yml").read_text())
    install = next(task for task in tasks if task.get("name") == "Install the Notion MCP server, pinned")
    defaults = yaml.safe_load((ROLE_ROOT / "defaults/main/169-notion.yml").read_text())

    assert install["community.general.npm"] == {
        "name": "@notionhq/notion-mcp-server",
        "version": "{{ hermes_agent_notion_mcp_version }}",
        "global": True,
    }
    assert install["when"] == "hermes_agent_notion_mcp_enabled | bool"
    assert install["environment"] == "{{ hermes_agent_guest_environment }}"
    assert defaults["hermes_agent_notion_mcp_command"] == "/usr/local/bin/notion-mcp-server"


def test_notion_mcp_server_gets_the_guest_proxy_on_a_proxy_only_guest() -> None:
    env = _jinja_env()
    context = _config_context("example-agent")
    proxy = {"HTTPS_PROXY": "http://proxy.example.test:3128", "NO_PROXY": "localhost"}
    context.update(
        hermes_agent_notion_mcp_enabled=True,
        hermes_agent_notion_mcp_version="2.6.2",
        hermes_agent_notion_mcp_command="/usr/local/bin/notion-mcp-server",
        hermes_agent_notion_mcp_tools=["API-post-search"],
        hermes_agent_proxy_only=True,
        hermes_agent_proxy_environment=proxy,
    )

    server = _mcp_servers(env.get_template("config.yaml.j2").render(**context))["notion"]
    assert server["env"] == {"NOTION_TOKEN": "${NOTION_TOKEN}", **proxy}
