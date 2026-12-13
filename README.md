# Hermes

[![CI][ci-badge]][ci-link]
[![Release][release-badge]][release-link]
[![License][license-badge]][license-link]

Ansible collection that deploys the Hermes agent, its web UI containers and the Fabric watchdog.

## Roles

| Role | Purpose |
| --- | --- |
| jacobpevans.hermes.hermes_agent | Installs and configures the Hermes agent gateway, its profiles and scheduled jobs. |
| jacobpevans.hermes.hermes_ui_docker | Runs the Hermes web UI containers with Docker Compose. |
| jacobpevans.hermes.fabric_watchdog | Installs a timer that checks the Fabric service and publishes alerts. |

## Install

Add this collection to `requirements.yml`:

```yaml
collections:
  - name: https://github.com/jpe-ansible/ansible-collection-hermes.git
    type: git
    version: v0
```

The roles also need the collections in this repository's
[requirements.yml](requirements.yml): `jacobpevans.platform`, `dryvist.homelab` and `dryvist.ai_agents`.

## Usage

```yaml
- name: Configure Hermes
  hosts: all
  roles:
    - jacobpevans.hermes.hermes_agent
```

## Test

```sh
molecule test -s hermes_ui
python -m pytest tests
```

## Licence

Apache-2.0

[ci-badge]: https://github.com/jpe-ansible/ansible-collection-hermes/actions/workflows/ci-gate.yml/badge.svg?branch=main
[ci-link]: https://github.com/jpe-ansible/ansible-collection-hermes/actions/workflows/ci-gate.yml?query=branch%3Amain
[release-badge]: https://img.shields.io/github/v/release/jpe-ansible/ansible-collection-hermes?sort=semver
[release-link]: https://github.com/jpe-ansible/ansible-collection-hermes/releases
[license-badge]: https://img.shields.io/github/license/jpe-ansible/ansible-collection-hermes
[license-link]: LICENSE
