"""The dashboard build uses Hermes PM's frontend toolchain."""

from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
TASKS_FILE = REPO / "roles" / "hermes_agent" / "tasks" / "dashboard_build.yml"


def test_dashboard_build_uses_hermes_managed_node_and_pnpm() -> None:
    tasks = yaml.safe_load(TASKS_FILE.read_text())
    resolve_environment = next(
        task
        for task in tasks
        if task["name"] == "Resolve the Hermes-managed dashboard build environment"
    )
    build = next(
        task
        for task in tasks
        if task["name"] == "Build the Hermes dashboard frontend bundle"
    )

    assert resolve_environment["ansible.builtin.command"]["argv"] == "{{ [hermes_agent_bin] + hermes_agent_cli_profile_args + ['pm', 'env', 'pnpm'] }}"
    assert resolve_environment["environment"] == {
        "HERMES_HOME": "{{ hermes_agent_hermes_home }}"
    }
    assert resolve_environment["changed_when"] is False
    assert resolve_environment["check_mode"] is False

    command = build["ansible.builtin.command"]
    assert command["argv"] == [
        "node",
        "scripts/build/web.mjs",
        "--source",
        "{{ hermes_agent_install_dir }}",
        "--icons",
        "{{ hermes_agent_install_dir }}",
        "--out",
        "{{ hermes_agent_web_dist }}",
    ]
    assert command["chdir"] == "{{ hermes_agent_install_dir }}"
    assert build["environment"] == {
        "HERMES_HOME": "{{ hermes_agent_hermes_home }}",
        "PATH": "{{ (hermes_agent_pm_build_environment.stdout | from_json).PATH ~ ':' ~ hermes_agent_system_path }}",
    }
    assert "omit if hermes_agent_install is changed" in command["creates"]
    assert build["notify"] == "Restart hermes-dashboard"


def test_webapp_build_uses_the_native_cli_and_service_owned_bundle() -> None:
    webapp_tasks = yaml.safe_load((TASKS_FILE.parent / "webapp_build.yml").read_text())
    build = next(task for task in webapp_tasks if task["name"] == "Build the Hermes Webapp renderer")
    ownership = next(
        task for task in webapp_tasks
        if task["name"] == "Set Webapp renderer ownership for the Hermes service user"
    )

    assert build["ansible.builtin.command"]["argv"] == "{{ [hermes_agent_bin] + hermes_agent_cli_profile_args + ['webapp', '--build-only'] }}"
    assert build["environment"] == {"HERMES_HOME": "{{ hermes_agent_hermes_home }}"}
    assert build["become"] is True
    assert build["changed_when"] == "'renderer built' in hermes_agent_webapp_build.stdout"
    assert build["async"] == 900
    assert build["poll"] == 15

    file_task = ownership["ansible.builtin.file"]
    assert file_task["path"] == "{{ hermes_agent_install_dir }}/apps/desktop/dist-webapp"
    assert file_task["owner"] == "{{ hermes_agent_user }}"
    assert file_task["group"] == "{{ hermes_agent_user }}"
    assert file_task["recurse"] is True

    main_tasks = yaml.safe_load((TASKS_FILE.parent / "main.yml").read_text())
    setup_index = next(
        index for index, task in enumerate(main_tasks)
        if task.get("name") == "Venv extras (OTEL patch, Slack platform, web-search backend) and the runtime user"
    )
    build_index = next(
        index for index, task in enumerate(main_tasks)
        if task.get("name") == "Build the Webapp bundle"
    )
    build_import = main_tasks[build_index]
    assert setup_index < build_index
    assert build_import["ansible.builtin.import_tasks"] == "webapp_build.yml"
    assert build_import["environment"] == "{{ hermes_agent_guest_environment }}"
    assert build_import["when"] == "hermes_agent_webapp_enabled | bool and not ansible_check_mode"
