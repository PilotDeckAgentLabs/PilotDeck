# PilotDeck Skill

Track one verifiable outcome per task. A supervisor selects candidates and records handoffs. Project sessions claim tasks and submit evidence. The human Owner resolves project ambiguity and handles approvals. The supervisor verifies deliveries and publishes versioned reports.

From the repository root run `python pilotdeck-skill/scripts/pilotdeck.py install`. The default destination is `$CODEX_HOME/skills/pilotdeck-skill` or `~/.codex/skills/pilotdeck-skill`. Use `--skills-dir DIR` to select a different parent. Review and back up local changes before `install --upgrade`. Python 3.10+ is sufficient.

Inject the Owner-issued `PILOTDECK_TOKEN` and authorized `PILOTDECK_URL` through the host. Use HTTPS for remote services. Keep credentials out of commands, files and chats. From the installed directory run `python scripts/pilotdeck.py doctor` and `python scripts/pilotdeck.py whoami` to verify the service and identity. The [standalone Skill](../../pilotdeck-skill/SKILL.md) includes a command reference via `--help`.

- Use `scan FILE --count` locally, then review candidates before sending anything.
- Use `workspaces` to inspect project directories, documentation paths and confirmed sessions. Save full revisions with `set-workspace ID`. Export with `workspaces --markdown` only to an authorized private location.
- Use `round FILE` once per host invocation to compare a local checklist with a consistent server snapshot. Review duplicates, changed items and existing work. Record inspected sessions with `assess`. Submit past results with `recover` for review. A cleanup candidate still requires local verification and authorization.
- Use `projects`, `tasks`, `create` and `recommend` for authorized supervision. Writes take a UTF-8 JSON object on stdin. `act ID` requires an action and current task version. Bind `assign` to the managed worker’s public `workerTokenId` and include `workspaceVersion` and a confirmed session ID on mapped projects. Prepare the brief with `handoff ID`. Only the authorized host sends messages. Record `sent` with the receipt after checking delivery. See [supervisor workflow](../../pilotdeck-skill/references/supervision.md).
- Workers add `--worker --project ID --session THREAD` to `inbox`, `get ID` and `act ID`. Stop at `request` until a human decision. Report the delivery back to the supervisor.
- Use `approvals` for outstanding requests, `reports` for accepted work and `report ID --revision 1` for a specific report version.

## Optional project status sync

This separate HTTP workflow is for global supervisors only. Task operations do not require a status file.

This skill lets an agent:
1) update the local status document,
2) sync changes to PilotDeck via Agent API,
3) preserve an auditable trail (events / runs).

## Scope

- Read/validate status YAML
- Start and finish agent runs
- Sync status changes to PilotDeck
- Write events for key changes
- Handle optimistic concurrency (updatedAt + ifUpdatedAt)

## Inputs and Config

- `statusFile`: status file path (default `pilotdeck/status.yaml`)
- `project.id`: PilotDeck project ID (required, maps to `projects.id`)
- `project.name`: project display name (required, maps to `projects.name`)
- `baseUrl`: PilotDeck API base URL (default from `pilotdeck.base_url`)
- `agentId`: agent identifier (provided by agent runtime)
- `agentToken`: inject `PILOTDECK_TOKEN` using the `X-PM-Agent-Token` header

## Recommended Flow

1) **Read status file**, parse and validate required fields.
2) **Resolve project identity**:
   - Try `GET /api/projects/<project.id>` first.
   - If 404 or missing, search by `project.name` via `GET /api/projects` (client-side filtering).
   - If not found, create via `POST /api/projects` with `name: project.name`.
   - Update status file with resolved/created `project.id`.
3) **Create run**: `POST /api/agent/runs` (include `projectId`/`agentId`/`title`).
4) **Sync project fields**:
   - Use `POST /api/agent/actions` for `status/priority/progress/tags`.
   - Use `PATCH /api/projects/<id>` for other custom fields (optional).
5) **Write event**: `POST /api/agent/events` to capture rationale.
6) **Update run**: `PATCH /api/agent/runs/<id>` with `summary`, `status`, `finishedAt`.
7) **Write back local status file**: update `sync_state.*` and `activity_log`.

## Mapping Rules

- `project.id` → `projects.id` (unique identifier)
- `project.name` → `projects.name` (display name)
- `status.lifecycle` → action `set_status`
- `status.priority` → action `set_priority`
- `status.progress` → action `set_progress`
- `status.tags` → actions `add_tag` / `remove_tag`
- Other fields (`summary` / `milestones` / `risks`) can be stored as custom project fields (optional)

## Idempotency and Conflicts

- Use stable action `id` (hash of `projectId + field + value + ts`).
- `PATCH /projects/<id>` must include `ifUpdatedAt`.
- On `409`: `GET /projects/<id>`, reconcile, update status file, retry.

## Event Convention

- `type`: `status-change` / `milestone` / `risk` / `note`
- `level`: `info` / `warn` / `error`
- `title`: short verb phrase
- `message`: rationale and impact
- `data`: `{ "before": {...}, "after": {...} }`

## Minimal API Surface

- `GET /api/projects/<id>`
- `PATCH /api/projects/<id>`
- `POST /api/agent/runs`
- `PATCH /api/agent/runs/<id>`
- `POST /api/agent/actions`
- `POST /api/agent/events`

## Failure Policy

- Network errors: check the remote state before retrying a write.
- 400/404: write an event, mark run failed.
- 409: conflict flow (fetch latest + merge + retry).
