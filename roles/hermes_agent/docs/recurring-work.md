# Recurring work is all plain cron now — Kanban is ad-hoc/follow-up only

Maintenance runs daily 06:00-07:00 UTC (long jobs use 04:00-10:00 UTC).
`splunk-status-digest` checks fired backup alerts once daily after 10:00 UTC
and posts only new findings.

Every recurring workload is a direct-deliver cron job configured by
`hermes_agent_direct_cron_jobs` and reconciled by
`tasks/reconcile_direct_cron.yml`. Each job runs on its own schedule and
delivers to Slack. Most run an isolated LLM session; a job with
`no_agent: true` runs its script without one. The task board handles ad-hoc work and
follow-up cards created by cron jobs.

**Paused (wall clock).** `hermes-nightly-wiki`,
`splunk-triage`, `splunk-security`, `anomaly-hunt`, `review`, `backlog-sweep`
and `repo-scorecard` each exceed the 1800s wall clock — `enabled: false` in
`hermes_agent_direct_cron_jobs` plus a `cron pause` task
(`tasks/cron_reconcile.yml`) disable them without deleting the definitions.

`zammad-review` runs in the `homelab-admin` profile with the
`dryvist/zammad-incidents` skill. It is enabled only when the Zammad URL and
token, the primary gateway's Slack credentials, and the profile's routed
channel are configured. Delivery goes through the primary gateway's
`profile_routes`; the named profile does not hold Slack credentials.

## Cron behavior

- **Profile selection** — each job can set a `hermes_home:` override. The
  persistent gateway processes each configured profile and delivers its Slack
  output through the profile's configured route.
- **`max_runtime`** — the role bounds every agentic cron conversation with a
  monotonic wall clock, independent of the upstream reset-on-activity timeout.
  Script-only jobs use their native script timeout.
- **`max_retries`** — the native cron interface does not provide a per-job
  retry setting.
- **Outcome-based delivery split** (`channel_when_healthy`, used by the status
  job) — `--deliver` takes exactly one fixed target. The quiet
  footer ends with bare `[SILENT]` when the healthy destination equals the
  delivery destination; no separate healthy post or heartbeat is sent.
- **An identity's main channel is refused as a target.** While an identity's
  `hermes_agent_refuse_main_channel_targets` is on (the default for every identity
  except `hermes`), every entry of its jobs' deliver, failure and healthy-footer
  values must be empty, `local`, `log`, or `slack:<ID>` with an upper-case ID other
  than its home channel. An installed job with a refused delivery or failure target
  is edited by id to local delivery and failure, then read back. If the read-back is
  not exactly `local` on both, each target is edited separately and read back again.
  If that still does not prove it, the job is withdrawn and read back. An installed
  job whose healthy footer names the main channel in any form, or names a channel that
  cannot be shown to be another one, has the whole job withdrawn and read back, because
  the footer is prompt text that an edit does not change. A job is never paused: the brain watchdog
  resumes paused seeded jobs. The converge fails and names the job when no read-back
  proves it stopped posting, and an unreadable job store fails it too. Every refused
  target fails the converge until it is corrected.

**Every direct-cron job posts a full report, not a sentence**, and every one
carries the anti-fabrication evidence contract — both live in the pinned
prompt catalog (`hermes-direct-cron-footer.md` and its quiet-when-healthy
variant, appended to every job's prompt in `reconcile_direct_cron.yml` with
`${DELIVER}` and `${CHANNEL_WHEN_HEALTHY}` filled in).
check that guarantees new prompt text keeps doing so.

| Variable | Default | Meaning |
| --- | --- | --- |
| `hermes_agent_direct_cron_jobs` | — | the plain-cron job table (name, schedule, prompt var, skill, deliver target) — every recurring workload, 28 entries |
| `hermes_agent_slack_hermes_all_channel` | home channel id | default delivery channel for the agent's work reports |
| `hermes_agent_slack_splunk_channel` | work channel | destination for new Splunk findings |
| `hermes_agent_cron_failure_deliver` | local when unset | native destination for failed cron runs |
| `hermes_agent_superseded_kanban_enqueuer_cron_names` | — | legacy per-card enqueue jobs removed during converge |

## Master board digest (`kanban-digest`)

