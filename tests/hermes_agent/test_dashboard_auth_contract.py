"""Hermes refuses to start the dashboard without an auth provider."""

from __future__ import annotations

import ast

import pytest
import yaml
from jinja2 import Environment

from _role_files import include_file, role_defaults, role_tasks
from conftest import ROLE_ROOT
from test_context_limits import _render, _sample_limits

GOOD = {
    "hermes_agent_dashboard_oidc_issuer": "https://auth.example.invalid",
    "hermes_agent_dashboard_oidc_client_id": "hermes-dashboard",
    "hermes_agent_dashboard_public_url": "https://hermes.example.invalid",
}


def _task(tasks: list, name: str) -> dict:
    return next(task for task in tasks if task.get("name") == name)


def _problems(**overrides: str) -> list[str]:
    """Evaluate the role's own problem-collecting expression."""
    task = _task(
        role_tasks(ROLE_ROOT),
        "Collect the dashboard auth settings that are missing or malformed",
    )
    expression = task["ansible.builtin.set_fact"]["hermes_agent_dashboard_auth_problems"]
    rendered = Environment().from_string(expression).render(**{**GOOD, **overrides})
    return ast.literal_eval(rendered)


def test_complete_settings_pass() -> None:
    assert _problems() == []


@pytest.mark.parametrize(
    ("override", "missing"),
    [
        # A blank PROXMOX_SUBDOMAIN renders a trailing-dot host that is not empty.
        ({"hermes_agent_dashboard_oidc_issuer": "https://authelia."}, "hermes_agent_dashboard_oidc_issuer"),
        ({"hermes_agent_dashboard_oidc_issuer": ""}, "hermes_agent_dashboard_oidc_issuer"),
        ({"hermes_agent_dashboard_oidc_issuer": "http://auth.example.invalid"}, "hermes_agent_dashboard_oidc_issuer"),
        ({"hermes_agent_dashboard_oidc_client_id": ""}, "hermes_agent_dashboard_oidc_client_id"),
        ({"hermes_agent_dashboard_public_url": "https://hermes."}, "hermes_agent_dashboard_public_url"),
        ({"hermes_agent_dashboard_public_url": ""}, "hermes_agent_dashboard_public_url"),
    ],
)
def test_missing_or_malformed_setting_is_named(override: dict, missing: str) -> None:
    assert _problems(**override) == [missing]


def test_assert_fails_on_any_problem_and_runs_before_anything_deploys() -> None:
    tasks = role_tasks(ROLE_ROOT)
    check = _task(tasks, "Assert the dashboard has an auth provider configured before it is started")
    assert check["ansible.builtin.assert"]["that"] == [
        "hermes_agent_dashboard_auth_problems | length == 0"
    ]
    assert "hermes_agent_dashboard_auth_problems | join(', ')" in check["ansible.builtin.assert"]["fail_msg"]
    # The assert is reached through main.yml's first include; every deploy task
    # sits after it. role_tasks flattens includes, so order the raw main.yml.
    main = yaml.safe_load((ROLE_ROOT / "tasks" / "main.yml").read_text())
    names = [task.get("name") for task in main]
    for later in (
        "Install the pinned Hermes runtime",
        "Deploy secrets, config.yaml, persona content, and Hindsight provider config",
        "Deploy and start the Hermes gateway and dashboard units",
    ):
        assert names.index("Assert brain-wiring contracts before converging") < names.index(later), later
    flat = [task.get("name") for task in tasks]
    assert flat.index(check["name"]) < flat.index("Deploy the Hermes config.yaml (brain -> LiteLLM router, memory -> Hindsight, budget)")


def test_config_wires_the_guarded_settings_into_the_oidc_provider() -> None:
    config = _render("config.yaml.j2", _sample_limits())[1]
    dashboard = config["dashboard"]
    assert dashboard["oauth"]["provider"] == "self-hosted"
    # Same variables the assert guards; the sample context pins their values.
    assert dashboard["oauth"]["self_hosted"]["issuer"] == "https://auth.example.invalid"
    assert dashboard["oauth"]["self_hosted"]["client_id"] == "fixture-client"
    assert dashboard["public_url"] == "https://dashboard.example.invalid"
    defaults = role_defaults(ROLE_ROOT)
    for key in GOOD:
        assert key in defaults


