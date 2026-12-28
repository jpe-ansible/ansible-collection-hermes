"""The nightly Slack noise review is an isolated read-only scheduled profile."""
from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment

from _role_files import role_defaults
from _collection_files import role_dir
ROLE = role_dir("hermes_agent")
DEFAULTS = role_defaults(ROLE)
ROW = next(
    row for row in DEFAULTS["hermes_agent_direct_cron_jobs"]
    if row["name"] == "slack-nightly-noise-review"
)
PROFILE = next(
    profile for profile in DEFAULTS["hermes_agent_profiles"]
    if profile["name"] == "slack-nightly"
)


def _template(value, **context):
    environment = NativeEnvironment(undefined=StrictUndefined)
    environment.filters["bool"] = lambda value: (
        value if isinstance(value, bool) else str(value).lower() in {"true", "yes", "on", "1"}
    )
    return environment.from_string(str(value)).render(**context)


def test_nightly_profile_is_locked_and_uses_only_the_read_only_slack_mcp():
    clerk = next(profile for profile in DEFAULTS["hermes_agent_profiles"]
                 if profile["name"] == "slack-clerk")

    assert PROFILE == {
        "name": "slack-nightly",
        "description": "Reviews Slack bots and automations, recommending summaries and critical items needing attention",
        "mcp": ["slack_clerk_read"],
        "locked": True,
        "feature_gate": clerk["feature_gate"],
        "soul_standalone_file": "slack-nightly.soul.md",
    }


def test_nightly_row_renders_catalog_prompt_profile_home_and_odd_utc_minute():
    assert ROW["schedule"] == "41 3 * * *"
    assert int(ROW["schedule"].split()[0]) not in {0, 15, 30, 45}
    assert ROW["prompt_var"] == "hermes_agent_slack_nightly_cron_prompt"
    assert DEFAULTS["hermes_agent_catalog_prompt_sources"][ROW["prompt_var"]] == {
        "prompt_file": "agents/prompts/hermes/slack-nightly.md"
    }
    assert ROW["identities"] == ["hermes"]
    assert _template(ROW["hermes_home"], hermes_agent_hermes_home="/fixture/hermes") == (
        "/fixture/hermes/profiles/slack-nightly"
    )
    assert _template(ROW["deliver"], hermes_agent_slack_nightly_deliver="slack:status-fixture") == (
        "slack:status-fixture"
    )
