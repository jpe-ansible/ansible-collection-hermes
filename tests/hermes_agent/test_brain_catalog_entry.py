"""The brain selector rejects an unknown route group."""

from __future__ import annotations

import ast

import pytest
from jinja2 import Environment, StrictUndefined, UndefinedError
from _role_files import role_defaults
from _collection_files import role_dir
ROLE = role_dir("hermes_agent")


def _render_brain_entry(brain: str, registry: list[dict]) -> dict:
    defaults = role_defaults(ROLE)
    catalog = [
        {"name": e["client_model_id"], "context_window": 1000 + i, "max_output_tokens": 100 + i}
        for i, e in enumerate(registry)
    ]
    ctx = {
        "hermes_brain_model": brain,
        "llm_model_catalog_models": catalog,
        "llm_router_registry_enabled": [e for e in registry if e.get("enabled")],
    }
    rendered = Environment(autoescape=False, undefined=StrictUndefined).from_string(  # noqa: S701
        defaults["hermes_agent_brain_catalog_entry"]
    ).render(ctx)
    return ast.literal_eval(rendered)


def test_a_name_that_is_not_a_route_group_does_not_resolve() -> None:
    with pytest.raises(UndefinedError, match="No first item"):
        _render_brain_entry("not-a-capability", [
            {"enabled": True, "route_group": "known", "client_model_id": "fixture"},
            {"enabled": False, "route_group": "not-a-capability", "client_model_id": "disabled"},
        ])
