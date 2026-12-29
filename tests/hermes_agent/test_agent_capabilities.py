"""The per-agent capability table: shared code reads it instead of agent names."""
import json
from pathlib import PurePosixPath

import pytest
import yaml
from ansible.module_utils.parsing.convert_bool import boolean
from jinja2 import Environment, StrictUndefined

from _pepper_identity_shared import ROLE
from _role_files import role_defaults


@pytest.mark.parametrize(('identity', 'isolated', 'profiles_emptied'), [
    ('pepper', True, True),
    ('hermes-private', False, True),
    ('donna', False, True),
    ('jarvis', False, True),
    ('hermes', False, False),
])
def test_operational_profiles_rule_empties_the_profile_list(identity, isolated, profiles_emptied):
    table = role_defaults(ROLE)['hermes_agent_capabilities_by_identity']
    main = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
    guard = next(task for task in main if task.get('name') == 'Keep operational profiles off the private identity')
    env = Environment(undefined=StrictUndefined)
    env.filters['bool'] = boolean
    rule = env.compile_expression(guard['when'])
    assert rule(hermes_agent_capabilities=table.get(identity, {}), hermes_agent_isolated=isolated) is profiles_emptied


def test_jarvis_gets_his_board_his_digest_duties_and_skill_approval():
    defaults = role_defaults(ROLE)
    env = Environment(undefined=StrictUndefined)
    env.filters.update(bool=boolean, to_json=json.dumps)

    def render(name_or_text, identity):
        capabilities = defaults['hermes_agent_capabilities_by_identity'].get(identity, {})
        return env.from_string(name_or_text).render(
            {**defaults, 'hermes_agent_capabilities': capabilities, 'hermes_agent_a2a_peers': [],
             'hermes_agent_slack_scheduling_toolsets': []})

    template = (ROLE / 'templates/config.yaml.j2').read_text()
    approval = next(line for line in template.splitlines() if line.startswith('  write_approval:'))
    tail = defaults['hermes_agent_direct_cron_jobs_digest'][0]['prompt_tail']
    assert all('jarvis' in job['identities'] for job in defaults['hermes_agent_direct_cron_jobs_digest'])
    for identity, has_them in (('jarvis', True), ('hermes', False)):
        assert ("'kanban'" in render(defaults['hermes_agent_slack_toolsets'], identity)) is has_them
        assert ('smart-home/christmas-lights' in render(tail, identity)) is has_them
        assert yaml.safe_load(render(approval, identity)) == {'write_approval': has_them}


def test_only_pepper_gets_a_file_write_limit_that_holds_the_records_and_not_the_job_list():
    defaults = role_defaults(ROLE)
    env = Environment(undefined=StrictUndefined, trim_blocks=True)
    env.filters['bool'] = boolean
    paths = {name: env.from_string(defaults[name]).render(hermes_agent_home='/h')
             for name in ('hermes_agent_wiki_path', 'hermes_agent_hermes_home')}
    text = (ROLE / 'templates/hermes-env-operational.j2').read_text()
    block = env.from_string(text[text.index('{% if (hermes_agent_capabilities'):])

    def roots(identity):
        capabilities = defaults['hermes_agent_capabilities_by_identity'].get(identity, {})
        lines = block.render(hermes_agent_capabilities=capabilities, **paths).splitlines()
        return [line.split('=', 1)[1].split(':') for line in lines if line.startswith('HERMES_WRITE_SAFE_ROOT=')]

    for identity in ('hermes', 'hermes-private', 'donna', 'jarvis'):
        assert roots(identity) == [], identity
    [pepper] = roots('pepper')

    def allowed(path):
        return any(PurePosixPath(path).is_relative_to(root) for root in pepper)

    for record in ('pepper-ai-news/posted.md', 'pepper-release-watch/reported.md'):
        assert allowed(f"{paths['hermes_agent_wiki_path']}/{record}"), record
    assert allowed(f"{paths['hermes_agent_hermes_home']}/kanban/workspaces/t_1/notes.md")
    assert allowed(f"{paths['hermes_agent_hermes_home']}/cache/scratch/note.md")
    assert allowed(f"{paths['hermes_agent_hermes_home']}/price-watches/tv.md")
    for name in ('cron/jobs.json', 'config.yaml', 'plugins/x/__init__.py'):
        assert not allowed(f"{paths['hermes_agent_hermes_home']}/{name}"), name