One report covering **everything the board did since this digest last ran** —
cards completed (with the worker's own summary, not just a title), cards that
failed, retried or **exited open** (the run ended and the card never reached a
settled column), and cards still running past their own `max_runtime`. It is the
report that makes per-workload digest crons redundant.

`--no-agent --script`, same contract as the script-fed Splunk digests: the script
reads `kanban.db` **read-only** (`mode=ro`) and its stdout is delivered verbatim.
No LLM and no network in the fact path, which is the point — this is the surface
that announces a wedged board, and a wedged board is usually a wedged brain. For
the same reason it is deliberately **absent from
`hermes_agent_seeded_cron_names`** so brain-fleet reconciliation cannot pause
the digest that reports a wedged board.

`hermes kanban` has no "every run that ended since T" query — `list --json`
carries task rows whose `result` column is null, and per-attempt outcome and
summary live in `runs --json <task_id>`, one task id at a time. One read-only SQL
query over `task_runs` replaces a per-card subprocess fan-out.

"Since the previous run" is a schema-versioned state file beside the Splunk
digests' state. Missing or corrupt degrades to one scheduling interval and
**says so** in the post; a broken read is delivered as an explicit `FAILED` line,
never as silence (an empty post would read as a healthy board).

**Quiet runs stay silent.** A run with no completion, failure, retry, overrun,
or degraded read to report returns `[SILENT]`; it never sends a periodic
heartbeat. Real activity and degraded reads remain visible on the work surface.

| Variable | Default | Meaning |
| --- | --- | --- |
| `hermes_agent_kanban_digest_interval_minutes` | `15` | the only place the cadence is written; schedule and fallback derive from it. Steady state hourly |
| `hermes_agent_kanban_digest_heartbeat_hours` | `0` | quiet-post ceiling; zero disables heartbeat posts |
| `hermes_agent_kanban_digest_cron_schedule` | derived | never set by hand |
| `hermes_agent_kanban_digest_channel` | `hermes_agent_digest_slack_channel` | delivery surface; never a literal id |
| `hermes_agent_kanban_digest_enabled` | derived | Slack bot + app tokens + channel set. No Splunk or brain dependency |

## Script-fed Splunk triage digests (`hermes_agent_triage_jobs`)

One template (`templates/splunk-triage.py.j2`) rendered once per job; adding a
job is config, not code. Both jobs report **error signatures**, not host volume.

Each report groups normalized error signatures with their counts and affected
sources:

```text
:rotating_light: *NEW* `service[<pid>]: <timestamp> [ERROR] storage: failed to reach peer=<address>:<port>`
    <count> events in the 1h window, absent from the previous run · service-a
`systemd[<pid>]: Failed to mount <unit>`
    <count> events (was <count>) · <source-count> sources: service-a, service-b
```

Signatures are produced in Splunk by an ordered `rex mode=sed` chain that
normalises timestamps, pids, IPs, hex ids and finally bare digits. **The order
is load-bearing**: put the catch-all digit rule before the timestamp rule and an
ISO timestamp becomes `<n>-<n>-<n>T<n>:<n>:<n>`, splitting one fault across as
many signatures as it has distinct timestamps. A test pins the ordering.

Under-normalising is the safe direction and over-normalising is not: an
unrecognised varying token splits one fault into several signatures (visible and
fixable), while an over-broad rule merges genuinely different faults into one
(invisible, and it hides the thing you needed).

> **The MCP ignores `earliest`.** Put time bounds directly in SPL so each
> query uses the intended window. Keep passing the argument for server
> implementations that apply it. `splunk-status-digest` uses a 24-hour window.

Prompt bodies resolve from the floating `v1` catalog. `hermes_agent_catalog_prompt_sources`
maps prompt variables to `prompt_file` or ordered `prompt_files` references. Shared
fragments precede their consumers. Optional `template_vars` maps catalog template
inputs to role variables. Template lookups expand those inputs and strip each file's
frontmatter; parts join without separators or trimming. Direct cron job entries also
accept `prompt_files`. Explicit prompt-variable overrides take precedence.

## Model lane for agentic crons

Model selection is native per job: `hermes cron create --model` stores a pin,
and the scheduler resolves each fire as per-job pin > `cron.model` fleet
default > the main model. Direct-cron entries expose it as an optional
per-entry `model` key; an entry without one uses `hermes_agent_cron_model`.

Agentic crons require a model context window of at least 64,000 tokens. The
small lane advertises at most 32,768 tokens, so it cannot run these crons.
Per-job model pins do not override the context minimum. Script-only crons do
not use a model.
