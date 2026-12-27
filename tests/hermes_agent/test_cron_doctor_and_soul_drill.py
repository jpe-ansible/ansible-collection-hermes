"""The cron doctor and the soul drill run only when their tag is asked for."""

import base64
from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


def _main_tasks():
    return yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())


def _import(name):
    return next(t for t in _main_tasks() if t.get("ansible.builtin.import_tasks") == name)


def test_both_are_opt_in():
    doctor = _import("cron_doctor.yml")
    drill = _import("soul_drill.yml")
    assert doctor["tags"] == ["never", "hermes_cron_doctor"]
    assert drill["tags"] == ["never", "hermes_soul_drill"]
    assert doctor["when"] == "'hermes_cron_doctor' in ansible_run_tags"
    assert drill["when"] == "'hermes_soul_drill' in ansible_run_tags"


def test_cron_doctor_writes_nothing_and_fails_on_issue():
    tasks = yaml.safe_load((ROLE / "tasks" / "cron_doctor.yml").read_text())
    commands = [t for t in tasks if "ansible.builtin.command" in t]
    assert all(t["changed_when"] is False for t in commands)
    asked = [t["ansible.builtin.command"].split(" }} ")[-1] for t in commands]
    assert asked == ["doctor", "cron doctor", "mcp test {{ item.server }}"]
    restart = next(t for t in yaml.safe_load((ROLE / "tasks" / "finalize.yml").read_text())
                   if t.get("notify") == "Restart hermes-gateway")
    assert restart["when"] == "ansible_run_tags | list != ['hermes_cron_doctor']"
    assert tasks[-1]["ansible.builtin.assert"]["that"] == "hermes_agent_doctor_findings | length == 0"


def _doctor(name, **results):
    defaults = yaml.safe_load((ROLE / "defaults" / "main" / "196-cron-doctor.yml").read_text())
    return Templar(loader=DataLoader(), variables=results).template(trust_as_template(defaults[name]))


def test_cron_doctor_asks_every_enabled_tool_server():
    config = "mcp_servers: {tracker: {url: x}, off: {url: y, enabled: false}}"
    reads = [{"item": {"path": f"/h/{path}config.yaml"}, "content": base64.b64encode(text.encode()).decode()}
             for path, text in (("", config), ("profiles/clerk/", "model: {}"))]
    assert _doctor("hermes_agent_doctor_tool_servers", _hermes_agent_doctor_config={"results": reads}) == [
        {"hermes_home": "/h", "server": "tracker"}]


def test_cron_doctor_names_each_finding():
    def run(rc, item=None, line="failed: refused"):
        return {"rc": rc, "item": item, "stdout_lines": [line], "stderr_lines": []}

    def findings(rc, jobs):
        return _doctor(
            "hermes_agent_doctor_findings", _hermes_agent_doctor=run(rc),
            _hermes_agent_cron_doctor={"results": [run(0, "/h"), run(rc, "/h/profiles/clerk")]},
            _hermes_agent_mcp_test={"results": [run(rc, {"hermes_home": "/h", "server": "tracker"})]},
            hermes_agent_direct_markers={"digest": "a", "review": "b", "retired": "c"},
            hermes_agent_brain_dependent_cron_names=["digest", "review"],
            hermes_agent_direct_cron_lists={"/h": jobs})

    assert findings(0, "  Name:  digest\n  Name:  review\n") == []
    assert findings(1, "  Name:  digest\n") == [
        "hermes doctor: failed: refused",
        "jobs of clerk: failed: refused",
        "job review: declared, but not installed",
        "tool server tracker of h: failed: refused",
    ]


def test_soul_drill_never_touches_the_pinned_record():
    text = (ROLE / "tasks" / "soul_drill.yml").read_text()
    tasks = yaml.safe_load(text)
    writes = [t for t in tasks if "ansible.builtin.lineinfile" in t]
    assert len(writes) == 1
    assert writes[0]["ansible.builtin.lineinfile"]["path"].endswith("/SOUL.md")
    defaults = yaml.safe_load((ROLE / "defaults" / "main" / "46-soul-drill.yml").read_text())
    assert defaults["hermes_agent_soul_drill_line"].startswith("<!--")
