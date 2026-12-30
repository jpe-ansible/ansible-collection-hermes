"""The plan index covers every job, also those the agent does not want."""

from test_cron_reconcile_batching import HOME, SPLUNK_ADMIN, _load, _named, _value


def test_plan_index_keeps_a_wanted_entry_and_finds_an_installed_unwanted_job():
    entry = {"wanted": True, "installed": False}
    index = _named(_load("reconcile_direct_cron_plan.yml"), "Direct cron | Index the plan by job name")
    plan = _value(
        index["ansible.builtin.set_fact"]["hermes_agent_direct_plan"],
        hermes_agent_direct_plan_raw={"results": [
            {"item": {"name": "ours"}, "ansible_facts": {"hermes_agent_direct_plan_entry": entry}},
            {"item": {"name": "job-a", "hermes_home": SPLUNK_ADMIN}, "skipped": True},
            {"item": {"name": "job-b"}, "skipped": True},
        ]},
        hermes_agent_direct_cron_lists={HOME: "  Name: job-bc\n", SPLUNK_ADMIN: "  Name: job-a\n"},
        hermes_agent_hermes_home=HOME,
    )
    unwanted = {"wanted": False, "guard": False, "changed": False}
    assert plan == {"ours": entry, "job-a": unwanted | {"installed": True}, "job-b": unwanted | {"installed": False}}
