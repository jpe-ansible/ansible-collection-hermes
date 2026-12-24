"""Slack bot-message and profile free-response contracts."""

from __future__ import annotations

import yaml
from ansible.plugins.filter.core import FilterModule
from jinja2 import Environment, StrictUndefined

from _pepper_identity_shared import _secret_path_filter
from _role_files import role_defaults
from test_a2a_config import ROLE_ROOT, _gateway_fragment, _slack_fragment
from test_profile_slack_routes import BASE


def _allow_bots(
    identity: str,
    roster: dict | None = None,
    environment_vars: dict[str, str] | None = None,
) -> str:
    defaults = role_defaults(ROLE_ROOT)
    environment = Environment()
    environment.filters["dryvist.homelab.secret_path"] = _secret_path_filter()
    environment.globals["lookup"] = lambda kind, name: (environment_vars or {}).get(name, "")
    return environment.from_string(defaults["hermes_agent_slack_allow_bots"]).render(
        ai_agents=roster or {},
        hermes_agent_bao={},
        hermes_agent_id=identity,
        hermes_agent_env_prefix=identity.upper().replace("-", "_"),
        hermes_agent_slack_allow_bots_defaults=defaults[
            "hermes_agent_slack_allow_bots_defaults"
        ],
    ).strip()


def _render_slack(allow_bots: str) -> dict:
    rendered = _slack_fragment(
        _slack_on=True,
        hermes_agent_slack_allow_bots=allow_bots,
        hermes_agent_slack_rich_blocks=False,
        hermes_agent_slack_reaction_triggers=False,
        hermes_agent_slack_reply_in_thread=True,
    )
    return yaml.safe_load(rendered)["platforms"]["slack"]


def test_allow_bots_defaults_to_none_and_renders_under_slack_extra() -> None:
    value = _allow_bots("other-agent")
    assert value == "none"
    assert _render_slack(value)["extra"]["allow_bots"] == "none"


def test_hermes_donna_and_jarvis_render_allow_bots_all() -> None:
    for identity in ("hermes", "donna", "jarvis"):
        value = _allow_bots(identity)
        assert value == "all"
        assert _render_slack(value)["extra"]["allow_bots"] == "all"


def test_pepper_hears_a_bot_only_when_tagged_even_in_mention_free_channels() -> None:
    value = _allow_bots("pepper")
    assert value == "mentions"
    assert _render_slack(value)["extra"]["allow_bots"] == "mentions"


def test_pepper_shared_channel_prompt_lands_on_the_discovered_channel_id() -> None:
    defaults = role_defaults(ROLE_ROOT)

    def overrides(identity: str) -> str:
        return Environment().from_string(defaults["hermes_agent_slack_channel_overrides"]).render(
            hermes_agent_id=identity,
            hermes_agent_slack_list_ids=[],
            hermes_agent_slack_list_prompt="",
            hermes_agent_slack_channel_prompts_defaults=defaults[
                "hermes_agent_slack_channel_prompts_defaults"
            ],
            hermes_agent_slack_workspace_channels=[{"id": "C1", "name": "pepper-muse"}],
        ).strip()

    assert list(yaml.safe_load(overrides("pepper"))) == ["C1"]
    assert yaml.safe_load(overrides("donna")) == {}


def test_pepper_shared_channel_prompt_holds_the_real_muse_tag_and_the_contract_folder() -> None:
    prompt = role_defaults(ROLE_ROOT)["hermes_agent_slack_channel_prompts_defaults"]["pepper"]["pepper-muse"]

    def render(user_id: str) -> str:
        return Environment(trim_blocks=True).from_string(prompt).render(
            hermes_agent_slack_muse_user_id=user_id, hermes_agent_hermes_home="/data"
        )

    assert "write <@U1> exactly" in render("U1")
    assert "<@" not in render("")
    assert "/data/price-watches" in render("U1")


