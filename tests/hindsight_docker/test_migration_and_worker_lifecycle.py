"""Hindsight readiness checks for migration and worker lifecycle.

This covers stale-worker decommission, explicit wall-clock timeouts, the
single-sourced database URL, and the playbook wiring that imports both. The
pre-migration backup and pending-gate behavior lives in
test_run_db_migration_pending.py to stay under the per-file token limit.
"""

from __future__ import annotations

import sys

import yaml

from _compose_render import DEFAULT_CONTEXT, ROLE_DEFAULTS, env_line, render
from _collection_files import role_dir
ROLE_ROOT = role_dir("hindsight_docker")

sys.path.insert(0, str(ROLE_ROOT.parents[1] / "plugins/filter"))
from hindsight_stale_workers import hindsight_stale_worker_ids  # noqa: E402


def _load_role_tasks(name: str) -> list[dict]:
    return yaml.safe_load((ROLE_ROOT / "tasks" / name).read_text())


def test_migrations_on_startup_defaults_off_in_compose() -> None:
    rendered = render()
    assert '"false"' in env_line(rendered, "HINDSIGHT_API_RUN_MIGRATIONS_ON_STARTUP")


def test_wall_clock_timeouts_render_explicitly_and_below_upstream_defaults() -> None:
    rendered = render()
    for env_name, default_name in (
        ("HINDSIGHT_API_RETAIN_WALL_TIMEOUT", "hindsight_docker_retain_wall_timeout"),
        (
            "HINDSIGHT_API_CONSOLIDATION_WALL_TIMEOUT",
            "hindsight_docker_consolidation_wall_timeout",
        ),
        ("HINDSIGHT_API_REFLECT_WALL_TIMEOUT", "hindsight_docker_reflect_wall_timeout"),
    ):
        assert env_line(rendered, env_name).endswith(f'"{ROLE_DEFAULTS[default_name]}"')
    assert "HINDSIGHT_API_REFRESH_MENTAL_MODEL_WALL_TIMEOUT" not in rendered
    assert "hindsight_docker_refresh_mental_model_wall_timeout" not in ROLE_DEFAULTS
    for name, value in (
        ("HINDSIGHT_API_RETAIN_WALL_TIMEOUT", ROLE_DEFAULTS["hindsight_docker_retain_wall_timeout"]),
        (
            "HINDSIGHT_API_CONSOLIDATION_WALL_TIMEOUT",
            ROLE_DEFAULTS["hindsight_docker_consolidation_wall_timeout"],
        ),
    ):
        assert value < 3600 if "RETAIN" in name else value < 7200


def test_database_url_is_single_sourced_not_rebuilt_in_the_template() -> None:
    # The compose template must interpolate hindsight_docker_db_url as a
    # whole, never rebuild the DSN from the individual db_user/password/
    # host/port/name parts (those still exist as the inputs db_url is
    # composed from in defaults/main.yml, but the template itself must not
    # duplicate that composition — one source, per the org's
    # one-base-variable-per-consumer rule).
    template_source = (ROLE_ROOT / "templates/docker-compose.yml.j2").read_text()
    assert "hindsight_docker_db_url" in template_source
    assert "hindsight_docker_db_user }}:{{ hindsight_docker_db_password" not in template_source
    rendered = render()
    assert DEFAULT_CONTEXT["hindsight_docker_db_url"] in env_line(rendered, "HINDSIGHT_API_DATABASE_URL")


def test_defaults_derive_db_url_from_the_same_parts_the_template_used_to_inline() -> None:
    defaults_source = (ROLE_ROOT / "defaults/main.yml").read_text()
    assert "hindsight_docker_db_url" in defaults_source
    # Derived, not a second hand-typed literal: every part still feeds it.
    for part in (
        "hindsight_docker_db_user",
        "hindsight_docker_db_password",
        "hindsight_docker_db_host",
        "hindsight_docker_db_port",
        "hindsight_docker_db_name",
    ):
        assert part in defaults_source.split("hindsight_docker_db_url:")[1].split("\n\n")[0]


