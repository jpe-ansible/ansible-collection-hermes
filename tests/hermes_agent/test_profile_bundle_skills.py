from __future__ import annotations

import re
from pathlib import Path

import yaml
from jinja2 import Environment
from _role_files import role_defaults

ROLE_ROOT = Path(__file__).resolve().parents[2] / "roles" / "hermes_agent"

BUNDLE_SKILLS = {"dryvist/splunk-monitor", "dryvist/zammad-incidents", "dryvist/github-issues", "mattpocock/to-tickets"}
LOCAL_SKILLS = {"hermes_agent/github-issues-api", "research/llm-wiki"}


def test_bundle_skill_copy_only_takes_skills_the_bundle_ships() -> None:
    # Role-local and install-dir skills have their own copy tasks.
    tasks = yaml.safe_load((ROLE_ROOT / "tasks" / "profiles.yml").read_text())
    task = next(t for t in tasks if t["name"].startswith("Deploy the bundled skills"))
    copy = task["ansible.builtin.copy"]
    skill = "skills/{{ hermes_agent_profile_skill }}/"
    assert copy["src"] == "{{ hermes_agent_bundle_path }}/" + skill
    assert copy["dest"] == "{{ hermes_agent_hermes_home }}/profiles/{{ item.name }}/" + skill
    assert copy["owner"] == copy["group"] == "{{ hermes_agent_user }}"
    assert (copy["mode"], copy["directory_mode"]) == ("0640", "0750")
    environment = Environment()
    environment.tests["match"] = lambda value, pattern: re.match(pattern, value) is not None
    takes = environment.compile_expression(task["when"])
    assert all(takes(hermes_agent_profile_skill=s) for s in BUNDLE_SKILLS)
    assert not any(takes(hermes_agent_profile_skill=s) for s in LOCAL_SKILLS)
    for profile in role_defaults(ROLE_ROOT)["hermes_agent_profiles"]:
        skills = set(profile.get("skills", []))
        assert {s for s in skills if takes(hermes_agent_profile_skill=s)} == skills - LOCAL_SKILLS
        assert skills <= BUNDLE_SKILLS | LOCAL_SKILLS
