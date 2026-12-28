"""Exercise the production fail-closed profile guard on local fixture homes."""
import os
import re
import subprocess
import sys

import pytest
import yaml

from _collection_files import role_dir

ROLE = role_dir("hermes_agent")


def _prepare(profiles, state):
    profiles.parent.mkdir(parents=True)
    if state != 'missing':
        profiles.mkdir()
    if state in ['inherited', 'hidden']:
        (profiles / ('.restored' if state == 'hidden' else 'restored')).mkdir()
    if state == 'symlink':
        (profiles / 'restored').symlink_to(profiles.parent / 'missing-profile')
    if state == 'root-link':
        profiles.rmdir()
        profiles.symlink_to(profiles.parent / 'restored')
        (profiles.parent / 'restored').mkdir()


@pytest.mark.parametrize("archive", [False, True], ids=["guard", "archive"])
def test_isolated_profile_homes(tmp_path, archive):
    # Use one local inventory per tag selection. Each row has a separate home and recap.
    identities = ["pepper"] if archive else ["pepper", "hermes", "hermes-private", "donna", "jarvis"]
    states = ["empty", "inherited", "hidden", "symlink"]
    if not archive:
        states += ["missing", "root-link"]
    hosts = {}
    for identity in identities:
        for state in states:
            name = f"{identity}_{state}"
            home = tmp_path / name
            _prepare(home / "profiles", state)
            hosts[name] = dict(hermes_agent_identity=identity, hermes_agent_isolated=identity == "pepper",
                               hermes_agent_hermes_home=str(home))
    inventory = tmp_path / "inventory.yml"
    inventory.write_text(yaml.safe_dump({"all": {"hosts": hosts}}))
    tags = "hermes_profiles_env" + (",hermes_pepper_profile_archive" if archive else "")
    entry = next(t for t in yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
                 if t.get('ansible.builtin.import_tasks') == 'pepper_profiles.yml')
    entry['ansible.builtin.import_tasks'] = str(ROLE / 'tasks/pepper_profiles.yml')
    playbook = tmp_path / 'verify.yml'
    playbook.write_text(yaml.safe_dump([dict(
        name='Verify inherited profile isolation', hosts='all', gather_facts=False,
        vars=dict(ansible_python_interpreter=sys.executable),
        tasks=[entry])]))
    result = subprocess.run(
        ['ansible-playbook', str(playbook), '-i', str(inventory), '-c', 'local', '--tags', tags],
        env=dict(os.environ, ANSIBLE_LOCAL_TEMP=str(tmp_path / 'local'),
                 ANSIBLE_REMOTE_TEMP=str(tmp_path / 'remote'),
                 ANSIBLE_OPENTELEMETRY_ENABLED='true',
                 ANSIBLE_OPENTELEMETRY_STORE_SPANS_IN_FILE='/dev/null'),
        text=True, capture_output=True, check=False)
    output = result.stdout + result.stderr
    assert result.returncode == (0 if archive else 2), output
    assert "[WARNING]" not in output
    for name, variables in hosts.items():
        state = name.rsplit("_", 1)[1]
        profiles = tmp_path / name / "profiles"
        rejects = not archive and variables["hermes_agent_isolated"] and state not in ("missing", "empty")
        assert re.search(rf"^{name}\s+: .*unreachable=0\s+failed={int(rejects)}\b", result.stdout, re.M), output
        assert profiles.exists() == (state != "missing")
        if archive:
            assert not list(profiles.iterdir())
            target = profiles.parent / "profile-archive"
            archived = [path.name for run in target.iterdir() for path in run.iterdir()] if target.exists() else []
            assert archived == ([] if state == "empty" else [".restored" if state == "hidden" else "restored"])
