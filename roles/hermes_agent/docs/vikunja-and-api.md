# Vikunja bridge (the operator's board drives Hermes)

The Kanban fleet above is the *recurring* half of the board. The Vikunja bridge
is the *on-demand* half: it lets the operator run Hermes entirely from their own
Vikunja board, without touching Hermes directly.

`hermes-vikunja-bridge.service` is a stdlib-only poll daemon
(`templates/vikunja-bridge.py.j2`) that does three things per tick:

- **intake** — an undone **Ready** task carrying the intake label becomes a card
  via `hermes kanban create --idempotency-key vikunja-<task id>`. The task then
  moves to **In Progress** and gets a comment naming the card.
- **reconcile** — each tracked card is read out of `kanban.db` (READ-ONLY, same
  posture and source as `kanban-digest.py`). Once its run has settled, the
  recorded outcome is written back: a summary comment, a move to **Done** or
  **Blocked**, and `done` on success.
- **ledger** — the task-to-card mapping is a schema-versioned JSON file in the
  Hermes state dir, beside the digests' state.

**Nothing in the relay path is written by a model.** Every comment the bridge
posts is either a literal card id or a summary string copied verbatim out of
`kanban.db`. The LLM does the work *inside* the card; the bridge only reports
what the board recorded — so a wedged or unloaded brain surfaces as a real
`FAILED` comment instead of a plausible-sounding success.

**Single writer.** The card body explicitly forbids the worker from touching
Vikunja itself. One path to the operator's board means two surfaces can never
show contradictory verdicts for the same card.

**It does not use the Vikunja MCP route.** `hermes_agent_vikunja_mcp_enabled`
stays `false`. Every operation the bridge performs — bucket move, comment,
`done` — is a *write*, and the gateway's `/vikunja` route is read-only by
construction (the sidecar holds a READ token). Enabling it would buy the bridge
nothing while adding the documented per-session "failed initial connection"
park, since the route is still not seeded. Flip that flag when the agent should
*read* the board conversationally — an unrelated decision.

## Endpoint behavior

The bridge moves tasks with `POST`; updating a task does not move it between
buckets. It reads tasks from `/views/{v}/tasks`; the buckets endpoint does not
include task records. These endpoints let the bridge map bucket ids and select
ready tasks with the permissions it needs.

**Concurrency** is *not* managed here. `kanban.max_in_progress` already bounds
how many workers the shared serving deployment carries, and stays the single
source of truth. `hermes_agent_vikunja_bridge_max_intake_per_tick` is only a
rate limit, so one bulk paste into Vikunja cannot create fifty cards at once.

| Variable | Default | Meaning |
| --- | --- | --- |
| `hermes_agent_vikunja_bridge_enabled` | `false` | opt-in — it writes to the operator's real board |
| `hermes_agent_vikunja_bridge_project` | `Hermes` | Vikunja project whose Kanban view is polled |
| `hermes_agent_vikunja_bridge_bucket_ready` | `Ready` | the only **required** bucket — where intake reads from |
| `hermes_agent_vikunja_bridge_bucket_in_progress` / `_done` / `_blocked` | `In Progress` / `Done` / `Blocked` | optional; a missing one skips its move |
| `hermes_agent_vikunja_bridge_intake_label` | `hermes` | second explicit opt-in. Empty means every undone Ready task is fair game |
| `hermes_agent_vikunja_bridge_max_intake_per_tick` | `3` | rate limit, not a concurrency limit |
| `hermes_agent_vikunja_bridge_card_assignee` | `""` | `kanban.default_assignee`, or a name in `hermes_agent_profiles` (asserted) |
| `hermes_agent_vikunja_bridge_token` | `env HERMES_VIKUNJA_API_TOKEN` | **operator-supplied**; see below |

## The credential

`HERMES_VIKUNJA_API_TOKEN` holds a write-scoped Vikunja API token. The role
resolves it from the configured secret provider or converge environment. The
token needs only the project, view, task, and comment operations listed below.

| Group | Actions | Used for |
| --- | --- | --- |
| `projects` | `read_all`, `views_buckets_tasks` | find the project by title; the bucket move |
| `projects_views` | `read_all` | find the Kanban view |
| `projects_views_tasks` | `read_all` | buckets **with** their tasks |
| `tasks` | `read_one`, `update` | mark done |
| `tasks_comments` | `create` | relay the card's result |

The project and view permissions are separate scopes. If the bridge is enabled
without a token, converge fails.

## Inbound job-submission API (sanctioned non-exec path)

The upstream `api_server` gateway platform, enabled when
`hermes_agent_api_server_key` is present (bao-first, `secret/ai/hermes`
`HERMES_API_SERVER_KEY`). It is the **sanctioned way to submit work to the
agent without touching the guest** — no `pct exec`, no SSH-in-and-run:

- `POST /v1/runs` — enqueue an agent run (`{"input": "<prompt>"}`),
  returns `202` + `run_id`; poll `GET /v1/runs/{run_id}` (or stream
  `/v1/runs/{run_id}/events`).
- `/api/jobs` — full cron-job CRUD (create/pause/resume/run), the REST
  equivalent of `hermes cron …`.
- `GET /health` — unauthenticated liveness (everything else requires
  `Authorization: Bearer <key>`; upstream refuses to start the platform
  keyless).

The API uses the configured gateway endpoint, and the deployment firewall
controls access. Unlike the webhook receiver below, this API accepts arbitrary
job submissions rather than only pre-declared event triggers. The
post-converge gate probes `/health` and asserts a keyless `POST /v1/runs`
is refused with 401.

Concurrency is capped by `hermes_agent_api_max_concurrent_runs`, rendered as
`gateway.api_server.max_concurrent_runs`. Over-cap submissions receive
`429 + Retry-After`. The API supports per-run cancellation; this role does not
configure idempotency keys or a priority queue.
