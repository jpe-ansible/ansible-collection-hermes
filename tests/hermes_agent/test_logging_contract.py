import re
from jinja2 import Environment

from _role_files import role_defaults_text, role_tasks_text
from _collection_files import role_dir
DEFAULTS = role_defaults_text(role_dir("hermes_agent"))
RSYSLOG = (role_dir("hermes_agent") / "templates/hermes-agent-rsyslog.conf.j2").read_text()
TASKS = role_tasks_text(role_dir("hermes_agent"))


def test_info_is_the_default_log_level_and_stays_overridable() -> None:
    assert "hermes_agent_log_level: INFO" in DEFAULTS
    assert "hermes_agent_log_level: DEBUG" not in DEFAULTS
    for template in ("config.yaml.j2", "config-profile.yaml.j2", "config-public-gateway.yaml.j2"):
        text = (role_dir("hermes_agent") / "templates" / template).read_text()
        assert "level: {{ hermes_agent_log_level }}" in text


def test_rsyslog_routes_unit_children_and_file_logs() -> None:
    assert "$!_SYSTEMD_UNIT startswith 'hermes-'" in RSYSLOG
    assert "($programname == 'systemd' and $msg contains 'hermes-')" in RSYSLOG
    # The agent's own four files each get their own input, tagged with the
    # fixed per-file source type; the agent identity rides separately in the
    # hermes_agent_identity field the ruleset sets. The old undifferentiated
    # *.log glob must stay gone: per-file inputs alongside it would
    # double-ship the three .log files under two tags.
    assert 'File="{{ hermes_agent_log_directory }}/*.log"' not in RSYSLOG
    assert 'File="{{ hermes_agent_log_directory }}/agent.log"' in RSYSLOG
    assert 'File="{{ hermes_agent_log_directory }}/errors.log"' in RSYSLOG
    assert 'File="{{ hermes_agent_log_directory }}/gateway.log"' in RSYSLOG
    assert 'File="{{ hermes_agent_hermes_home }}/a2a_audit.jsonl"' in RSYSLOG
    assert 'Tag="hermes:agent"' in RSYSLOG
    assert 'Tag="hermes:errors"' in RSYSLOG
    assert 'Tag="hermes:gateway"' in RSYSLOG
    assert 'Tag="hermes:a2a_audit"' in RSYSLOG
    assert 'set $!hermes_agent_identity = "{{ hermes_agent_id }}"' in RSYSLOG
    assert 'File="{{ hermes_agent_hermes_home }}/kanban/logs/*.log"' in RSYSLOG
    assert 'File="{{ hermes_agent_hermes_home }}/kanban/boards/*/logs/*.log"' in RSYSLOG
    assert 'File="{{ hermes_agent_hermes_home }}/profiles/{{ _profile.name }}/logs/*.log"' in RSYSLOG
    assert 'Tag="hermes-profile-{{ _profile.name }}"' in RSYSLOG
    assert 'Ruleset="hermes_agent"' in RSYSLOG
    assert 'freshStartTail="off"' in RSYSLOG


def _render_rsyslog_for_sample_agent(identity: str) -> str:
    """Render the drop-in for one sample agent, with no roster context."""
    env = Environment(autoescape=False)
    return env.from_string(RSYSLOG).render(
        ansible_managed="managed by test",
        hermes_agent_syslog_host="syslog.example.invalid",
        hermes_agent_syslog_port=6514,
        hermes_agent_syslog_queue_max_disk_space="256m",
        hermes_agent_id=identity,
        hermes_agent_hermes_home=f"/var/lib/{identity}/.hermes",
        hermes_agent_log_directory=f"/var/lib/{identity}/.hermes/logs",
        hermes_agent_profiles=[],
    )


def test_agent_log_files_are_listed_for_a_sample_agent_and_no_agent_is_named() -> None:
    """The four files ship for ANY agent: the render lists them under the
    sample agent's own home with the four fixed source types, and the
    sample's own identity rides in the separate identity field. The file
    inputs name no agent."""
    sample = "sample-agent"
    rendered = _render_rsyslog_for_sample_agent(sample)
    home = f"/var/lib/{sample}/.hermes"
    for path in (
        f"{home}/logs/agent.log",
        f"{home}/logs/errors.log",
        f"{home}/logs/gateway.log",
        f"{home}/a2a_audit.jsonl",
    ):
        assert f'File="{path}"' in rendered
    for stream in ("agent", "errors", "gateway", "a2a_audit"):
        assert f'Tag="hermes:{stream}"' in rendered
    # The agent identity is a separate field, not part of the tag.
    assert f'set $!hermes_agent_identity = "{sample}";' in rendered

    # No agent is named: the fixed "hermes:" prefix on the tags is the
    # product's — the source type, not an agent — so the tags are scrubbed
    # before the roster scan. Everything else the render carries is the
    # sample's own identity, from the role's variables. (Bare "hermes"
    # elsewhere in the config is the product's — the Splunk index name, the
    # hermes-* unit matcher — not an agent.)
    roster = ("hermes", "hermes-private", "donna", "jarvis", "pepper")
    for block in re.findall(r'input\(type="imfile".*?\)\n', rendered, re.DOTALL):
        block = re.sub(r'Tag="hermes:(?:agent|errors|gateway|a2a_audit)"', "", block)
        for identity in roster:
            assert not re.search(
                rf"(?<![\w.-]){re.escape(identity)}(?![\w.-])", block
            ), (identity, block)
    # The unambiguous roster identities appear nowhere in the render at all.
    for identity in roster[1:]:
        assert identity not in rendered, identity


def test_verbose_payload_logging_is_not_forced_on() -> None:
    # Reverted: these two patches forced request/token-usage debug logging on
    # unconditionally, regardless of the configured verbose_logging setting.
    assert "Enable prompt-safe Hermes request size metrics at DEBUG" not in TASKS
    assert "Enable prompt-safe Hermes token usage metrics at DEBUG" not in TASKS
    assert "verbose_logging: true" not in DEFAULTS
