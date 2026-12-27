"""Render the Hindsight role with isolated test inputs."""

from __future__ import annotations

import hashlib
import json

import jinja2
import yaml

from _collection_files import role_dir
TEMPLATE_PATH = role_dir("hindsight_docker") / "templates/docker-compose.yml.j2"
ROLE_DEFAULTS = yaml.safe_load(
    (role_dir("hindsight_docker") / "defaults/main.yml").read_text()
)

DEFAULT_CONTEXT = {
    **ROLE_DEFAULTS,
    "hindsight_service_enabled": False,
    "hindsight_docker_api_port": 8888,
    "hindsight_docker_cp_port": 9999,
    "hindsight_docker_db_url": "fixture-database-url",
    "hindsight_docker_llm_base_url": "fixture-router",
    "hindsight_docker_llm_model": "fixture-model",
    "hindsight_docker_retain_llm_model": "fixture-model",
    "hindsight_docker_llm_api_key": "sk-hindsight-test",
    "hindsight_docker_llm_initial_backoff": ROLE_DEFAULTS["hindsight_docker_retain_llm_initial_backoff"],
    "hindsight_docker_llm_max_backoff": ROLE_DEFAULTS["hindsight_docker_retain_llm_max_backoff"],
    "hindsight_docker_worker_id": "fixture-worker",
    "hindsight_docker_cp_access_key": "test-cp-key",
    "hindsight_docker_api_key": "test-hindsight-api-key",
    "hindsight_docker_otel_endpoint": "fixture-telemetry",
    "hindsight_docker_otel_resource_attributes": "service.name=hindsight-test",
}


def render(
    context: dict | None = None,
    *,
    include_api_key: bool = True,
    strict: bool = False,
) -> str:
    env = jinja2.Environment(
        trim_blocks=True,
        lstrip_blocks=False,
        undefined=jinja2.StrictUndefined if strict else jinja2.Undefined,
    )
    env.filters["string"] = str
    env.filters["lower"] = str.lower
    env.filters["to_json"] = json.dumps
    env.filters["hash"] = lambda value, algorithm: hashlib.new(algorithm, value.encode()).hexdigest()
    env.filters["bool"] = lambda value: (
        value if isinstance(value, bool) else str(value).lower() in {"1", "true", "yes", "on"}
    )
    template = env.from_string(TEMPLATE_PATH.read_text())
    render_context = {**DEFAULT_CONTEXT, **(context or {})}
    if not include_api_key:
        render_context.pop("hindsight_docker_api_key", None)
    return template.render(**render_context)


def env_line(rendered: str, key: str) -> str:
    for line in rendered.splitlines():
        stripped = line.strip()
        if stripped.startswith(f"{key}:"):
            return stripped
    raise AssertionError(f"{key} not found in rendered compose:\n{rendered}")
