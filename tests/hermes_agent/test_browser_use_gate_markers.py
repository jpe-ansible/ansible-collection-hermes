"""The Browser Use gate's page and text markers, rendered per posture."""

import json
from urllib.parse import urlsplit

import pytest
import yaml
from jinja2 import Environment
from jinja2.nativetypes import NativeEnvironment

from _collection_files import role_dir
TASKS = role_dir("hermes_agent") / "tasks/verify_browser_use.yml"
DEFAULTS = role_dir("hermes_agent") / "defaults/main/180-verify-and-watchdog.yml"
PROBE = "Gate — Browser Use reads its verification page"

OLD_PAGE = "Global secrets\nReference a secret as <secretFolderId>/<globalSecretId> in fields."
NEW_PAGE = "Add, Use, and Deploy Global Secrets\nReference a secret as secretFolderId/globalSecretId."


def _defaults():
    return yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))


def _posture(isolated=None, research=None):
    defaults = _defaults()
    context = {}
    context["hermes_agent_verify_browser_use_research_url"] = defaults[
        "hermes_agent_verify_browser_use_research_url"]
    context["hermes_agent_verify_browser_use_research_markers"] = defaults[
        "hermes_agent_verify_browser_use_research_markers"]
    if isolated is not None:
        context["hermes_agent_isolated"] = isolated
    if research is not None:
        context["hermes_agent_research_enabled"] = research
    env = NativeEnvironment()
    env.filters["bool"] = bool

    def value(name):
        return env.from_string(defaults[name]).render(**context)

    return value("hermes_agent_verify_browser_use_url"), value("hermes_agent_verify_browser_use_markers")


def _probe_body(url, markers):
    tasks = yaml.safe_load(TASKS.read_text(encoding="utf-8"))
    script = next(t for t in tasks if t.get("name") == PROBE)["ansible.builtin.shell"]
    env = Environment()
    env.filters["to_json"] = json.dumps
    rendered = env.from_string(script).render(
        hermes_agent_verify_browser_use_timeout="120s",
        hermes_agent_venv="/venv",
        hermes_agent_browser_use_cdp_url="fixture-browser",
        hermes_agent_verify_browser_use_url=url,
        hermes_agent_verify_browser_use_markers=markers,
    )
    return rendered.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]


def _run_probe(url, markers, page):
    opened = []
    exec(_probe_body(url, markers), {  # noqa: S102 - runs the gate's own rendered Python body
        "new_tab": opened.append,
        "wait_for_load": lambda: None,
        "js": lambda _expr: page,
        "print": lambda *_args: None,
    })
    return opened


@pytest.mark.parametrize("text", [OLD_PAGE, NEW_PAGE], ids=["old-copy", "new-copy"])
def test_default_markers_accept_both_cribl_wordings(text):
    url, markers = _posture()
    assert urlsplit(url).hostname == "docs.cribl.io"
    _run_probe(url, markers, text)


def test_default_markers_reject_an_unrelated_page():
    url, markers = _posture()
    with pytest.raises(AssertionError):
        _run_probe(url, markers, "Page not found")


@pytest.mark.parametrize("isolated,research", [(True, False), (False, True), (False, False)],
                         ids=["isolated-youtrack-client", "open-research", "open-youtrack-client"])
def test_other_postures_keep_the_role_defaults(isolated, research):
    assert _posture(isolated=isolated, research=research) == _posture()
