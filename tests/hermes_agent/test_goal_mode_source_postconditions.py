from __future__ import annotations

from conftest import (
    _combined_assert_task,
    _task,
)


def test_installed_source_postconditions_fail_closed() -> None:
    read_task = _task("Read installed Hermes pinned-source patches")
    assert "ansible.builtin.slurp" in read_task
    assert read_task["register"] == "hermes_agent_goal_mode_sources"
    # The assert task indexes results[] positionally, so the slurp order is
    # load-bearing: a file inserted anywhere but the end silently re-points
    # every later assertion at the wrong source.
    assert [path.split("}}/")[-1] for path in read_task["loop"]] == [
        "tools/kanban_tools.py",
        "hermes_cli/kanban_db.py",
        "hermes_cli/goals.py",
        "agent/conversation_loop.py",
        "agent/auxiliary_client.py",
        "agent/context_compressor.py",
        "cron/scheduler.py",
        "run_agent.py",
        "hermes_cli/main.py",
        "hermes_cli/kanban_db_dispatch.py",
        "agent/turn_iteration_prep.py",
        "agent/turn_truncation.py",
        "cron/scheduler_bookkeeping.py",
        "gateway/session_kanban.py",
    ]

    assert_task = _combined_assert_task()
    conditions = " ".join(assert_task["ansible.builtin.assert"]["that"])
    assert "verdict, reason, _, _, transport_failed = judge_goal(" in conditions
    assert any(
        "goal judge unavailable:" in condition
        and ".count(" in condition
        and ") == 2" in condition
        for condition in assert_task["ansible.builtin.assert"]["that"]
    )
    # The timeout comes from auxiliary.goal_judge.timeout in config, so the
    # combined assertion must not carry a patched constant condition.
    assert "DEFAULT_JUDGE_TIMEOUT =" not in conditions
    assert "SELECT id, status FROM tasks" in conditions
    assert (
        'if goal_mode and row["status"] in ("triage", "todo", "scheduled", '
        '"ready", "blocked", "review"):'
        in conditions
    )
    assert "goal_max_turns = COALESCE(?, goal_max_turns)" in conditions
    # Upstream handles the worker-spawn "--quiet" option natively, so its
    # owner-side behavior is checked against installed source in patches_verify.yml.
    assert "WHERE id = ? AND status IN" in conditions
    assert "_TRANSIENT_RETRY_BACKOFF_BASE = 15.0" in conditions
    assert "failure.verdict.status_code == 429 and failure.verdict.retryable" in conditions
    assert "for idx in range(end - 1, start - 1, -1):" in conditions
    assert "_cron_markup_guard(job, output_file," in conditions
    # Script-declared failures use the explicit marker and the upstream
    # for_failure lane, independently of the runner success flag.
    assert "job, deliver_content, _cron_declared_failure = _cron_route(job, deliver_content)" in conditions
    assert "for_failure=not d.success or _cron_declared_failure," in conditions
    # Output-validity guard: wraps the markup guard's call, so it must be
    # present and wired to the actual delivery-content assignment.
    assert "def _cron_output_validity_guard(job, output_file, content, success):" in conditions
    assert "deliver_content = _cron_output_validity_guard(" in conditions
    assert (
        "job, output_file, _cron_markup_guard(job, output_file, final_response"
        in conditions
    )
    assert "if _is_cron_silence_response(text):" in conditions
    assert "def _is_cron_silence_response(text: str) -> bool:" in conditions
    # The message and the retry rule are asserted as a pair: the message tells
    # the operator the card will be retried, so it must not be able to land
    # while the forced first-failure give-up is still in the source.
    assert (
        "without a terminal kanban call counts as failed no"
        in conditions
    )
    assert "failure_limit=1 if is_systemic else None," in conditions
    assert "if _transport_failed:" in conditions
    assert "blocked_judge_unreachable" in conditions
    # The upstream sentinel producer must stay pinned: reworded upstream, the
    # guard would silently never fire.
    assert (
        'return "continue", f"judge error: {type(exc).__name__}", False, None, True'
        in conditions
    )
    assert any(
        "judge_failures = 0" in condition
        and ".count(" in condition
        and ") == 2" in condition
        for condition in assert_task["ansible.builtin.assert"]["that"]
    )
    # v0.22.5: both retry ladders go through boosted_output_cap() in
    # turn_truncation.py, which carries the configured-ceiling substitution;
    # the length-continuation caller must still route through it.
    assert (
        "'boost = min(max(base * (2 ** n), requested_cap or 0), agent.max_tokens'"
        in conditions
    )
    assert "'boosted_output_cap(' in hermes_agent_turn_iteration_prep_source" in conditions
    assert 'resolved_provider != "custom"' in conditions
    assert "update the pinned-source patches" in assert_task["ansible.builtin.assert"][
        "fail_msg"
    ]


def test_cron_cli_exit_code_condition_covers_the_retired_patch() -> None:
    """The role relies on the upstream cron CLI to propagate command status.

    This check pins the source condition that distinguishes handled failures
    from successful cron commands.
    """
    conditions = [
        c
        for c in _task(
            "Assert upstream still supplies the behavior these retired patches used to add"
        )["ansible.builtin.assert"]["that"]
        if "hermes_agent_cli_main_source" in c
    ]
    assert conditions, "no assertion covers the cron CLI exit code"
    assert any("forward_return=True" in c for c in conditions)
