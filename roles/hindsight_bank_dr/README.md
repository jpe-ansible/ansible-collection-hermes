# hindsight_bank_dr

Exports every Hindsight bank to object storage each night and runs a scheduled restore drill. It works through
the container that `hindsight_docker` deploys on the same host, so run that role first.

## Usage

```yaml
- name: Configure hindsight_bank_dr
  hosts: hindsight_group
  roles:
    - role: jacobpevans.hermes.hindsight_bank_dr
```

Variables and their defaults are in [defaults](defaults/main.yml).

## License

Apache-2.0
