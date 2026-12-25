# Hermes

[![CI][ci-badge]][ci-link]
[![Release][release-badge]][release-link]
[![License][license-badge]][license-link]

Ansible collection that deploys the Hermes agent, its web UI containers, its Hindsight memory service
and the Fabric watchdog.

## Roles

| Role | Purpose |
| --- | --- |
| jacobpevans.hermes.hermes_agent | Installs and configures the Hermes agent gateway, its profiles and scheduled jobs. |
| jacobpevans.hermes.hermes_ui_docker | Runs the Hermes web UI containers with Docker Compose. |
| jacobpevans.hermes.fabric_watchdog | Installs a timer that checks the Fabric service and publishes alerts. |
| jacobpevans.hermes.hindsight_docker | Runs the Hindsight memory service as a Docker container. |
| jacobpevans.hermes.hindsight_bank_dr | Exports every Hindsight bank to object storage and runs the restore drill. |

## Install

Add this collection to `requirements.yml`:

```yaml
collections:
  - name: https://github.com/jpe-ansible/ansible-collection-hermes.git
    type: git
    version: v0
```

The roles also need the collections in this repository's
[requirements.yml](requirements.yml): `jacobpevans.platform`,
`jacobpevans.llm_router`, `jacobpevans.ci`, `dryvist.homelab` and
`dryvist.ai_agents`.

To build and install from a local checkout:

```sh
ansible-galaxy collection build
ansible-galaxy collection install ./jacobpevans-hermes-*.tar.gz
```

## Tested with

ansible-core 2.21 and 2.22.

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

## Support and contributing

Report issues on the [GitHub issues page](https://github.com/jpe-ansible/ansible-collection-hermes/issues).
This collection follows the [Ansible Code of Conduct](https://docs.ansible.com/ansible/latest/community/code_of_conduct.html).
Releases follow semantic versioning; see [CHANGELOG.md](CHANGELOG.md) for changes.
For contribution guidelines, see the
[Ansible Collections Contributor Guide](https://docs.ansible.com/ansible/latest/community/collection_contributors/index.html).

## Licence

Apache-2.0

[ci-badge]: https://github.com/jpe-ansible/ansible-collection-hermes/actions/workflows/ci-gate.yml/badge.svg?branch=main
[ci-link]: https://github.com/jpe-ansible/ansible-collection-hermes/actions/workflows/ci-gate.yml?query=branch%3Amain
[release-badge]: https://img.shields.io/github/v/release/jpe-ansible/ansible-collection-hermes?sort=semver
[release-link]: https://github.com/jpe-ansible/ansible-collection-hermes/releases
[license-badge]: https://img.shields.io/github/license/jpe-ansible/ansible-collection-hermes
[license-link]: LICENSE