def test_bot_loop_guard_renders_under_gateway() -> None:
    rendered = _gateway_fragment(
        hermes_agent_api_server_key="",
        hermes_agent_a2a_inbound_enabled=False,
        hermes_agent_profiles=[],
        hermes_agent_bot_loop_guard={"max_hops": 6},
    )
    assert yaml.safe_load(rendered)["gateway"]["bot_loop_guard"] == {"max_hops": 6}


def test_identity_default_takes_precedence_over_the_removed_environment_override() -> None:
    assert _allow_bots(
        "hermes", environment_vars={"SLACK_HERMES_ALLOW_BOTS": "none"}
    ) == "all"


def test_roster_allow_bots_value_precedes_the_identity_default() -> None:
    assert _allow_bots(
        "pepper", {"pepper": {"slack": {"allow_bots": "mentions"}}}
    ) == "mentions"


def test_invalid_allow_bots_value_fails_the_role_assertion() -> None:
    tasks = yaml.safe_load((ROLE_ROOT / "tasks" / "assert.yml").read_text())
    task = next(t for t in tasks if t.get("name") == "Assert the Slack bot-message policy is supported")
    conditions = task["ansible.builtin.assert"]["that"]
    environment = Environment()
    valid = environment.compile_expression(conditions[0])

    assert all(valid(hermes_agent_slack_allow_bots=value) for value in ("none", "mentions", "all"))
    assert not valid(hermes_agent_slack_allow_bots="invalid")


def test_unlocked_profile_channels_are_free_response_once_and_locked_profiles_stay_unrouted() -> None:
    defaults = role_defaults(ROLE_ROOT)
    configured_channels = "home-channel,shared-channel"
    profile_channels = {
        "open-profile": ["profile-channel", "shared-channel"],
        "locked-profile": "locked-channel",
    }
    profiles = [
        {"name": "open-profile"},
        {"name": "locked-profile", "locked": True},
    ]
    environment = Environment()
    environment.filters["bool"] = bool
    environment.filters["extract"] = FilterModule().filters()["extract"]
    expression = defaults["hermes_agent_slack_free_response_channels_effective"]
    effective = environment.from_string(expression).render(
        hermes_agent_slack_free_response_channels=configured_channels,
        hermes_agent_slack_profile_channels=profile_channels,
        hermes_agent_slack_profile_channel_lists={
            profile: [value] if isinstance(value, str) else value
            for profile, value in profile_channels.items()
        },
        hermes_agent_profiles=profiles,
    ).strip()
    channels = effective.split(",")
    assert channels == ["home-channel", "shared-channel", "profile-channel"]
    assert len(channels) == len(set(channels))

    env_template = (ROLE_ROOT / "templates" / "hermes-env.j2").read_text()
    free_response_line = next(
        line for line in env_template.splitlines()
        if line.startswith("SLACK_FREE_RESPONSE_CHANNELS=")
    )
    rendered_line = Environment(undefined=StrictUndefined).from_string(free_response_line).render(
        hermes_agent_slack_free_response_channels_effective=effective
    )
    assert rendered_line == "SLACK_FREE_RESPONSE_CHANNELS=" + effective

    gateway = yaml.safe_load(
        _gateway_fragment(
            **BASE,
            hermes_agent_slack_profile_channels={"open-profile": "profile-channel"},
        )
    )["gateway"]
    assert [route["profile"] for route in gateway["profile_routes"]] == ["open-profile"]

    locked_asserts = yaml.safe_load(
        (ROLE_ROOT / "tasks" / "assert-locked-profile.yml").read_text()
    )
    route_guard = next(
        condition
        for condition in locked_asserts[0]["ansible.builtin.assert"]["that"]
        if "item.name not in (hermes_agent_slack_profile_channels" in condition
    )
    assert not environment.compile_expression(route_guard)(
        item=profiles[1], hermes_agent_slack_profile_channels=profile_channels
    )
