"""hermes-env-profile.j2 blanks every credential a profile is not granted."""

from __future__ import annotations

from test_profile_contract import _RENDER_CONTEXT, ROLE_ROOT, _jinja_env, _profiles


def test_profile_env_template_blanks_every_ungranted_credential() -> None:
    env = _jinja_env()
    src = (ROLE_ROOT / "templates" / "hermes-env-profile.j2").read_text()
    context = dict(_RENDER_CONTEXT)
    context.update(
        hermes_agent_model_api_key="MODELKEY",
        hermes_agent_id="pepper",
        hermes_agent_grafana_cloud_url="https://grafana.example.test",
        hermes_agent_grafana_cloud_token="GRAFANA-FIXTURE-TOKEN",
        hermes_agent_slack_bot_token="xoxb-x",
        hermes_agent_slack_app_token="xapp-x",
        hermes_agent_slack_allowed_users="U1",
        hermes_agent_slack_home_channel="C1",
        hermes_agent_slack_home_channel_name="home",
        hermes_agent_splunk_mcp_token="SPLUNKTOK",
        hermes_agent_splunk_mcp_url="https://mcp.example.test/splunk",
        hermes_agent_splunk_access=True,
        hermes_agent_vikunja_api_token="VIKTOKEN",
        hermes_agent_zammad_url="https://zammad.example.com",
        hermes_agent_zammad_api_token="ZAMTOK",
        hermes_agent_wiki_enabled=True,
        hermes_agent_wiki_path="/var/lib/hermes/wiki",
        hermes_agent_github_read_token="READTOK",
        hermes_agent_homeassistant_enabled=True,
        hermes_agent_homeassistant_token="HATOK",
        hermes_agent_homeassistant_url="https://ha.example.com",
        hermes_agent_homeassistant_home_channel="",
        hermes_agent_homeassistant_entity_denylist="",
    )
    always_blank = ("CONTEXT7_API_KEY", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN")
    section_keys = {
        "splunk": ("SPLUNK_MCP_URL", "SPLUNK_MCP_TOKEN"),
        "vikunja": ("VIKUNJA_API_TOKEN",),
        "zammad": ("ZAMMAD_URL", "ZAMMAD_API_TOKEN"),
        "github": ("GH_PAT_WRITE_PROJECT_ISSUES",),
        "homeassistant": ("HASS_TOKEN", "HASS_URL"),
        "grafana_cloud": ("GRAFANA_CLOUD_URL", "GRAFANA_CLOUD_TOKEN"),
    }

    template = env.from_string(src)
    for splunk_access in (True, False):
        for profile in _profiles():
            profile_context = dict(context, hermes_agent_splunk_access=splunk_access)
            profile_context["bao_apps_secrets"] = {
                f"hermes_{profile['name'].replace('-', '_')}_llm_router_key": "MODELKEY",
                **(
                    {"hermes_homelab_check_splunk_search_token": "HOMELAB-CHECK-SPLUNK-TOKEN"}
                    if profile["name"] == "homelab-check"
                    else {}
                ),
            }
            rendered = template.render(hermes_agent_profile=profile, **profile_context)
            values = dict(
                line.split("=", 1) for line in rendered.splitlines() if "=" in line and not line.startswith("#")
            )

            assert values["HERMES_AGENT_MODEL_API_KEY"] == "MODELKEY"
            assert not any(key.startswith("HERMES_LANGFUSE_") for key in values)
            readonly = "1" if profile["name"] in context["hermes_agent_guardrails_github_readonly_profiles"] else ""
            assert values["DRYVIST_GUARDRAILS_GITHUB_READONLY"] == readonly, (
                f"{profile['name']}: the GitHub read-only guard is set only for listed profiles"
            )
            for key in always_blank:
                assert values[key] == "", f"{profile['name']}: {key} must always be blank"
            for section, keys in section_keys.items():
                if section == "splunk" and profile["name"] == "homelab-check":
                    assert values["SPLUNK_MCP_URL"] == "https://mcp.example.test/splunk"
                    assert values["SPLUNK_MCP_TOKEN"] == "HOMELAB-CHECK-SPLUNK-TOKEN"
                    assert values["SPLUNK_MCP_TOKEN"] != context["hermes_agent_splunk_mcp_token"]
                    continue
                if section == "splunk" and not splunk_access:
                    assert all(key not in values for key in keys), profile["name"]
                    continue
                granted = section in profile.get("env", [])
                for key in keys:
                    if granted:
                        assert values[key] != "", f"{profile['name']}: {key} should be set ({section} granted)"
                    else:
                        assert values[key] == "", f"{profile['name']}: {key} must be blank ({section} not granted)"
                if section == "splunk":
                    assert values["SPLUNK_MCP_URL"] == (
                        context["hermes_agent_splunk_mcp_url"] if granted else ""
                    )
                    assert values["SPLUNK_MCP_TOKEN"] == (
                        context["hermes_agent_splunk_mcp_token"] if granted else ""
                    )
        # WIKI_PATH is not a credential and carries no 'env' grant — every
        # profile gets it whenever wiki is enabled, same as the default
        # profile's hermes-env.j2. Without this, a profile that DOES get the
        # research/llm-wiki skill (tasks/profiles.yml) would have the skill on
        # disk but no path for it to read.
        assert values["WIKI_PATH"] == "/var/lib/hermes/wiki", (
            f"{profile['name']}: WIKI_PATH must be set whenever hermes_agent_wiki_enabled is true"
        )
        expected_github_token = "READTOK" if "github" in profile.get("env", []) else ""
        assert values["GH_PAT_WRITE_PROJECT_ISSUES"] == expected_github_token, (
            f"{profile['name']}: only the read-only GitHub token may reach a github-granted profile"
        )

    non_pepper = dict(context, hermes_agent_id="hermes", bao_apps_secrets={})
    admin_profile = next(profile for profile in _profiles() if profile["name"] == "homelab-admin")
    rendered = template.render(hermes_agent_profile=admin_profile, **non_pepper)
    values = dict(
        line.split("=", 1) for line in rendered.splitlines() if "=" in line and not line.startswith("#")
    )
    assert values["GRAFANA_CLOUD_URL"] == ""
    assert values["GRAFANA_CLOUD_TOKEN"] == ""


def test_no_comment_sticks_to_a_value() -> None:
    env = _jinja_env()
    env.trim_blocks = True  # Ansible's setting: it eats the line break after a block tag.
    template = env.get_template("hermes-env-profile.j2")
    for profile in _profiles():
        rendered = template.render(**{**_RENDER_CONTEXT, "hermes_agent_profile": profile})
        stuck = [line.split("=", 1)[0] for line in rendered.splitlines() if "# " in line and not line.startswith("#")]
        assert stuck == [], profile["name"]