def test_dashboard_unit_state_is_checked_before_the_auth_redirect() -> None:
    gates = role_tasks(ROLE_ROOT, "verify_dashboard.yml")
    names = [gate["name"] for gate in gates]
    stopped = _task(gates, "Gate — the separate dashboard service is stopped for the Webapp")
    assert stopped["when"] == ["hermes_agent_webapp_enabled | bool", "not ansible_check_mode"]
    assert "ansible.builtin.service_facts" in gates[gates.index(stopped) - 1], "facts from before the stop are stale"
    assert "hermes-dashboard.service" in stopped["ansible.builtin.assert"]["that"][0]
    ordered = [
        "Gate — the dashboard unit is active",
        "Read the dashboard journal when the unit is not active",
        "Gate — fail with the dashboard journal when the unit never came up",
        "Gate — the dashboard requires authentication (302 to login)",
        "Read the dashboard journal when the authentication redirect is missing",
        "Gate — the dashboard redirect targets the self-hosted auth login",
    ]
    assert [names.index(name) for name in ordered] == sorted(names.index(name) for name in ordered)
    unit = _task(gates, ordered[0])
    assert unit["ansible.builtin.systemd"]["name"] == "hermes-dashboard"
    assert unit["when"] == "not hermes_agent_webapp_enabled | bool"
    journal = _task(gates, ordered[1])
    assert "--unit=hermes-dashboard" in journal["ansible.builtin.command"]["argv"]
    assert journal["when"] == [
        "not hermes_agent_webapp_enabled | bool",
        "hermes_agent_dashboard_unit.status.ActiveState | default('') != 'active'",
    ]
    message = _task(gates, ordered[2])["ansible.builtin.assert"]["fail_msg"]
    assert "hermes_agent_dashboard_journal.stdout" in message
    assert "not an authentication-redirect problem" in message
    assert _task(gates, ordered[2])["when"] == "not hermes_agent_webapp_enabled | bool"
    probe = _task(gates, ordered[3])
    assert probe["ansible.builtin.uri"]["return_content"] is True
    assert probe["when"] == "not hermes_agent_webapp_enabled | bool"
    auth_journal = _task(gates, ordered[4])
    assert auth_journal["ansible.builtin.command"] == journal["ansible.builtin.command"]
    assert auth_journal["when"] == [
        "not hermes_agent_webapp_enabled | bool",
        "hermes_agent_dashboard_probe.status | default(0) != 302",
    ]
    redirect = _task(gates, ordered[5])["ansible.builtin.assert"]["fail_msg"]
    assert "hermes_agent_dashboard_probe.content | default('') | truncate(2000)" in redirect
    assert "hermes_agent_dashboard_auth_journal.stdout" in redirect
    assert _task(gates, ordered[5])["when"] == [
        "not hermes_agent_webapp_enabled | bool",
        "not ansible_check_mode",
    ]


@pytest.mark.parametrize(
    ("webapp_enabled", "expected_unit_path"),
    [
        (False, "/etc/systemd/system/hermes-dashboard.service"),
        (True, ""),
    ],
)
def test_webapp_switch_controls_dashboard_service_lifecycle(
    webapp_enabled: bool, expected_unit_path: str
) -> None:
    main = yaml.safe_load((ROLE_ROOT / "tasks" / "main.yml").read_text())
    units = _task(main, "Deploy and start the Hermes gateway and dashboard units")
    env = Environment()
    env.filters["bool"] = bool
    unit_path = env.from_string(units["vars"]["hermes_runtime_dashboard_unit_path"]).render(
        hermes_agent_webapp_enabled=webapp_enabled
    )
    assert unit_path == expected_unit_path

    build = _task(main, "Build and verify the Hermes dashboard bundle")
    assert build["when"] == "not hermes_agent_webapp_enabled | bool"

    gateway_tasks = role_tasks(ROLE_ROOT, "gateway_and_dashboard_units.yml")
    service_facts = _task(gateway_tasks, "Read installed services before disabling the dashboard for the Webapp")
    stop = _task(gateway_tasks, "Stop and disable the separate dashboard for the Webapp")
    assert service_facts["when"] == "hermes_agent_webapp_enabled | bool"
    assert stop["ansible.builtin.systemd_service"] == {
        "name": "hermes-dashboard",
        "state": "stopped",
        "enabled": False,
    }
    assert stop["when"] == [
        "hermes_agent_webapp_enabled | bool",
        "'hermes-dashboard.service' in ansible_facts.get('services', {})",
    ]
    for name in (
        "Ensure the Hermes dashboard unit drop-in directory exists",
        "Configure the Hermes dashboard journal identifier for rsyslog forwarding",
    ):
        assert _task(gateway_tasks, name)["when"] == "not hermes_agent_webapp_enabled | bool"

    patches = role_tasks(ROLE_ROOT, "patches_dashboard_git_pages.yml")
    patch = _task(patches, "Drop the git pages from the dashboard")
    assert patch["notify"] == ["Restart hermes-dashboard", "Restart hermes-gateway"]

    handlers = yaml.safe_load((ROLE_ROOT / "handlers" / "main.yml").read_text())
    handler = _task(handlers, "Restart hermes-dashboard")
    assert handler["when"] == [
        "hermes_agent_gateway_input_stats is defined",
        "not hermes_agent_webapp_enabled | bool",
    ]


