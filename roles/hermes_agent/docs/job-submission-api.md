# Job submission API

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
