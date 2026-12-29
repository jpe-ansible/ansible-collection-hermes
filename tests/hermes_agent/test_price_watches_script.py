"""The marketplace watch gets its contracts and past reports as text, and can open no file itself."""

import subprocess

from jinja2 import Environment, FileSystemLoader
from jinja2.nativetypes import NativeEnvironment

from _role_files import role_defaults
from conftest import ROLE_ROOT


def test_the_watch_has_no_tool_that_opens_files_or_other_chats():
    defaults = role_defaults(ROLE_ROOT)
    row = next(r for r in defaults["hermes_agent_direct_cron_jobs_pepper_daily_runs"]
               if r["name"] == "pepper-marketplace-watch")
    env = NativeEnvironment()
    env.filters["difference"] = lambda left, right: [tool for tool in left if tool not in right]
    tools = env.from_string(row["enabled_toolsets"]).render(
        hermes_agent_pepper_research_toolsets=defaults["hermes_agent_pepper_research_toolsets"])
    assert "search" in tools
    assert "web" not in tools
    assert not {"file", "session_search", "terminal", "code_execution"} & set(tools)
    assert row["script"] == "hermes-price-watches.sh"


def test_the_script_prints_contracts_and_real_reports_only(tmp_path):
    (tmp_path / "price-watches").mkdir()
    (tmp_path / "price-watches/lamp.md").write_text("contract lamp\n")
    runs = tmp_path / "cron/output/job1"
    runs.mkdir(parents=True)
    head = "# Cron Job: {}\n\n## Prompt\n\nquoted\n## Response\n\nold quote\n\n## Response\n\n{}\n"
    (runs / "1.md").write_text(head.format("pepper-marketplace-watch", "lamp for 10"))
    (runs / "2.md").write_text(head.format("pepper-marketplace-watch", "[SILENT]"))
    (runs / "3.md").write_text(head.format("pepper-daily-summary", "other job"))
    script = tmp_path / "watch.sh"
    script.write_text(Environment(loader=FileSystemLoader(ROLE_ROOT / "templates")).get_template(
        "hermes-price-watches.sh.j2").render(ansible_managed="managed", hermes_agent_hermes_home=str(tmp_path)))
    out = subprocess.run(["sh", str(script)], text=True, capture_output=True, check=True).stdout
    assert "contract lamp" in out and "lamp for 10" in out
    assert not [text for text in ("old quote", "SILENT", "other job") if text in out]
