"""Verify the retain model and request limits in the rendered service."""

from __future__ import annotations

import json

import yaml
from _compose_render import env_line, render
from _collection_files import role_dir
TEMPLATE_PATH = role_dir("hindsight_docker") / "templates/docker-compose.yml.j2"


def test_retain_scope_limits_each_process_to_one_in_flight_extraction() -> None:
    rendered = render()
    assert '"1"' in env_line(rendered, "HINDSIGHT_API_RETAIN_LLM_MAX_CONCURRENT")


def test_background_llm_timeouts_accept_the_tier_2_wait_and_execution_budget() -> None:
    rendered = render({
        "hindsight_docker_retain_llm_timeout": 45000,
        "hindsight_docker_consolidation_llm_timeout": 45000,
    })
    for name in ("RETAIN", "CONSOLIDATION"):
        assert '"45000"' in env_line(rendered, f"HINDSIGHT_API_{name}_LLM_TIMEOUT")


def test_base_scope_is_bounded_like_retain() -> None:
    rendered = render()
    assert '"1"' in env_line(rendered, "HINDSIGHT_API_LLM_MAX_CONCURRENT")
    assert '"1"' in env_line(rendered, "HINDSIGHT_API_LLM_MAX_RETRIES")
    assert '"1"' in env_line(rendered, "HINDSIGHT_API_CONSOLIDATION_LLM_PARALLELISM")


def test_no_master_key_variable_reaches_the_compose_render() -> None:
    # The template only ever interpolates hindsight_docker_llm_api_key.
    assert "ai_orchestration_model_api_key" not in TEMPLATE_PATH.read_text()
    rendered = render({"hindsight_docker_llm_api_key": "sk-hindsight-test"})
    assert "sk-hindsight-test" in env_line(rendered, "HINDSIGHT_API_LLM_API_KEY")


def test_defaults_carry_no_master_key_fallback() -> None:
    # hindsight_docker_llm_api_key must resolve only to the dedicated
    # per-caller key (or the HINDSIGHT_LLM_API_KEY env override) and fail
    # loudly via `mandatory()` when neither is set -- never fall through to
    # the shared router credential.
    defaults = (role_dir("hindsight_docker") / "defaults/main.yml").read_text()
    assert "ai_orchestration_model_api_key" not in defaults
    assert "hindsight_docker_llm_api_key" in defaults
    assert "mandatory(" in defaults


def test_llm_requests_switch_thinking_off_for_the_base_and_retain_scopes() -> None:
    rendered = render()
    expected = {"chat_template_kwargs": {"enable_thinking": False}}
    for key in ("HINDSIGHT_API_LLM_EXTRA_BODY", "HINDSIGHT_API_RETAIN_LLM_EXTRA_BODY"):
        value = env_line(rendered, key).split(":", 1)[1].strip()
        assert json.loads(yaml.safe_load(value)) == expected