def test_enabled_webapp_verification_checks_its_renderer_bundle() -> None:
    gates = role_tasks(ROLE_ROOT, "verify_dashboard.yml")
    names = [gate["name"] for gate in gates]
    status = _task(gates, "Gate — the gateway Webapp advertises native authentication")
    renderer = _task(gates, "Gate — the Hermes Webapp renderer index exists")
    missing = _task(gates, "Gate — fail when the Hermes Webapp renderer is missing")

    assert names.index(status["name"]) < names.index(renderer["name"]) < names.index(missing["name"])
    assert renderer["ansible.builtin.stat"]["path"] == "{{ hermes_agent_install_dir }}/apps/desktop/dist-webapp/index.html"
    assert renderer["when"] == ["hermes_agent_webapp_enabled | bool", "not ansible_check_mode"]
    assert missing["ansible.builtin.assert"]["that"] == [
        "hermes_agent_webapp_renderer.stat.exists"
    ]
    assert missing["when"] == renderer["when"]


def test_verify_includes_the_dashboard_gates_inside_its_shared_rescue_block() -> None:
    text = (ROLE_ROOT / "tasks" / "verify.yml").read_text()
    verify = yaml.safe_load(text)
    block = next(task for task in verify if task.get("name") == "Post-converge verification gate")
    assert any(
        include_file(task) == "verify_dashboard.yml" for task in block["block"]
    )
    assert "rescue" in block
    # The gates exist once, in the included file.
    assert "requires authentication (302" not in text


def _units_vars() -> dict:
    main = yaml.safe_load((ROLE_ROOT / "tasks" / "main.yml").read_text())
    task = next(t for t in main if t.get("name") == "Deploy and start the Hermes gateway and dashboard units")
    return task["vars"]


def test_dashboard_unit_runs_as_and_resolves_the_home_the_config_is_written_to() -> None:
    # The dashboard unit takes its user and HERMES_HOME from the same variables the
    # config.yaml task uses, so the file it reads is the file the role renders.
    config = _task(
        role_tasks(ROLE_ROOT),
        "Deploy the Hermes config.yaml (brain -> LiteLLM router, memory -> Hindsight, budget)",
    )
    assert config["ansible.builtin.template"]["dest"] == "{{ hermes_agent_hermes_home }}/config.yaml"
    assert config["ansible.builtin.template"]["owner"] == "{{ hermes_agent_user }}"
    units = _units_vars()
    assert units["hermes_runtime_user"] == "{{ hermes_agent_user }}"
    assert units["hermes_runtime_hermes_home"] == "{{ hermes_agent_hermes_home }}"


def test_dashboard_unit_environment_carries_the_oidc_provider_keys() -> None:
    # The provider reads these env vars before config.yaml, so they hold even when
    # the dashboard resolves a named profile whose config has no dashboard block.
    env = {item["name"]: item["value"] for item in _units_vars()["hermes_runtime_dashboard_environment"]}
    assert env["HERMES_DASHBOARD_OIDC_ISSUER"] == "{{ hermes_agent_dashboard_oidc_issuer }}"
    assert env["HERMES_DASHBOARD_OIDC_CLIENT_ID"] == "{{ hermes_agent_dashboard_oidc_client_id }}"
    rendered = {
        name: Environment().from_string(value).render(**GOOD) for name, value in env.items()
    }
    assert rendered == {
        "HERMES_DASHBOARD_OIDC_ISSUER": GOOD["hermes_agent_dashboard_oidc_issuer"],
        "HERMES_DASHBOARD_OIDC_CLIENT_ID": GOOD["hermes_agent_dashboard_oidc_client_id"],
    }
