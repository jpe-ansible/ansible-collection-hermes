# ansible-collection-hermes

Ansible collection for Hermes agent hosts and their egress policy. Galaxy name: `jpe_ansible.hermes`.

## Roles

| Role | Purpose |
| --- | --- |
| `jpe_ansible.hermes.hermes_agent` | hermes agent |
| `jpe_ansible.hermes.hermes_ui_docker` | >- |
| `jpe_ansible.hermes.fabric_watchdog` | fabric watchdog |
| `jpe_ansible.hermes.squid` | Forward proxy enforcing the AI agent plane's egress domain allowlist |

## Install

```yaml
collections:
  - name: https://github.com/jpe-ansible/ansible-collection-hermes.git
    type: git
    version: v0
```

## Use

```yaml
- hosts: all
  roles:
    - role: jpe_ansible.hermes.hermes_agent
```

## Licence

Apache-2.0. See [LICENSE](LICENSE).
