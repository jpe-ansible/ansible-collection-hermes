"""Slack agents fall back to their own platform-env token fields. Runs bare or under pytest."""
from pathlib import Path

import jinja2
import yaml

TASKS = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent" / "tasks" / "slack_credentials.yml"
ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
DEFAULTS = ROLE / "defaults" / "main" / "20-brain-and-slack.yml"
ARGUMENT_SPECS = ROLE / "meta" / "argument_specs.yml"
REQUIRED_ASSERT_NAME = "Fail closed when required Slack credentials are missing"


def _task(name: str) -> dict:
    return next(t for t in yaml.safe_load(TASKS.read_text()) if t["name"] == name)


def test_bot_token_fallback_reads_the_agent_specific_field_for_both_agents():
    task = _task("Read the platform bot-token fallback when the agent token is empty")
    lookup = task["ansible.builtin.set_fact"]["hermes_agent_slack_bot_token"]
    assert "'secret/data/platform/ansible/env:SLACK_' ~ (hermes_agent_id | upper) ~ '_BOT_TOKEN'" in lookup
    assert "hermes_agent_id in ['hermes', 'donna']" in task["when"]
    assert task["no_log"] is True


def test_app_token_platform_field_is_a_fallback_for_donna_only():
    when = jinja2.Environment().compile_expression(_task("Read the Hermes Slack app credential")["when"])
    assert when(hermes_agent_id="hermes", hermes_agent_slack_app_token="from-domain")
    assert when(hermes_agent_id="donna", hermes_agent_slack_app_token="")
    assert not when(hermes_agent_id="donna", hermes_agent_slack_app_token="from-domain")
    assert not when(hermes_agent_id="pepper", hermes_agent_slack_app_token="")


def test_required_slack_fails_for_generic_identity_and_names_missing_app_variable():
    task = _task(REQUIRED_ASSERT_NAME)
    assertion = task["ansible.builtin.assert"]
    env = jinja2.Environment()
    context = {
        "hermes_agent_slack_required": True,
        "hermes_agent_id": "example",
        "hermes_agent_slack_bot_token": "example-bot-token",
        "hermes_agent_slack_app_token": "",
    }

    assert env.compile_expression(task["when"])(**context)
    assert not all(env.compile_expression(check)(**context) for check in assertion["that"])
    fail_msg = env.from_string(assertion["fail_msg"]).render(**context)
    assert "hermes_agent_slack_app_token" in fail_msg
    assert "example-bot-token" not in fail_msg
    assert task["no_log"] is True
    assert set(task["tags"]) >= {"hermes_profiles_env", "hermes_crons", "hermes_units_gateways"}


def test_required_slack_passes_when_both_identity_tokens_are_present():
    task = _task(REQUIRED_ASSERT_NAME)
    assertion = task["ansible.builtin.assert"]
    env = jinja2.Environment()
    context = {
        "hermes_agent_slack_required": True,
        "hermes_agent_id": "example",
        "hermes_agent_slack_bot_token": "example-bot-token",
        "hermes_agent_slack_app_token": "example-app-token",
    }

    assert env.compile_expression(task["when"])(**context)
    assert all(env.compile_expression(check)(**context) for check in assertion["that"])


def test_required_slack_defaults_off_and_keeps_existing_identity_gates():
    defaults = yaml.safe_load(DEFAULTS.read_text())
    spec = yaml.safe_load(ARGUMENT_SPECS.read_text())["argument_specs"]["main"]["options"]["hermes_agent_slack_required"]
    tasks = yaml.safe_load(TASKS.read_text())
    task = next(t for t in tasks if t["name"] == REQUIRED_ASSERT_NAME)
    env = jinja2.Environment()

    assert defaults["hermes_agent_slack_required"] is False
    assert spec["type"] == "bool"
    assert spec["default"] is False
    assert "identity's own bot token or app token is empty" in spec["description"][0]
    assert not env.compile_expression(task["when"])(
        hermes_agent_slack_required=defaults["hermes_agent_slack_required"]
    )
    assert next(t for t in tasks if t["name"] == "Fail closed when the Hermes Slack credential pair is missing")["when"] == "hermes_agent_id == 'hermes'"
    assert next(t for t in tasks if t["name"] == "Fail closed when the secondary Slack app credential is missing")["when"] == "hermes_agent_id == 'donna'"


if __name__ == "__main__":
    test_bot_token_fallback_reads_the_agent_specific_field_for_both_agents()
    test_app_token_platform_field_is_a_fallback_for_donna_only()
    test_required_slack_fails_for_generic_identity_and_names_missing_app_variable()
    test_required_slack_passes_when_both_identity_tokens_are_present()
    test_required_slack_defaults_off_and_keeps_existing_identity_gates()
    print("all checks passed")
