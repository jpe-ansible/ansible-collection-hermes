"""A converge names each active cron job whose provider its Hermes home does not define."""

import sys
from pathlib import Path
from types import ModuleType

from _role_files import role_defaults, role_tasks

ROLE = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"


def _scan(monkeypatch, capsys, providers, jobs) -> list[str]:
    cron_jobs, config = ModuleType("cron.jobs"), ModuleType("hermes_cli.config")
    cron_jobs.list_jobs = lambda: jobs
    config.load_config_readonly = lambda: {"custom_providers": providers}
    for name, module in {
        "cron": ModuleType("cron"),
        "cron.jobs": cron_jobs,
        "hermes_cli": ModuleType("hermes_cli"),
        "hermes_cli.config": config,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    exec(role_defaults(ROLE)["hermes_agent_cron_unknown_provider_scan"], {})  # noqa: S102
    return capsys.readouterr().out.split()


def test_only_a_job_on_a_missing_custom_provider_is_named(monkeypatch, capsys):
    jobs = [
        {"name": "kept", "provider": "custom:hermes-cron-kept"},
        {"name": "orphan", "provider": "custom:hermes-cron-orphan"},
        {"name": "builtin", "provider": "openrouter"},
        {"name": "script", "provider": None},
    ]
    assert _scan(monkeypatch, capsys, [{"name": "hermes-cron-kept"}], jobs) == ["orphan"]
    assert _scan(monkeypatch, capsys, None, jobs) == ["kept", "orphan"]


def test_the_check_covers_every_home_after_the_jobs_are_reconciled():
    tasks = role_tasks(ROLE, "cron_reconcile.yml")
    names = [task.get("name") for task in tasks]
    read = names.index("Read active cron jobs whose provider is not configured")
    assert tasks[read]["loop"] == "{{ hermes_agent_direct_existing_homes }}"
    assert names[read + 1] == "Assert every active cron job has a configured provider"
    assert "Direct cron | Fail when a wanted job's home has no job list" in names[:read]
