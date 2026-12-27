from _collection_files import role_dir
WATCHDOG = role_dir("hermes_agent") / "templates" / "hermes-brain-watchdog.sh.j2"


def test_watchdog_reports_command_outcomes_not_only_desired_count() -> None:
    watchdog = WATCHDOG.read_text()

    assert "CRON_SUCCEEDED=0" in watchdog
    assert "CRON_FAILED=0" in watchdog
    assert "succeeded=${CRON_SUCCEEDED} failed=${CRON_FAILED}" in watchdog
    assert "does not verify Kanban queue health" in watchdog
