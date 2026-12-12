"""Restart-safe cron dispatch needs a user D-Bus session.

The role enables lingering and orders the gateway after the user manager so
transient cron workers can run and survive gateway restarts.
"""

from __future__ import annotations

from pathlib import Path

from _role_files import render_hermes_runtime_unit, role_tasks_text

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"
TASKS = role_tasks_text(ROLE)
GATEWAY_UNIT = render_hermes_runtime_unit(ROLE, "hermes-gateway.service.j2")


def test_linger_is_enabled_for_the_hermes_user() -> None:
    assert "loginctl enable-linger" in TASKS, (
        "restart-safe cron dispatch needs a user D-Bus session; "
        "nothing enables systemd lingering for the hermes user"
    )


def test_linger_task_is_idempotent() -> None:
    """A bare `loginctl enable-linger` command with no `creates:`/`changed_when:`
    reports changed on every converge — cheap to get right, easy to regress.
    """
    task_block = TASKS.split("Enable systemd user lingering", 1)[1].split("- name:", 1)[0]
    assert "creates:" in task_block, (
        "loginctl enable-linger task has no creates: guard — reports changed every run"
    )


def test_linger_state_marker_matches_reality() -> None:
    """`loginctl enable-linger <user>` writes /var/lib/systemd/linger/<user> —
    pin the exact path so a typo'd `creates:` silently defeats the idempotency
    guard (the task would then run, and report changed, every converge).
    """
    task_block = TASKS.split("Enable systemd user lingering", 1)[1].split("- name:", 1)[0]
    assert "/var/lib/systemd/linger/{{ hermes_agent_user }}" in task_block


def test_gateway_unit_orders_after_the_user_session() -> None:
    """Linger alone only takes effect from the NEXT boot / login manager
    start; without ordering, a cold boot can still start the gateway before
    user@<uid>.service is up.
    """
    assert "After=user@1001.service" in GATEWAY_UNIT
    assert "Wants=user@1001.service" in GATEWAY_UNIT


def test_hermes_agent_uid_is_derived_not_hardcoded() -> None:
    """The uid must come from a live getent lookup, not a guessed literal —
    a hardcoded 999/1000 silently mis-orders the unit on any guest where the
    hermes user happens to land on a different uid.
    """
    assert "ansible.builtin.getent" in TASKS
    assert "database: passwd" in TASKS
    assert "hermes_agent_uid" in TASKS
    assert "set_fact" in TASKS
