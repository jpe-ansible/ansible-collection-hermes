# hermes_ui_docker

Runs the Hermes workspace and mission-control web UIs as two Docker Compose services. Docker comes from
`jacobpevans.platform.docker_engine`, a role dependency.

## Usage

```yaml
- name: Configure hermes_ui_docker
  hosts: all
  roles:
    - role: jacobpevans.hermes.hermes_ui_docker
      vars:
        hermes_ui_docker_workspace_password: "{{ vault_workspace_password }}"
```

Variables and their defaults are in [defaults](defaults/).

## License

Apache-2.0
