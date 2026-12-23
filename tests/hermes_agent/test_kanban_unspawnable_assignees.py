"""Check the digest's unspawnable-assignee diagnostic.

The diagnostic distinguishes ready tasks assigned to unknown profiles from
work that is waiting on the concurrency cap.

The rendered digest module and its config fixtures come from
_kanban_digest_shared.py, as in the other split digest self-checks.
"""
import yaml
from jinja2 import Environment

from _role_files import role_defaults
from _kanban_digest_shared import DIGEST, NOW, REPO_ROOT, TEMPLATE_PATH

NO_RUNS = []
NO_RUNNING = []


# --- the unspawnable-assignee diagnostic -------------------------------------
# "in_progress 0/1 (cap)" is true and useless when every ready card names a
# non-profile: the dispatcher skips them silently and the board looks capped
# rather than dead.
#
# Profiles are discovered by SCANNING PROFILES_DIR, not by importing the agent
# package. The import version shipped and then silently never fired: the digest
# runs as a --no-agent --script cron under system python, which cannot import
# hermes_cli, so the guard swallowed ImportError and returned '' forever. These
# tests build a real profiles directory so they exercise the same code path
# production does — a fake module would have passed while production stayed mute.
import contextlib
import os
import tempfile


@contextlib.contextmanager
def known_profiles(*names):
    root = tempfile.mkdtemp(prefix="kanban-profiles-")
    for n in names:
        if n == "default":
            continue  # implicit, never a directory
        os.makedirs(os.path.join(root, n))
        open(os.path.join(root, n, "config.yaml"), "w").close()
    prev = DIGEST.PROFILES_DIR
    setattr(DIGEST, "PROFILES_DIR", root)
    try:
        yield
    finally:
        setattr(DIGEST, "PROFILES_DIR", prev)


def test_stall_alarm_names_the_ready_assignees_that_are_not_real_profiles():
    rows = [{"assignee": "operator", "n": 9}, {"assignee": "hermes", "n": 5}]
    with known_profiles("default", "github-maint"):
        line = DIGEST.stall_alarm(
            {"ready": 14, "running": 0}, NO_RUNS, NO_RUNNING, NOW, 2, 3, 1, rows
        )[1]
    assert "14 ready card(s) name a non-profile assignee" in line
    assert "operator x9" in line and "hermes x5" in line
    assert "Known: default, github-maint" in line


def test_stall_alarm_adds_no_note_when_every_ready_assignee_is_real():
    """A valid-assignee stall is a different fault; a false accusation sends the
    operator hunting a profile problem that does not exist."""
    with known_profiles("default"):
        line = DIGEST.stall_alarm(
            {"ready": 3, "running": 0}, NO_RUNS, NO_RUNNING, NOW, 2, 3, 1,
            [{"assignee": "default", "n": 3}],
        )[1]
    assert "non-profile" not in line


def test_unassigned_ready_cards_are_reported_under_a_readable_name():
    with known_profiles("default"):
        assert "(unassigned) x4" in DIGEST.unspawnable_note([{"assignee": "", "n": 4}])


def test_pepper_kanban_default_assignee_remains_the_default_profile():
    role_root = REPO_ROOT / "roles/hermes_agent"
    defaults = role_defaults(role_root)
    template = (role_root / "templates/config-kanban.yaml.j2").read_text()
    rendered = Environment(autoescape=False).from_string(template).render(
        **{
            **defaults,
            "hermes_agent_kanban_max_in_progress": 4,
            "hermes_agent_kanban_max_in_progress_per_profile": 1,
            "_pepper": True,
        }
    )
    kanban = yaml.safe_load(rendered)

    assert kanban["kanban"]["orchestrator_profile"] == "default"
    assert kanban["kanban"]["default_assignee"] == "default"


def test_unspawnable_note_degrades_to_silence_when_profiles_are_unreadable():
    """Must still page. A crash report here would replace the stall alarm."""
    prev = DIGEST.PROFILES_DIR
    setattr(DIGEST, "PROFILES_DIR", "/nonexistent/profiles")
    try:
        assert DIGEST.unspawnable_note([{"assignee": "whoever", "n": 1}]) == ""
    finally:
        setattr(DIGEST, "PROFILES_DIR", prev)


def test_profile_discovery_does_not_import_the_agent_package():
    """The import version silently never fired in production: the digest runs
    under system python, which cannot import hermes_cli, so the guard swallowed
    the ImportError and returned '' forever. Scanning is what makes it work."""
    src = TEMPLATE_PATH.read_text()
    assert "list_profiles_on_disk" not in src
    assert "os.scandir(PROFILES_DIR)" in src
