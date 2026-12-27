"""An isolated identity runs only the profiles its inventory lists, and each login stays with its profile."""

import os
import subprocess
import sys

import pytest
import yaml

from conftest import ROLE_ROOT
from test_profile_env_parity import _context, _env_values, _jinja_env

ROW = {
    "name": "photo-desk", "description": "Reads photos", "mcp": ["records"], "locked": True,
    "soul_standalone_file": "soul-inventory.md.j2", "vision_model": "ocr",
}
SERVERS = {"records": {
    "package": "records-mcp==1.0.0", "command": "records-mcp",
    "env": {"RECORDS_URL": "https://records.example.test", "RECORDS_TOKEN": "fixture"}, "tools": ["get_item"],
}}


def _play(tmp_path, **variables):
    """Run the role's own selection, home guard, row check and profile boundary on a local fixture home."""
    main = yaml.safe_load((ROLE_ROOT / "tasks/main.yml").read_text())
    select = next(t for t in main if t["name"].startswith("Run only the profiles that an isolated"))
    brain = yaml.safe_load((ROLE_ROOT / "tasks/assert_brain_and_bridge.yml").read_text())
    boundary = next(t for t in brain if t["name"] == "Assert isolated identity boundaries")
    profile_rules = [rule for rule in boundary["ansible.builtin.assert"]["that"] if "hermes_agent_profiles" in rule]
    playbook = tmp_path / "play.yml"
    playbook.write_text(yaml.safe_dump([{
        "hosts": "localhost", "gather_facts": False,
        "vars": {
            "ansible_python_interpreter": sys.executable, "hermes_agent_hermes_home": str(tmp_path),
            "hermes_agent_profiles": [], "hermes_agent_profiles_forced_off": True,
            "hermes_agent_slack_profile_channels": {"photo-desk": "C0"},
            "hermes_agent_kanban_orchestrator_profile": "orchestrator",
            "bao_apps_secrets": {"shared": "x"}, "hermes_agent_isolated_profile_secrets": {"own": "y"}, **variables,
        },
        "tasks": [
            select,
            {"ansible.builtin.import_tasks": str(ROLE_ROOT / "tasks/pepper_profiles.yml")},
            {"ansible.builtin.include_tasks": str(ROLE_ROOT / "tasks/assert-locked-profile.yml"),
             "vars": {"item": ROW}},
            {"ansible.builtin.assert": {"that": [
                "hermes_agent_profiles == hermes_agent_isolated_profiles",
                "not hermes_agent_profiles_forced_off", "hermes_agent_profile_secrets == {'own': 'y'}",
                *profile_rules]}},
        ],
    }]))
    return subprocess.run(
        ["ansible-playbook", str(playbook), "-i", "localhost,", "-c", "local"], text=True, capture_output=True,
        env=dict(os.environ, ANSIBLE_LOCAL_TEMP=str(tmp_path / "tmp")), check=False)


@pytest.mark.parametrize(("isolated", "rows", "home", "accepted"), [
    (True, [ROW], "photo-desk", True),
    (True, [ROW, {**ROW, "name": "open-desk", "locked": False}], "photo-desk", False),
    (True, [ROW], "inherited", False),
    (True, [], "", False),
    (False, [ROW], "", False),
])
def test_only_listed_profiles_of_an_isolated_identity_pass(tmp_path, isolated, rows, home, accepted):
    if home:
        (tmp_path / "profiles" / home).mkdir(parents=True)
    result = _play(tmp_path, hermes_agent_isolated=isolated, hermes_agent_isolated_profiles=rows)
    assert (result.returncode == 0) == accepted, result.stdout + result.stderr


def test_a_local_tool_server_login_reaches_only_the_profile_that_lists_it():
    context = {**_context(), "hermes_agent_local_mcp_servers": SERVERS}
    template = _jinja_env().get_template("hermes-env-profile.j2")
    tokens = {
        name: _env_values(template.render(**context, hermes_agent_profile={**ROW, "name": name, "mcp": mcp}))
        for name, mcp in (("photo-desk", ["records"]), ("other", []))
    }
    assert tokens["photo-desk"]["RECORDS_TOKEN"] == "fixture"
    assert tokens["other"]["RECORDS_TOKEN"] == ""