def test_compose_template_sources_vector_extension_from_the_shared_var() -> None:
    # run-db-migration reconciles vector/text-search indexes against
    # HINDSIGHT_API_VECTOR_EXTENSION — a literal here and a different literal
    # (or var) in the migration task would silently disagree.
    template_source = (ROLE_ROOT / "templates/docker-compose.yml.j2").read_text()
    assert "HINDSIGHT_API_VECTOR_EXTENSION: \"{{ hindsight_docker_vector_extension }}\"" in template_source
    rendered = render()
    assert env_line(rendered, "HINDSIGHT_API_VECTOR_EXTENSION").endswith('"pgvector"')


def test_decommission_task_uses_the_dead_signal_filter_and_diffs_against_inventory() -> None:
    tasks = _load_role_tasks("decommission_stale_workers.yml")
    fact = next(t for t in tasks if t["name"].startswith("Determine worker ids"))
    expr = fact["ansible.builtin.set_fact"]["hindsight_docker_stale_worker_ids"]
    assert "hindsight_stale_worker_ids(groups['hindsight_group']" in "".join(expr.split())
    assert "hindsight_docker_worker_dead_threshold_seconds" in expr

    listing = next(t for t in tasks if t["name"].startswith("List Hindsight workers"))
    list_argv = listing["ansible.builtin.command"]["argv"]
    assert "HINDSIGHT_API_DATABASE_URL" in list_argv
    assert not any("hindsight_docker_db_url" in a for a in list_argv)
    assert listing["environment"] == {"HINDSIGHT_API_DATABASE_URL": "{{ hindsight_docker_db_url }}"}
    # S4: output can carry the DSN on a connection error, so it's withheld —
    # a follow-up rc-only assert keeps a real failure visible regardless.
    assert listing["no_log"] is True
    assert listing["failed_when"] is False

    decommission = next(t for t in tasks if t["name"].startswith("Decommission worker ids"))
    argv = decommission["ansible.builtin.command"]["argv"]
    # Singular, per-id decommission-worker only — decommission-workers
    # (plural) releases every worker unconditionally, including live ones.
    assert argv[-3:] == ["decommission-worker", "{{ item }}", "--yes"]
    assert "HINDSIGHT_API_DATABASE_URL" in argv
    assert not any("hindsight_docker_db_url" in a for a in argv)
    assert decommission["environment"] == {"HINDSIGHT_API_DATABASE_URL": "{{ hindsight_docker_db_url }}"}
    assert decommission["loop"] == "{{ hindsight_docker_stale_worker_ids | default([]) }}"
    assert decommission["no_log"] is True
    assert decommission["failed_when"] is False

    follow_up = next(t for t in tasks if t["name"].startswith("Fail loudly if any decommission"))
    assert follow_up["ansible.builtin.assert"]["that"] == ["item.rc == 0"]
    assert follow_up["loop"] == "{{ hindsight_docker_decommission_result.results | default([]) }}"


def test_stale_worker_filter_renders_from_the_real_task_expression() -> None:
    # Literal render of the YAML task's own Jinja expression (not a re-typed
    # copy), with the filter registered exactly as Ansible would load it.
    import jinja2

    tasks = _load_role_tasks("decommission_stale_workers.yml")
    fact = next(t for t in tasks if t["name"].startswith("Determine worker ids"))
    expr = fact["ansible.builtin.set_fact"]["hindsight_docker_stale_worker_ids"]

    env = jinja2.Environment()
    env.filters["jacobpevans.hermes.hindsight_stale_worker_ids"] = hindsight_stale_worker_ids
    template = env.from_string(expr)

    rendered = template.render(
        hindsight_docker_worker_status={
            "stdout": (
                "Processing tasks across 1 worker(s):\n\n"
                "Worker: absent-and-dead (1 task(s))\n"
                "  cccccccc  consolidation        bank=demo  running=2:10:00  last_update=2:10:00 ago\n\n"
            )
        },
        groups={"hindsight_group": []},
        hindsight_docker_worker_dead_threshold_seconds=4800,
    )
    assert rendered == "['absent-and-dead']"
