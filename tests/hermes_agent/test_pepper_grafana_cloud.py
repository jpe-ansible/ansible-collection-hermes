"""Offline Pepper Grafana Cloud boundary regressions."""
from jinja2 import Environment, StrictUndefined

from _pepper_identity_shared import ROLE


def test_default_env_exports_only_grafana_cloud_url_and_token_for_pepper():
    source = (ROLE / 'templates/hermes-env.j2').read_text()
    start = source.index('# Grafana Cloud client credentials')
    end = source.index('# Zammad ITSM client', start)
    template = Environment(undefined=StrictUndefined).from_string(source[start:end])

    pepper = template.render(
        hermes_agent_id='pepper',
        hermes_agent_grafana_cloud_url='https://grafana.example.test',
        hermes_agent_grafana_cloud_token='GRAFANA-FIXTURE-TOKEN',
    )
    pepper_values = dict(
        line.split('=', 1) for line in pepper.splitlines() if line.startswith('GRAFANA_CLOUD_')
    )
    assert pepper_values == {
        'GRAFANA_CLOUD_URL': 'https://grafana.example.test',
        'GRAFANA_CLOUD_TOKEN': 'GRAFANA-FIXTURE-TOKEN',
    }
    assert not any('ADMIN' in key or 'MANAGEMENT' in key for key in pepper_values)

    other = template.render(
        hermes_agent_id='hermes',
        hermes_agent_grafana_cloud_url='https://unrelated.example.test',
        hermes_agent_grafana_cloud_token='UNRELATED-FIXTURE-TOKEN',
    )
    assert not any(line.startswith('GRAFANA_CLOUD_') for line in other.splitlines())
