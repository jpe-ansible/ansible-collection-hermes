"""A Hermes guest on the proxied-egress firewall profile runs its gateway through the proxy."""
import json
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = yaml.safe_load((ROOT / 'roles/hermes_agent/defaults/main/167-isolated-egress.yml').read_text())


def _proxy_only(**context):
    env = Environment()
    env.filters['bool'] = lambda value: value is True or str(value).lower() in ('true', 'yes', '1')
    env.filters['intersect'] = lambda left, right: [item for item in left if item in right]
    context.setdefault('hermes_agent_proxy_only_tags', DEFAULTS['hermes_agent_proxy_only_tags'])
    context.setdefault('hermes_agent_direct_egress_tag', DEFAULTS['hermes_agent_direct_egress_tag'])
    return env.from_string(DEFAULTS['hermes_agent_proxy_only']).render(**context).strip()


def test_proxied_firewall_tag_makes_a_non_isolated_guest_proxy_only():
    assert _proxy_only(hermes_agent_is_isolated=False, host_tags=['hermes-isolated']) == 'True'


def test_direct_egress_guest_is_not_proxy_only():
    assert _proxy_only(hermes_agent_is_isolated=False, host_tags=['hermes-agent']) == 'False'


def test_guest_without_the_direct_egress_tag_is_proxy_only():
    assert _proxy_only(hermes_agent_is_isolated=False, host_tags=['ai', 'container']) == 'True'


def test_guest_without_inventory_tags_is_not_proxy_only():
    assert _proxy_only(hermes_agent_is_isolated=False) == 'False'


def test_isolated_guest_is_proxy_only():
    assert _proxy_only(hermes_agent_is_isolated=True) == 'True'


def test_gateway_environment_follows_proxy_only():
    main = (ROOT / 'roles/hermes_agent/tasks/main.yml').read_text()
    assert '(hermes_agent_proxy_environment if hermes_agent_proxy_only else {})' in main


def test_vikunja_tool_server_gets_the_proxy_only_on_a_proxy_only_guest():
    templates = Environment(loader=FileSystemLoader(ROOT / 'roles/hermes_agent/templates'), trim_blocks=True)
    templates.filters['bool'] = bool
    templates.filters['to_json'] = json.dumps
    source = "{% import 'config-mcp-common.yaml.j2' as mcp with context %}{% include 'config-vikunja-mcp.yaml.j2' %}"
    proxy = {'HTTPS_PROXY': 'http://proxy.example:3128', 'NO_PROXY': 'localhost'}
    for proxy_only, expected in ((True, proxy), (False, {})):
        rendered = templates.from_string(source).render(
            hermes_agent_mcp_tool_timeout_seconds=180,
            hermes_agent_vikunja_bridge_token='set',
            hermes_agent_proxy_environment=proxy,
            hermes_agent_proxy_only=proxy_only,
        )
        environment = yaml.safe_load(rendered)['vikunja']['env']
        assert {key: value for key, value in environment.items() if key.endswith('_PROXY')} == expected
