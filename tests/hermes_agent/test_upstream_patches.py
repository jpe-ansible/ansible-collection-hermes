"""The pinned-source patches apply, unchanged, to the pinned upstream release, and a second run changes nothing."""
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml
from ansible import constants

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[1]
UPSTREAM = "https://github.com/NousResearch/hermes-agent"


def test_the_patches_apply_to_the_pinned_release(tmp_path):
    pins = yaml.safe_load((ROOT / "roles/hermes_agent/defaults/main/10-installer-and-bundles.yml").read_text())
    checkout = tmp_path / "hermes-agent"
    tag = f"v{pins['hermes_agent_version']}"
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", tag, UPSTREAM, str(checkout)], check=True)

    # The patches call this collection's filters by their full names.
    namespace = tmp_path / "collections/ansible_collections/jacobpevans"
    namespace.mkdir(parents=True)
    (namespace / "hermes").symlink_to(ROOT)
    collections = os.pathsep.join([str(tmp_path / "collections"), *constants.COLLECTIONS_PATHS])

    def apply():
        return subprocess.run(
            [sys.executable, "-m", "ansible", "playbook",
             "-i", str(TESTS / "upstream_patch_inventory.yml"), str(TESTS / "upstream_patch_apply.yml"),
             "-e", f"hermes_agent_install_dir={checkout}", "-e", f"hermes_agent_venv={checkout}/.no-venv"],
            env={**os.environ, "ANSIBLE_ROLES_PATH": str(ROOT / "roles"), "ANSIBLE_NOCOLOR": "1",
                 "ANSIBLE_COLLECTIONS_PATH": collections},
            capture_output=True, text=True, check=False)

    first = apply()
    assert first.returncode == 0, first.stdout[-4000:] + first.stderr[-2000:]
    second = apply()
    assert second.returncode == 0, second.stdout[-4000:] + second.stderr[-2000:]
    assert re.search(r"changed=0 +unreachable=0 +failed=0 ", second.stdout), second.stdout[-4000:]
