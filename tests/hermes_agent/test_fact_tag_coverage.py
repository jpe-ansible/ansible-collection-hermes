"""Fail when a component tag reaches a task that reads a fact its producer does not set under that same tag."""

from __future__ import annotations
import re
from pathlib import Path

import yaml

from _role_files import role_defaults, template_text, walk_tagged_tasks

from _collection_files import role_dir
ROLE = role_dir("hermes_agent")
TASKS = ROLE / "tasks"
COMPONENT_TAGS = (
    "hermes_runtime_install",
    "hermes_patches",
    "hermes_profiles_env",
    "hermes_content_scripts",
    "hermes_nodejs",
    "hermes_crons",
    "hermes_units_gateways",
    "hermes_agent_logging",
    "hermes_delivery_probe",
)

_DEFAULT_GUARD = re.compile(r"\s*(?:\.\w+)*\s*\|\s*default\(")
_DEFINED_GUARD = re.compile(r"\s+is\s+(?:not\s+)?defined\b")


def _walked() -> list[tuple[dict, tuple[str, ...], str]]:
    """Every attributable task in the static tree as (task, effective tags,
    source file), in execution order — the shared traversal, skipping the
    opaque single-listing entries (dynamic includes, foreign import_role)
    whose tasks carry no attributable facts."""
    entries = walk_tagged_tasks(
        yaml.safe_load((TASKS / "main.yml").read_text()) or [],
        TASKS, (), "main.yml", self_tasks_dir=TASKS,
    )
    return [(task, effective, source) for task, effective, source, opaque in entries
            if not opaque]


def _fact_names(task: dict, defaults: dict) -> set[str]:
    """Facts a task sets: set_fact keys (resolving the catalog loop's
    `{{ item.key }}` against its loop source) and register names."""
    names: set[str] = set()
    set_fact = task.get("ansible.builtin.set_fact")
    if isinstance(set_fact, dict):
        for key in set_fact:
            if key == "cacheable":
                continue
            if re.fullmatch(r"\{\{\s*item\.key\s*\}\}", str(key)):
                loop = re.search(r"(\w+)\s*\|\s*dict2items", str(task.get("loop", "")))
                source = defaults.get(loop.group(1)) if loop else None
                if isinstance(source, dict):
                    names.update(source)
                continue
            names.add(key)
    registered = task.get("register")
    if isinstance(registered, str):
        names.add(registered)
    return names


def _reads_text(task: dict) -> str:
    """Everything the task evaluates: its own fields plus the rendered body
    of any role template it deploys (the template's Jinja includes spliced
    in, like the narrowing tests splice task-file imports)."""
    text = yaml.dump(task, default_flow_style=False)
    for src in re.findall(r"src:\s*([\w.\-/]+\.j2)\b", text):
        name = Path(src).name
        if (ROLE / "templates" / name).is_file():
            text += template_text(ROLE, name)
    return text


def _unguarded_reads(text: str, name: str) -> bool:
    """True when the task text references the fact outside a self-guard."""
    for match in re.finditer(r"(?<![\w.])" + re.escape(name) + r"\b", text):
        rest = text[match.end():]
        if _DEFAULT_GUARD.match(rest) or _DEFINED_GUARD.match(rest):
            continue
        return True
    return False


def _runs_under(tags: tuple[str, ...], tag: str) -> bool:
    return "always" in tags or tag in tags


def test_component_tags_set_the_facts_their_tasks_read() -> None:
    defaults = role_defaults(ROLE)
    tree = _walked()
    producers: dict[str, tuple[dict, tuple[str, ...], str]] = {}
    for task, effective, source in tree:
        for name in _fact_names(task, defaults):
            producers.setdefault(name, (task, effective, source))

    failures = []
    # Every task in the tree (the producer itself excluded — reading your own
    # register is not a gap) that reads a fact under a component tag the task
    # setting the fact does not carry.
    for task, effective, source in tree:
        text = _reads_text(task)
        for name in sorted(producers):
            producer, producer_tags, producer_source = producers[name]
            if producer is task or not _unguarded_reads(text, name):
                continue
            for tag in COMPONENT_TAGS:
                if _runs_under(effective, tag) and not _runs_under(producer_tags, tag):
                    failures.append(
                        f"{source}: {task.get('name', '?')!r} reads {name} under "
                        f"{tag}, but its producer {producer.get('name', '?')!r} "
                        f"({producer_source}) runs only under "
                        f"{[t for t in producer_tags if t != 'always']}"
                    )
                    break
    assert not failures, "\n".join(failures)
