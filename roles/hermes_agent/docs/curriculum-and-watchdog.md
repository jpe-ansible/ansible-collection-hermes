# Curriculum (graded five-job eval, versioned)

`files/curriculum/` owns the manifest, grading, and submission workflow for
the repeatable job set that measures whether the agent is actually useful.
Prompt bodies come from the configured prompt catalog. The complete
curriculum is deployed to `$HERMES_HOME/curriculum/` on every converge.

| Artifact | Role |
| --- | --- |
| `curriculum.yml` | Canonical manifest: order, budgets, expected skills, and each job's **machine-checkable `success_checks`** |
| `jobs/*.md` | Five catalog-backed prompts, materialized during converge and submitted verbatim as `POST /v1/runs` input |
| `grading-sheet.md` | Four 0-3 dimensions per job + verified-claim spot checks + the cross-job omissions check |
| `submission-runbook.md` | Turnkey submission: preflight gates, key fetch, staggered submits, collection, grading |

The jobs: `orient` (verified self-orientation), `reposweep` (read-only
GitHub triage), `splunk` (one deep investigation via the bundled
splunk-monitor skill), `apps` (fleet health: log errors cross-referenced
with repo issues; files capped `[hermes-fleet-health]` issues through the
agent's own PAT flow), `improve` (evidence-based self-improvement; files
capped `[hermes-improve]` issues). `success_checks` are evaluated from the
run object, event stream, and GitHub — never the job's own summary.

Layer-1 asserts guarantee the manifest is always executable: unique job ids,
every `prompt_file` mapped to an immutable catalog artifact, and a non-empty
`success_checks` list per job.

## Runner-enforced tool policy (per platform)

A submitted `input` — and everything a job retrieves while running — is
untrusted text that can carry prompt injection. The **runner's toolset
resolution**, not the prompt, decides what each platform may load; injected
instructions cannot widen a toolset list the runner never registered. Policy
is plain data in `defaults/main.yml`:

| Layer | Rendered as | Scope |
| --- | --- | --- |
| `hermes_agent_disabled_toolsets` | `agent.disabled_toolsets` | Global deny floor; no allowlist can widen past it |
| `hermes_agent_api_server_toolsets` | `platform_toolsets.api_server` | API-submitted runs (untrusted input) |
| `hermes_agent_cron_toolsets` | `platform_toolsets.cron` | The scheduled fleet (upstream also hard-blocks cronjob/messaging/clarify in cron) |
| `hermes_agent_slack_toolsets` | `platform_toolsets.slack` | The interactive, allowed-users-gated surface |

The allowlists deliberately exclude `cronjob` (no injected persistence) and
`browser`/`delegation` (widest attack surface / cost amplification) from
every platform — the risk is the capability, not the trust level of whoever
triggered it. `api_server` and `cron` additionally exclude `clarify`
(headless: no one to answer); `slack` allows it, since that rationale doesn't
hold for an interactive human-in-the-loop surface. Layer-1 asserts fail the
converge if any excluded toolset creeps back into an allowlist, if a denied
toolset is simultaneously allowlisted, or if any allowlist goes empty.
Enabled MCP servers (splunk/context7) layer onto the allowlists by
upstream's platform-tools semantics. `hermes_agent_slack_toolsets` renders
only when the Slack bot token is set, matching the other Slack-gated config.

## Brain-health watchdog (no cron-failure spam)

The cron fleet uses one configured brain without a fallback. Each run uses a
fresh, stateless session, and failures are delivered even when the prompt
requests silence. If the brain is unavailable, cron failures can repeat without
notifying the operator that the brain is down.

The watchdog probes the brain with a `systemd` timer and manages
brain-dependent cron jobs when the service changes state:

1. **Probe** the default brain through its configured endpoint with a one-token
   completion. This detects connection failures and unresponsive completions.
2. **Debounce** — declare DOWN after `down_after` consecutive failures and UP
   after `up_after` successes.
3. **On a transition** — pause or resume the configured brain-dependent cron
   jobs, verify their state with `hermes cron list --all`, and send one
   notification. User and agent jobs are not changed.
4. **Coalesce flaps** — combine repeated state changes during
   `flap_cooldown_seconds` into one summary.

Pausing prevents repeated failures while the brain is unavailable. The watchdog
uses the same Slack configuration as the seeded cron fleet.

Cron failures are delivered by the upstream cron failure path and cannot be
translated or filtered by this role. The watchdog pauses jobs when the brain is
unavailable; an isolated transient failure can still be delivered.

| Variable | Default | Meaning |
| --- | --- | --- |
| `hermes_agent_brain_watchdog_enabled` | `true` | Deploy + start the watchdog timer |
| `hermes_agent_brain_watchdog_interval` | `180s` | Probe cadence (`OnUnitActiveSec`) |
| `hermes_agent_brain_watchdog_probe_timeout` | `45` | Per-probe curl deadline (seconds) |
| `hermes_agent_brain_watchdog_down_after` | `3` | Consecutive fails → pause + alert |
| `hermes_agent_brain_watchdog_up_after` | `2` | Consecutive oks → resume + alert |
| `hermes_agent_brain_watchdog_flap_cooldown_seconds` | `3600` | Post-cycle window that coalesces further edges into one summary |
| `hermes_agent_brain_watchdog_ntfy_topic` | configured | notification topic |
| `hermes_agent_ntfy_publish_token` | `''` | Optional bearer token for the ntfy hub; shared by every hermes_agent ntfy publisher |
| `hermes_agent_brain_watchdog_healthcheck_url` | `''` (environment variable) | External deadman OK-ping target; empty = ping skipped |

## Telling a watchdog pause from a human pause

`hermes cron list --all` shows a job as paused either way — it does not record
*who* paused it. Two things distinguish the two cases without adding any new
state:

- **The watchdog's own state file**, `$HERMES_HOME/brain-watchdog/state`
  (`up` or `down`). If it reads `down`, the watchdog itself paused the seeded
  fleet on a debounced probe failure. If it reads `up` while jobs are still
  paused, the watchdog did not do it — look for a human cause instead
  (`recover-hermes-queue.yml` or a manual `hermes cron pause`).
- **Whether the timer is even running**: `systemctl is-active
  hermes-brain-watchdog.timer`. The queue-recovery playbook explicitly stops the
  timer *before* pausing anything by hand, precisely so the watchdog cannot
  race a deliberate pause or auto-resume mid-maintenance. An inactive timer
  during a paused fleet is conclusive: this is not the watchdog.
- **The audit trail**: every watchdog-driven edge is logged with
  `logger -t hermes-brain-watchdog`, so `journalctl -t hermes-brain-watchdog`
  gives an exact "down at ${time}" / "up at ${time}" history alongside the
  ntfy page it already sent. A human pause instead shows up in the
  Ansible/Terrakube run history for whichever playbook ran.

## Watchdog self-monitoring

The watchdog sends an external deadman ping after each healthy probe. The
external service can alert when the watchdog stops running; an empty
`hermes_agent_brain_watchdog_healthcheck_url` disables the ping.

A systemd `OnFailure=` handler sends an urgent notification when a probe
process crashes. Normal brain state changes exit successfully and use the
watchdog's transition notifications. Systemd `StartLimit*` settings limit
repeated crash notifications.

The alert script path and `StartLimit*` thresholds are defined in the alert
unit template and task file rather than role variables.
