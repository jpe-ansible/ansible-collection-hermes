"""The cron markup guard keeps unparsed tool-call markup out of every delivered job.

The guard is read from its blockinfile and executed, so the test covers the text the role ships.
"""
import logging
import re
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / "roles/hermes_agent/tasks/patches_retry_and_markup.yml"
JOB = {"id": "cc8872cfb71f", "name": "example-review"}
TOOL_CALL = (
    "<function=mcp__splunk__splunk_run_query>\n<parameter=query>\n"
    "search index=os (error OR failed) earliest=-1h\n</parameter>"
)


def _guard():
    blocks = [task["ansible.builtin.blockinfile"]["block"] for task in yaml.safe_load(TASKS.read_text())
              if "ansible.builtin.blockinfile" in task]
    source = next(block for block in blocks if "def _cron_markup_guard" in block)
    namespace = {"re": re, "logger": logging.getLogger("test")}
    exec(textwrap.dedent(source), namespace)  # noqa: S102
    return namespace["_cron_markup_guard"]


@pytest.mark.parametrize("markup", [TOOL_CALL, "<tool_call>{}</tool_call>"])
def test_the_guard_replaces_markup_with_a_line_that_names_the_job_and_the_run(markup):
    out = _guard()(JOB, "/var/lib/hermes/out.md", markup)
    assert not re.search("<function=|<parameter=|<tool_call>", out)
    assert "example-review" in out and "/var/lib/hermes/out.md" in out


def test_the_guard_names_a_job_without_a_name_by_its_id():
    assert "cc8872cfb71f" in _guard()({"id": "cc8872cfb71f"}, "out.md", "<function=x>")


@pytest.mark.parametrize("report", ["*Review*\nhost1 / syslog: 412 events.", "", None])
def test_the_guard_leaves_everything_else_unchanged(report):
    assert _guard()(JOB, "out.md", report) == report
