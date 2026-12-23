# hindsight_docker

Runs the Hindsight memory service as a Docker container. Docker comes from
`jacobpevans.platform.docker_engine`, a role dependency.

## Usage

```yaml
- name: Configure hindsight_docker
  hosts: hindsight_group
  roles:
    - role: jacobpevans.hermes.hindsight_docker
```

Variables and their defaults are in [defaults](defaults/main.yml).

## License

Apache-2.0
