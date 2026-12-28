"""Offline Pepper boundary regressions using the shipped role defaults."""
import json
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from _pepper_identity_shared import ROLE, resolve
from _role_files import role_defaults, resolve_isolated
from test_profile_contract import _jinja_env


def test_pepper_bundle_is_release_and_commit_pinned():
    import re
    from urllib.parse import parse_qs, urlsplit

    ref = resolve('hermes_agent_bundle_flake_ref', dict(hermes_agent_id='pepper'))
    source = urlsplit(ref)
    query = parse_qs(source.query)
    assert (source.scheme, source.netloc, source.path) == ('git+https', 'github.com', '/jpe-nix/nix-hermes')
    assert source.fragment == 'pepper-bundle'
    assert re.fullmatch(r'nix-hermes-v\d+\.\d+\.\d+', query['ref'][0])
    assert re.fullmatch(r'[0-9a-f]{40}', query['rev'][0])
    assert resolve('hermes_agent_bundle_flake_ref', dict(hermes_agent_id='hermes')).endswith('#hermes-bundle')


def test_youtrack_rendering_uses_isolated_posture_and_environment_substitution():
    src = (ROLE / 'templates/config.yaml.j2').read_text()
    src = src[src.index('{% set _mcp_youtrack'):src.index("timezone:")]
    env = Environment(undefined=StrictUndefined, loader=FileSystemLoader(ROLE / 'templates'))
    env.filters.update(bool=bool, to_json=json.dumps)
    context = {f'hermes_agent_{name}_mcp_enabled': False for name in [
        'splunk', 'context7', 'docs', 'grep', 'vikunja', 'nautobot']}
    context.update(_slack_on=False, hermes_agent_splunk_access=False, hermes_agent_youtrack_mcp_enabled=True,
                   hermes_agent_youtrack_mcp_url='fixture-url', hermes_agent_youtrack_mcp_token='fixture-token',
                   hermes_agent_youtrack_mcp_tools=['get_issue', 'add_issue_comment'],
                   hermes_agent_mcp_tool_timeout_seconds=180)
    # The slice starts below the template's import line; supply the module that import creates.
    context['mcp'] = _jinja_env().get_template('config-mcp-common.yaml.j2').make_module(context)
    for identity, isolated in [('tracker-x', True), ('pepper', False), ('hermes', False), ('donna', False),
                               ('jarvis', False)]:
        rendered = env.from_string(src).render(resolve_isolated({
            **context,
            'hermes_agent_id': identity,
            'hermes_agent_isolated': isolated,
        }))
        servers = (yaml.safe_load(rendered) or {}).get('mcp_servers', {})
        assert set(servers) == ({'youtrack', 'youtrack_intake'} if isolated else set())
        assert 'fixture-token' not in rendered
        if isolated:
            assert servers['youtrack']['headers']['Authorization'] == 'Bearer ${YOUTRACK_MCP_TOKEN}'
            assert servers['youtrack_intake']['tools']['include'] == ['search_issues']
            assert servers['youtrack_intake']['tools']['resources'] is False
            assert servers['youtrack_intake']['tools']['prompts'] is False
            assert servers['youtrack_intake']['resources'] is False
            assert servers['youtrack_intake']['prompts'] is False
    context['hermes_agent_youtrack_mcp_token'] = ''
    assert not yaml.safe_load(env.from_string(src).render(resolve_isolated({
        **context,
        'hermes_agent_id': 'tracker-x',
        'hermes_agent_isolated': True,
    })))


def test_pepper_cron_ownership_and_schedules_preserve_existing_identities():
    defaults = role_defaults(ROLE)
    jobs = defaults['hermes_agent_direct_cron_jobs_assistant']
    pepper = [j for j in jobs if j['identities'] == ['pepper']]
    assert [(j['name'], j['schedule']) for j in pepper] == [
        ('pepper-nightly-intake', '17 6 * * *'), ('pepper-weekly-digest', '47 7 * * 0')]
    private = {'assistant-pulse': ['donna', 'hermes-private'],
               'assistant-task-triage': ['hermes-private'],
               'private-inbox-groom': ['hermes-private'],
               'private-evening-wrap': ['hermes-private']}
    assert all(j['identities'] == private.get(j['name'], ['donna']) for j in jobs if j not in pepper)
    assert defaults['hermes_agent_job_identities_default'] == ['hermes']
    assert 'default(false)' in pepper[0]['enabled']


def test_missing_youtrack_token_fails_the_converge_assertion():
    tasks = yaml.safe_load((ROLE / 'tasks/assert_brain.yml').read_text())
    guard = next(t for t in tasks if t['name'] == 'Assert Pepper YouTrack credentials and tool scope')
    assert guard['no_log'] is True
    assert 'hermes_agent_youtrack_mcp_token | trim | length > 0' in guard['ansible.builtin.assert']['that']


def test_pepper_memory_keeps_its_bank_name_without_accepting_shared_credentials():
    context = dict(hermes_agent_id='pepper', hermes_agent_identity='pepper',
                   hermes_agent_isolated=True,
                   hermes_agent_bao={'HINDSIGHT_API_KEY': 'poison', 'fixture': 'poison'},
                   bao_apps_secrets={}, hermes_agent_memory_gateway_key_field='fixture')
    for field in ['api_key', 'gateway_key']:
        assert resolve('hermes_agent_memory_' + field, context) == ''
    assert resolve('hermes_agent_memory_bank_id', context) == 'pepper'
    tasks = yaml.safe_load((ROLE / 'tasks/config_and_content.yml').read_text())
    for name in ['Ensure the hindsight config dir exists',
                 'Deploy the hindsight provider config (mode + embedded-daemon LLM)',
                 'Ensure the Hindsight memory bank exists']:
        when = next(t['when'] for t in tasks if t['name'] == name)
        assert "hermes_agent_memory_provider == 'hindsight'" in when
    guard = (ROLE / 'tasks/assert_brain.yml').read_text()
    assert 'hermes_agent_pepper_memory_authorized' not in guard


def test_pepper_intake_requests_only_bounded_metadata():
    prompt = ' '.join(role_defaults(ROLE)['hermes_agent_pepper_intake_prompt'].split())
    assert 'page size of 10' in prompt
    assert 'only issue keys, State, Priority and the issue updated timestamp' in prompt
    assert 'never request summaries, descriptions, comments or any other issue text' in prompt
    assert 'at most 10 issues per run' in prompt
    assert '<issue-key>' in prompt
    assert 'longest unchecked' not in prompt
    source = (ROLE / 'defaults/main/40-assistant-identity-prompts.yml').read_text()
    assert ('# shortcut: search_issues returns issue text and the 10-card cap is prompt-enforced;'
            in source)
    assert 'the intake has only Kanban and YouTrack read tools' in source
    assert 'so add a per-run counter if abuse appears.' in source
    jobs = role_defaults(ROLE)['hermes_agent_direct_cron_jobs_assistant']
    intake = next(j for j in jobs if j['name'] == 'pepper-nightly-intake')
    assert intake['enabled_toolsets'] == ['kanban', 'youtrack_intake']
