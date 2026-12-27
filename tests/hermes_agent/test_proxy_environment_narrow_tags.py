"""The isolated proxy environment holds under narrow tag selections."""
from ansible.plugins.filter.core import FilterModule
from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment

import yaml

from _role_files import role_defaults
from _collection_files import role_dir
MAIN = role_dir("hermes_agent") / "tasks/main.yml"


def _imports():
    tasks = yaml.safe_load(MAIN.read_text())
    return {t['ansible.builtin.import_role']['tasks_from']: t for t in tasks
            if isinstance(t.get('ansible.builtin.import_role'), dict)
            and t['ansible.builtin.import_role'].get('tasks_from') in ('install', 'units')}


def test_proxy_expressions_render_from_the_role_default():
    default = role_defaults(role_dir("hermes_agent"))['hermes_agent_proxy_environment']
    assert default == {}
    imports = _imports()
    expressions = [imports['install']['environment'],
                   imports['units']['vars']['hermes_runtime_gateway_environment']]
    env = NativeEnvironment(undefined=StrictUndefined)
    env.filters.update(FilterModule().filters())
    context = dict(hermes_agent_is_isolated=True, hermes_agent_proxy_only=True,
                   hermes_agent_github_app_slug='fixture', hermes_agent_github_trust_boundary_default='fixture',
                   hermes_agent_cron_goal_mode_jobs=[], hermes_agent_kanban_goal_max_turns=1,
                   hermes_agent_proxy_environment=default)
    guest = role_defaults(role_dir("hermes_agent"))['hermes_agent_guest_environment']
    context['hermes_agent_guest_environment'] = env.from_string(guest).render(context)
    assert env.from_string(expressions[0]).render(context) == {}
    gateway = env.from_string(expressions[1]).render(context)
    assert {row['name'] for row in gateway} == {
        'HERMES_GITHUB_APP_SLUG', 'HERMES_TRUST_BOUNDARY', 'HERMES_CRON_GOAL_JOBS', 'HERMES_CRON_GOAL_MAX_TURNS',
    }