def test_a_local_tool_server_runs_from_disk_with_named_tools_and_no_literal_login():
    context = {
        **_context(), "hermes_agent_local_mcp_servers": SERVERS, "_profile_locked": True,
        "_tracker_bank_tools_on": False,
        "hermes_agent_proxy_environment": {"HTTPS_PROXY": "http://proxy.example.test:3128"},
    }
    source = "{% import 'config-mcp-common.yaml.j2' as mcp with context %}{% include 'config-profile-mcp.yaml.j2' %}"
    rendered = _jinja_env().from_string(source).render(**context, hermes_agent_profile=ROW)
    server = yaml.safe_load(rendered)["mcp_servers"]["records"]
    assert server["command"].endswith("/bin/records-mcp") and "url" not in server
    assert server["env"] == {
        "RECORDS_URL": "${RECORDS_URL}", "RECORDS_TOKEN": "${RECORDS_TOKEN}",
        "HTTPS_PROXY": "http://proxy.example.test:3128"}
    assert server["tools"] == {"include": ["get_item"]}


def test_only_the_vision_task_uses_the_vision_model():
    context = {**_context(), "hermes_agent_model": "main", "hermes_agent_model_base_url": "https://llm.example.test/v1",
               "hermes_agent_auxiliary_tasks": ["vision", "approval"]}
    template = _jinja_env().get_template("config-auxiliary-tasks.yaml.j2")
    tasks = yaml.safe_load(template.render(**context, hermes_agent_profile=ROW))
    assert (tasks["vision"]["model"], tasks["approval"]["model"]) == ("ocr", "main")
    assert yaml.safe_load(template.render(**context))["vision"]["model"] == "main"


def test_the_channel_desk_can_tag_muse_once_her_id_is_known():
    template = _jinja_env().get_template("soul-channel-desk.md.j2")
    assert "<@U0>" in template.render(hermes_agent_slack_muse_user_id="U0")
    assert "Muse" not in template.render(hermes_agent_slack_muse_user_id="")


@pytest.mark.parametrize("locked, enabled, entries", [(True, False, 1), (True, True, 1), (False, True, 1),
                                                      (False, False, 0)])
def test_a_profile_reaches_the_page_tool_through_the_router(locked, enabled, entries):
    context = _context()
    context.update(hermes_agent_crawl4ai_mcp_enabled=enabled, hermes_agent_model_base_url="https://router.invalid/v1",
                   _profile_locked=locked, _tracker_bank_tools_on=False)
    profile = {"name": "reader", "description": "Reads one page", "mcp": ["crawl4ai"], "env": [],
               "soul_standalone_file": "soul-web-reader.md.j2"}
    source = ("{% import 'config-mcp-common.yaml.j2' as mcp with context %}\n"
              "{% include 'config-profile-mcp.yaml.j2' %}")
    rendered = _jinja_env().from_string(source).render(**context, hermes_agent_profile=profile)
    assert rendered.count("\n  crawl4ai:\n") == entries
    if entries:
        server = yaml.safe_load(rendered)["mcp_servers"]["crawl4ai"]
        assert server["url"] == "https://router.invalid/mcp"
        assert server["headers"] == {"Authorization": "Bearer ${HERMES_AGENT_MODEL_API_KEY}",
                                     "x-mcp-servers": "crawl4ai"}


def test_the_default_config_page_tool_uses_the_same_router_form():
    template = (ROLE_ROOT / "templates/config.yaml.j2").read_text()
    start = template.index("{% if _mcp_crawl4ai %}")
    source = ("{% import 'config-mcp-common.yaml.j2' as mcp with context %}\nmcp_servers:\n"
              + template[start:template.index("{% endif %}", start)] + "{% endif %}")
    context = _context()
    context.update(_mcp_crawl4ai=True, hermes_agent_crawl4ai_mcp_url="https://router.invalid/mcp")
    server = yaml.safe_load(_jinja_env().from_string(source).render(**context))["mcp_servers"]["crawl4ai"]
    assert server["headers"] == {"Authorization": "Bearer ${HERMES_AGENT_MODEL_API_KEY}",
                                 "x-mcp-servers": "crawl4ai"}
