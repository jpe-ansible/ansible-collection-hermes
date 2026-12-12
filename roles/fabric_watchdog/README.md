# fabric_watchdog

Installs a systemd timer that probes the agent's model and tool endpoints and publishes an alert
to an ntfy topic once per up or down change.

## Usage

```yaml
- name: Configure fabric_watchdog
  hosts: all
  roles:
    - role: jacobpevans.hermes.fabric_watchdog
```

Variables and their defaults are in [defaults](defaults/).

## License

Apache-2.0
