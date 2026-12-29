"""A version bump with a stale checksum is repaired; other bytes under the same version fail."""

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/check-installer-sha.sh"
PINS = re.findall(r'^  "(roles/[^|]+)\|([^|]+)\|([^|]+)\|([^"]+)"', SCRIPT.read_text(), re.M)
assert PINS, "no pins read from check-installer-sha.sh"


def setvalue(path, name, value):
    text, count = re.subn(rf"""^({name}: *["']?)[^"'\s#]+""", rf"\g<1>{value}", path.read_text(), flags=re.M)
    assert count == 1
    path.write_text(text)


def digest(url, version):
    return hashlib.sha256(url.replace("%s", version).encode()).hexdigest()


@pytest.fixture(name="run")
def fixture_run(tmp_path):
    """Commit every pin with the checksum of its stand-in download, and return a runner for the script."""
    # The stand-in serves the requested address as the file, so each version has its own digest.
    curl = tmp_path / "bin/curl"
    curl.parent.mkdir()
    curl.write_text(
        '#!/usr/bin/env bash\nwhile (( $# > 1 )); do [[ "$1" == -o ]] && out=$2; shift; done\n'
        'printf %s "$1" > "$out"\nprintf 200\n'
    )
    curl.chmod(0o755)
    env = {**os.environ, "PATH": f"{curl.parent}:{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": os.devnull}

    for path, version, checksum, url in PINS:
        target = tmp_path / path
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / path, target)
        setvalue(target, version, "1.0.0")
        setvalue(target, checksum, digest(url, "1.0.0"))
    git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    for command in (["init", "-q"], ["add", "roles"], ["commit", "-qm", "base"]):
        subprocess.run([*git, *command], cwd=tmp_path, env=env, check=True)

    def run(*args):
        return subprocess.run([SCRIPT, *args], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)

    return run


@pytest.mark.parametrize(("path", "version", "checksum", "url"), PINS)
def test_moved_version_fails_and_fix_repairs_only_its_checksum(tmp_path, run, path, version, checksum, url):
    target = tmp_path / path
    setvalue(target, version, "9.9.9")
    bumped = target.read_text()

    failed = run()
    assert failed.returncode != 0
    assert f"{version}=9.9.9 sha MISMATCH" in failed.stderr

    assert run("--fix", "HEAD").returncode == 0
    assert run().returncode == 0
    assert target.read_text() == bumped.replace(digest(url, "1.0.0"), digest(url, "9.9.9"))


@pytest.mark.parametrize("moved", range(len(PINS)))
def test_fix_refuses_other_bytes_under_an_unchanged_version(tmp_path, run, moved):
    path, version, _checksum, _url = PINS[moved]
    setvalue(tmp_path / path, version, "9.9.9")
    path, version, checksum, _url = PINS[moved - 1]
    setvalue(tmp_path / path, checksum, "a" * 64)

    failed = run("--fix", "HEAD")
    assert failed.returncode != 0
    assert f"{version}=1.0.0 sha MISMATCH" in failed.stderr
    assert "a" * 64 in (tmp_path / path).read_text()
