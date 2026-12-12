"""Check the news scout's search, prompt, and routing contracts.

The tests verify that search is configured, each suggestion cites a current
source, output is bounded, and actionable items go to board triage.

Runs bare (`python3 tests/hermes_agent/test_news_scout_contract.py`) or under
pytest.
"""

from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Environment
from _role_files import role_defaults, role_tasks_text

REPO_ROOT = Path(__file__).resolve().parents[2]
ROLE = REPO_ROOT / "roles" / "hermes_agent"
DEFAULTS = role_defaults(ROLE)
MAIN_TASKS = role_tasks_text(ROLE)
CONFIG_TEMPLATE = (ROLE / "templates" / "config.yaml.j2").read_text()

_ENV = Environment(autoescape=False)


def _rendered_prompt() -> str:
    """The card body as the enqueuer renders it (interest seed appended)."""
    return _ENV.from_string(DEFAULTS["hermes_agent_ai_news_cron_prompt"]).render(
        hermes_agent_wiki_path="/var/lib/hermes/wiki",
        hermes_agent_ai_news_interests=DEFAULTS["hermes_agent_ai_news_interests"],
    )


# --- the capability: search must actually exist ------------------------------

def test_the_ddgs_backend_is_installed_into_the_venv() -> None:
    """Install the credential-free search backend required by web_search."""
    assert re.search(r"uv_bin }} pip install\s*\n?\s*--python {{ hermes_agent_venv_python }}\s*\n?\s*ddgs",
                     MAIN_TASKS), "no uv pip install of ddgs into the Hermes venv"


def test_firecrawl_is_off_until_the_self_hosted_service_is_deployed() -> None:
    assert DEFAULTS["hermes_agent_firecrawl_enabled"] is False


def test_config_pins_the_web_backend_to_the_shared_variable() -> None:
    """Pinned, not cascaded: the cascade's terminal default is a backend this
    deployment has no key for, and it fails only at call time. The value comes
    from one default: firecrawl when Firecrawl is enabled (search and extract on
    one self-hosted service), otherwise ddgs."""
    assert re.search(
        r"^web:\n  backend: \{\{ hermes_agent_web_backend \}\}\n"
        r"\{% if hermes_agent_web_extract_backend %\}\n  extract_backend: \{\{ hermes_agent_web_extract_backend \}\}\n"
        r"\{% endif %\}$",
        CONFIG_TEMPLATE, re.M), "config.yaml.j2 must render web.backend from hermes_agent_web_backend"
    assert DEFAULTS["hermes_agent_web_backend"] == (
        "{{ 'firecrawl' if hermes_agent_firecrawl_enabled | bool else 'ddgs' }}")


def test_the_converge_asserts_search_availability_before_enabling_cards() -> None:
    """Run the search availability assertion before enabling the news job.
    This prevents a job from being reconciled when its configured search
    backend is unavailable."""
    gate = MAIN_TASKS.find("Assert the configured web search backend resolves as available")
    reconcile = MAIN_TASKS.find("Reconcile the agentic direct-deliver digest crons")
    assert gate != -1, "the availability assertion task is missing"
    assert reconcile != -1, "the direct-cron reconcile task is missing"
    assert gate < reconcile, "the assertion must run before jobs are reconciled"
    assert "_is_backend_available" in MAIN_TASKS, (
        "the gate must run the real upstream availability check, not a proxy")


# --- the prompt contract -----------------------------------------------------

def test_every_item_needs_a_url_retrieved_this_run() -> None:
    p = _rendered_prompt()
    assert "URL that appeared in a tool result THIS run" in p
    assert "never substitute a remembered or plausible-looking URL" in p


def test_search_failure_ends_the_run_instead_of_being_papered_over() -> None:
    assert "if web_search errors or returns nothing, report that in one line" in _rendered_prompt()


def test_volume_is_hard_capped_with_a_silent_floor() -> None:
    p = _rendered_prompt()
    assert "AT MOST 3 suggestions" in p
    assert "No news cleared the bar this run." in p


def test_dedup_and_learning_use_only_what_a_cron_worker_has() -> None:
    """Use memory recall because cron workers can send messages but cannot read channels.

    The prompt learns from recent work without claiming access to channel reactions.
    """
    p = _rendered_prompt()
    assert '"ai-news-last"' in p
    assert "recall from memory what the operator recently worked on" in p
    for impossible in ("reaction", "replies to your PAST posts"):
        assert impossible not in p, f"prompt promises channel-reading: {impossible!r}"


