"""A version bump with a stale checksum fails the gate, and --fix repairs only the checksum."""

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/check-installer-sha.sh"
PINS = re.findall(r'^  "(roles/[^|]+)\|([^|]+)\|([^|]+)\|', SCRIPT.read_text(), re.M)


@pytest.mark.parametrize(("path", "version", "checksum"), PINS)
def test_stale_checksum_fails_and_fix_repairs_it(tmp_path, path, version, checksum):
    for pin in PINS:
        (tmp_path / pin[0]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / pin[0], tmp_path / pin[0])
    # The stand-in serves the requested address as the file, so each version has its own digest.
    curl = tmp_path / "bin/curl"
    curl.parent.mkdir()
    curl.write_text(
        '#!/usr/bin/env bash\nwhile (( $# > 1 )); do [[ "$1" == -o ]] && out=$2; shift; done\n'
        'printf %s "$1" > "$out"\nprintf 200\n'
    )
    curl.chmod(0o755)

    def run(*args):
        env = {**os.environ, "PATH": f"{curl.parent}:{os.environ['PATH']}"}
        return subprocess.run([SCRIPT, *args], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)

    assert run("--fix").returncode == 0
    target = tmp_path / path
    bumped = re.sub(rf'^({version}: *"?)[^"\n]+', r"\g<1>9.9.9", target.read_text(), flags=re.M)
    target.write_text(bumped)

    failed = run()
    assert failed.returncode != 0
    assert f"{version}=9.9.9 sha MISMATCH" in failed.stderr

    assert run("--fix").returncode == 0
    assert run().returncode == 0
    digest = re.search(rf'^{checksum}: *"?([0-9a-f]{{64}})', target.read_text(), re.M).group(1)
    url = re.search(rf'{checksum}\|([^"]+)"', SCRIPT.read_text()).group(1).replace("%s", "9.9.9")
    assert digest == hashlib.sha256(url.encode()).hexdigest()
    assert re.sub(r"[0-9a-f]{64}", "", target.read_text()) == re.sub(r"[0-9a-f]{64}", "", bumped)
