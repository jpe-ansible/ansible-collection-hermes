"""Safety contract for the Hermes brain watchdog: probe deadline, saturation classification, and fleet reconcile."""

import re

from _brain_watchdog_shared import DEFAULTS, ROLE, WATCHDOG


def test_saturation_is_classified_busy_not_down() -> None:
    """Rate limits and probe timeouts both count as busy."""
    assert '[[ "${code}" == "429" ]] && { printf \'busy\'; return; }' in WATCHDOG
    assert "(( rc == 28 )) && { printf 'busy'; return; }" in WATCHDOG
    assert "busy=$(( busy + 1 ))" in WATCHDOG


def test_non_timeout_curl_failures_still_classify_down() -> None:
    """Every curl failure except a timeout counts as down."""
    probe_fn = WATCHDOG.split("probe_state() {", 1)[1].split("\n}\n", 1)[0]
    assert (
        "if (( rc != 0 )); then\n"
        "    (( rc == 28 )) && { printf 'busy'; return; }\n"
    ) in probe_fn
    assert (
        "    logger -t hermes-brain-watchdog \"probe down: curl rc=${rc}\"\n"
        "    printf 'down'; return\n"
        "  fi" in probe_fn
    ), "a non-28 curl failure must fall through to printf 'down', not busy"


def test_busy_does_not_touch_the_down_or_up_streak() -> None:
    """Busy is neither evidence of failure nor evidence of recovery.

    If busy decremented the streak it would still pause the fleet, just slower.
    If it incremented it, a saturated brain would fake a recovery it never made.
    The busy branch must therefore leave `streak` alone entirely.
    """
    branch = WATCHDOG.split("  busy)", 1)[1].split("  *)", 1)[0]
    # Comments in this branch legitimately discuss streak/edges; assert on the
    # executable lines only, or the test pins prose instead of behaviour.
    code = "\n".join(
        line for line in branch.splitlines() if not line.lstrip().startswith("#")
    )
    assert "streak=" not in code, (
        "the busy branch must not assign streak — it is neither a failure nor a recovery"
    )
    assert "cron_do" not in code, "busy must never pause or resume the fleet"
    assert "handle_edge" not in code, "busy must never fire an alert edge"
    assert "hc_ping" not in code, (
        "busy must not ping the deadman — nothing proved the brain can generate"
    )


def test_a_paused_fleet_is_reconciled_not_only_edge_resumed() -> None:
    """A healthy probe resumes seeded jobs even without a state transition."""
    assert "reconcile_fleet" in WATCHDOG, "a healthy brain must converge the fleet to running"
    # It must run on the healthy path when NO edge fired — that is the stuck case.
    up_branch = WATCHDOG.split("  up)", 1)[1].split("  busy)", 1)[0]
    assert "reconcile_fleet" in up_branch
    assert "else" in up_branch, "reconcile must run when the up-edge branch did NOT fire"


def test_reconcile_is_silent_and_only_touches_the_seeded_fleet() -> None:
    """Record reconciliation locally without paging or changing unrelated jobs."""
    body = WATCHDOG.split("reconcile_fleet() {", 1)[1].split("\n}", 1)[0]
    assert "SEEDED_JOBS" in body, "reconcile must be scoped to the fleet the watchdog owns"
    assert "logger" in body, "reconcile must leave an audit trail"
    for noisy in ("slack_post", "ntfy", "handle_edge"):
        assert noisy not in body, f"reconcile must not {noisy}"


def test_reconcile_cannot_be_disabled_by_default() -> None:
    match = re.search(
        r"^hermes_agent_brain_watchdog_reconcile_paused:\s*(\w+)", DEFAULTS, re.M
    )
    assert match is not None, "the reconcile toggle must exist as a role default"
    assert match.group(1) == "true"


def test_the_converge_resume_claim_is_not_reintroduced() -> None:
    """Only the watchdog resumes paused jobs."""
    tasks = (ROLE / "tasks" / "main.yml").read_text()
    assert "cron resume" not in tasks.replace("# ", ""), (
        "if a real `cron resume` task was added, update this test and the watchdog comment"
    )
    assert "converge re-resumes" not in WATCHDOG
