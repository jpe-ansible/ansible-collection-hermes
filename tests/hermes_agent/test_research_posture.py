"""The research posture's proxy hostnames and its inventory switch."""

import yaml
from jinja2.nativetypes import NativeEnvironment

from _collection_files import role_dir
ROLE = role_dir("hermes_agent")


def test_proxy_hostnames_follow_the_posture():
    project, research_hosts = yaml.safe_load((ROLE / 'tasks/egress_domains.yml').read_text())[1:3]
    env = NativeEnvironment()
    env.filters['bool'] = bool

    def names(research):
        return env.from_string(project['loop']).render(_hermes_agent_egress_research=research)

    assert names(False) == ['hermes_agent_isolated_router_host', 'hermes_agent_isolated_youtrack_host',
                            'hermes_agent_isolated_openbao_host']
    assert names(True) == ['hermes_agent_isolated_router_host', 'hermes_agent_isolated_openbao_host']

    def extra(research, inventory):
        return env.from_string(research_hosts['loop']).render(
            _hermes_agent_egress_research=research,
            hermes_agent_egress_inventory=inventory,
            hermes_agent_research_egress_hosts=['fallback.example.test'],
        )

    assert extra(False, {'hermes_agent_research_egress_hosts': ['search.example.test']}) == []
    assert extra(True, {'hermes_agent_research_egress_hosts': ['search.example.test']}) == [
        'search.example.test']
    assert extra(True, {}) == ['fallback.example.test']
    assert research_hosts['ansible.builtin.include_tasks'] == 'egress_host.yml'
    assert research_hosts['vars']['_hermes_agent_egress_host'] == '{{ item }}'


def test_firecrawl_host_needs_research_and_enabled_and_telemetry_is_always_admitted():
    task = next(t for t in yaml.safe_load((ROLE / 'tasks/egress_domains.yml').read_text())
                if t.get('name') == 'Validate and project the Firecrawl and telemetry hostnames')
    env = NativeEnvironment()
    env.filters['bool'] = bool
    hosts = dict(hermes_agent_isolated_firecrawl_host='firecrawl.example.test',
                 hermes_agent_isolated_otel_host='otel.example.test')

    def admitted(research, enabled, firecrawl_url='https://firecrawl.example.test',
                 otel_url='https://otel.example.test'):
        return env.from_string(task['loop']).render(
            _hermes_agent_egress_research=research, hermes_agent_firecrawl_enabled=enabled,
            hermes_agent_firecrawl_api_url=firecrawl_url, hermes_agent_otel_endpoint=otel_url, **hosts)

    assert admitted(False, True) == ['otel.example.test']
    assert admitted(True, True) == ['firecrawl.example.test', 'otel.example.test']
    assert admitted(True, False) == ['otel.example.test']
    assert admitted(True, True, firecrawl_url='') == ['otel.example.test']
    assert admitted(False, True, otel_url='') == []
