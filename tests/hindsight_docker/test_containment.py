"""The managed stop gate must not start Hindsight or destroy its data."""

import jinja2
import pytest
import yaml

from _compose_render import render
from _collection_files import role_dir
ROLE = role_dir("hindsight_docker")


def _tasks(name):
    return yaml.safe_load((ROLE / "tasks" / name).read_text())


def _condition(expression, **values):
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    env.filters["bool"] = lambda value: (
        value if isinstance(value, bool) else str(value).lower() in {"1", "true", "yes", "on"}
    )
    return bool(env.compile_expression(expression)(**values))


def test_stop_preserves_cache_and_never_runs_compose_down():
    tasks = _tasks("contain.yml")
    stop = next(task for task in tasks if "community.docker.docker_compose_v2" in task)
    assert stop["community.docker.docker_compose_v2"]["state"] == "stopped"
    assert stop["when"] == "hindsight_docker_contain_compose.stat.exists"
    assert all("--volumes" not in str(task) and " down" not in str(task) for task in tasks)
    assert all(
        marker not in str(task)
        for task in tasks
        for marker in ("psql", "hindsight-admin", "ansible.builtin.template", "fetch_s3_secret")
    )
    assert any(
        task.get("ansible.builtin.command", {}).get("argv", [])[:2] == ["docker", "ps"]
        for task in tasks
        if isinstance(task.get("ansible.builtin.command"), dict)
    )
    assert any("ansible.builtin.assert" in task for task in tasks)


def test_staging_cannot_start_the_service():
    deploy = _tasks("deploy.yml")
    live = next(task for task in deploy if task.get("community.docker.docker_compose_v2", {}).get("state") == "present")
    stage = next(task for task in deploy if task.get("ansible.builtin.import_tasks") == "stage_stopped.yml")
    for enabled in (False, True):
        assert _condition(live["when"], hindsight_service_enabled=enabled) is enabled
        assert _condition(stage["when"], hindsight_service_enabled=enabled) is (not enabled)
    stage_tasks = _tasks("stage_stopped.yml")
    assert any("create" in str(task.get("ansible.builtin.command", {})) for task in stage_tasks)
    assert any(task.get("ansible.builtin.import_tasks") == "contain.yml" for task in stage_tasks)


@pytest.mark.parametrize("enabled,restart", [(False, "no"), (True, "unless-stopped")])
def test_rendered_restart_policy_tracks_containment(enabled, restart):
    compose = yaml.safe_load(render({"hindsight_service_enabled": enabled}, strict=True))
    assert compose["services"]["hindsight"]["restart"] == restart
    assert compose["services"]["hindsight"]["volumes"] == ["hindsight-cache:/home/hindsight/.cache"]


def test_rendered_worker_and_inference_defaults_are_bounded_per_process():
    env = yaml.safe_load(render(strict=True))["services"]["hindsight"]["environment"]
    assert {
        key: env[key]
        for key in (
            "HINDSIGHT_API_WORKERS",
            "HINDSIGHT_API_WORKER_ENABLED",
            "HINDSIGHT_API_WORKER_MAX_SLOTS",
            "HINDSIGHT_API_WORKER_CONSOLIDATION_RESERVED_SLOTS",
            "HINDSIGHT_API_LLM_MAX_CONCURRENT",
            "HINDSIGHT_API_RETAIN_LLM_MAX_CONCURRENT",
            "HINDSIGHT_API_ENABLE_AUTO_CONSOLIDATION",
            "HINDSIGHT_API_CONSOLIDATION_RECONCILE_INTERVAL_SECONDS",
            "HINDSIGHT_API_MENTAL_MODEL_REFRESH_TICK_SECONDS",
            "HINDSIGHT_API_EMBEDDINGS_LOCAL_FORCE_CPU",
            "HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU",
            "HF_HUB_OFFLINE",
        )
    } == {
        "HINDSIGHT_API_WORKERS": "1",
        "HINDSIGHT_API_WORKER_ENABLED": "true",
        "HINDSIGHT_API_WORKER_MAX_SLOTS": "1",
        "HINDSIGHT_API_WORKER_CONSOLIDATION_RESERVED_SLOTS": "0",
        "HINDSIGHT_API_LLM_MAX_CONCURRENT": "1",
        "HINDSIGHT_API_RETAIN_LLM_MAX_CONCURRENT": "1",
        "HINDSIGHT_API_ENABLE_AUTO_CONSOLIDATION": "false",
        "HINDSIGHT_API_CONSOLIDATION_RECONCILE_INTERVAL_SECONDS": "0",
        "HINDSIGHT_API_MENTAL_MODEL_REFRESH_TICK_SECONDS": "0",
        "HINDSIGHT_API_EMBEDDINGS_LOCAL_FORCE_CPU": "true",
        "HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU": "true",
        "HF_HUB_OFFLINE": "1",
    }
