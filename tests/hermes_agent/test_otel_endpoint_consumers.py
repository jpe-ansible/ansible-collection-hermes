"""ai_orchestration_otel_endpoint reaches every consumer that exports to it."""

from __future__ import annotations

import pytest

from _role_files import template_text
from _shell_harness_shared import ROLES, defaults_of, render

SENTINEL = "http://otel-sentinel.test.invalid:4318"

CONSUMERS = [
    pytest.param(
        "hindsight_docker", "docker-compose.yml.j2", "hindsight_docker_otel_endpoint", id="hindsight_docker"
    ),
]


@pytest.mark.parametrize(("role", "template", "default"), CONSUMERS)
def test_consumer_carries_the_orchestration_endpoint(role: str, template: str, default: str | None) -> None:
    defaults = defaults_of(role)
    context = {
        **defaults,
        "ansible_managed": "test render",
        "ai_orchestration_otel_endpoint": SENTINEL,
    }
    if default is not None:
        context[default] = render(defaults[default], {"ai_orchestration_otel_endpoint": SENTINEL})
    rendered = render(template_text(ROLES / role, template), context, lenient=True)
    assert SENTINEL in rendered, f"{role}/{template} does not carry ai_orchestration_otel_endpoint"