def test_actionable_items_route_to_board_triage_not_a_louder_channel() -> None:
    p = _rendered_prompt()
    assert "kanban_create" in p and "news-<slug>-<UTC-date>" in p
    assert "not another\nSlack channel" in p or "not another Slack channel" in p


# --- the interest seed -------------------------------------------------------

def test_the_seed_is_appended_to_the_card_body() -> None:
    assert "INTEREST SEED" in _rendered_prompt(), (
        "the interests var is not rendered into the prompt")


def test_the_seed_is_public_safe() -> None:
    """This repo is public. The seed is technology names only — an IP literal,
    a lookup of the private subdomain, or an FQDN means topology leaked."""
    seed = DEFAULTS["hermes_agent_ai_news_interests"]
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", seed), "IP literal in the interest seed"
    assert "PROXMOX_SUBDOMAIN" not in seed
    assert not re.search(r"\b[\w-]+\.(jacobpevans|local|lan|internal)\b", seed)
    assert "{{" not in seed and "}}" not in seed, "Jinja expression in the interest seed"
    assert "lookup(" not in seed, "Ansible lookup (e.g. env var) in the interest seed"


# --- activation and routing --------------------------------------------------

# Each job combines its capability flag with the shared Slack credential gate.
# This keeps one paused job from changing another job's enabled state.


def test_ai_news_and_daily_innovation_share_the_same_slack_gate_suffix() -> None:
    """Each job still gates on the same Slack-credential presence as the
    other direct-cron jobs — only the capability flag in front of it is now
    distinct per job (see the paused-by-default comment above)."""
    direct = {j["name"]: j for j in DEFAULTS["hermes_agent_direct_cron_jobs"]}
    ai_news = direct["{{ hermes_agent_ai_news_cron_name }}"]
    innovation = direct["{{ hermes_agent_daily_innovation_cron_name }}"]
    slack_gate_tokens = (
        "hermes_agent_slack_bot_token", "hermes_agent_slack_app_token", "hermes_agent_slack_home_channel",
    )
    for job in (ai_news, innovation):
        for token in slack_gate_tokens:
            assert token in job["enabled"]
    assert "hermes_agent_ai_news_enabled" in ai_news["enabled"]
    assert "hermes_agent_daily_innovation_enabled" in innovation["enabled"]
    assert "hermes_agent_wiki_enabled" in innovation["enabled"]


def test_ai_news_is_paused_by_default() -> None:
    """Keep the news job disabled until its capability is enabled."""
    assert DEFAULTS["hermes_agent_ai_news_enabled"] is False


def test_the_news_schedule_matches_the_operators_day() -> None:
    """Use four fixed UTC times across the workday rather than a round interval."""
    assert DEFAULTS["hermes_agent_timezone"] == "UTC", (
        "the news schedule below is written in UTC; if the role timezone moves, "
        "these hours must be recomputed rather than inherited"
    )
    hours = sorted(
        int(h) for h in DEFAULTS["hermes_agent_ai_news_cron_schedule"].split()[1].split(",")
    )
    assert hours == [0, 12, 16, 19]


def test_the_innovation_card_reads_the_scouts_finds() -> None:
    """The operator's ask is suggestions informed by news — the innovation card
    is the proposal vehicle, so it must consult the scout's trail."""
    p = DEFAULTS["hermes_agent_daily_innovation_cron_prompt"]
    assert '"ai-news-last"' in p and "ai-news-interests.md" in p


def test_innovation_log_writes_use_the_locked_append_helper() -> None:
    p = DEFAULTS["hermes_agent_daily_innovation_cron_prompt"]
    assert "innovation-log-append.py" in p
    assert "{{ hermes_agent_hermes_home }}/scripts/innovation-log-append.py" in p
    assert "quoted here-document" in p
    assert "Never edit or rewrite the log directly" in p
    assert "if the helper fails, stop and report the failure" in p
    assert "Deploy the innovation-log append helper" in MAIN_TASKS
    assert MAIN_TASKS.index("Deploy the innovation-log append helper") < MAIN_TASKS.index(
        "Direct cron | Plan every job"
    )


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
