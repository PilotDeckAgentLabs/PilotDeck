# PilotDeck API Quick Reference

> **Purpose**: Fast API reference for developers integrating with PilotDeck or working in new sessions.  
> **Audience**: Backend/Integration developers, Agent clients.

For detailed Agent API guide, see [../../docs/agent/AGENT_API.md](../../docs/agent/AGENT_API.md).

---

## Base URL

**Local Development**: `http://localhost:8689`  
**Production**: Your deployed server URL

---

## Authentication

`GET /api/auth/config` returns `data.mode` (`self_hosted` or `cloud`), `emailVerification` and `passwordReset`. Self-hosted is the default. [Cloud setup and storage](CLOUD.md) describes the production entry point.

### Cloud accounts

If `data.registrationOpen` is `false`, hide registration and expect HTTP 403 for registration and registration code requests. Existing accounts can still log in. Check `passwordReset` separately.

| Method and path | JSON body or result |
| --- | --- |
| `POST /api/auth/code` | `email`, `purpose` (`register` or `reset`). Delivery requires configured SMTP. |
| `POST /api/auth/register` | `email`, `password`, `code` when enabled. Creates the account and its library, then signs in. |
| `POST /api/auth/login` | `email` (or `username`) and `password`. |
| `POST /api/auth/google/start` | `purpose` is `login` or `register`. Only explicit registration with open signup can create a library. Navigate to `data.url` in the same browser. |
| `POST /api/auth/google/link` | Signed-in owner supplies `currentPassword`, then follows `data.url` to choose the matching Google account. |
| `GET /api/auth/google/callback` | Provider redirect only. Consumes browser-bound state, then returns a 303 to a local page. Confirm the session with `/me`. |
| `POST /api/auth/set-password` | `password` for a Google-only account within five minutes of Google sign-in. |
| `POST /api/auth/google/unlink` | `currentPassword` required. Keeps the password and revokes other browser sessions. |
| `GET /api/auth/me` | Returns the same `data.user` as login, including `id`, `email` and `libraryId`. |
| `POST /api/auth/change-password` | `currentPassword`, `password`. Replaces the current session and revokes all others. |
| `POST /api/auth/reset-password` | `email`, `code`, `password`. Revokes all browser sessions for that account. Sign in again. |
| `POST /api/auth/logout` | Revokes the current browser session. |

Only offer Google sign-in when `config` returns `data.googleLogin=true`. When enabled or linked, `data.user` includes `hasPassword` and `googleLinked`. Setting a first password and unlinking return the updated `data.user`. Email recovery only resets existing passwords.

Send JSON from the same origin. Authenticated web clients echo `user.libraryId` in `X-PilotDeck-Library` on data requests, linking, unlinking, password changes and logout. A mismatch returns `409 ACCOUNT_CHANGED`. Discard stale state and reload. The server resolves the library from the session or the verified Agent credential. Never combine the two. Cloud's `admin` role means owner of one library. Instance administration and environment-based Agent credentials are self-hosted only.

### Web UI (Session Cookie)
- `POST /api/auth/login` - Login with username/password
- `GET /api/auth/me` - Check current session
- `POST /api/auth/logout` - Logout

### Admin Operations (Token Header, self-hosted only)
Header: `X-PM-Token: <PM_ADMIN_TOKEN>`

### Agent access and lifecycle

Use `X-PM-Agent-Token` with the issued secret. The [Skill](../../pilotdeck-skill/references/authentication.md) reads `PILOTDECK_TOKEN`. Optional legacy server settings `PM_AGENT_TOKEN` and `PM_TASK_WORKER_TOKEN` must differ. Remove unused shared secrets after migration. They are managed outside the Web UI. Agent requests without credentials return 401.

| Endpoint | Authority and result |
| --- | --- |
| `GET /api/access/skill.zip` | Owner session. Matching offline Skill installer and guides. |
| `POST /api/access/tokens` | Owner session. Send `name` (1–80 characters), `role` (supervisor or worker), `projectId` (existing project or null for all projects) and `expiresAt` (future ISO 8601 with offset or null). Returns 201 and `data.token` only once with metadata. |
| `GET /api/access/tokens` | Owner session. Metadata only, including id, name, role, scope, creation, last use, expiration and revocation timestamps. |
| `POST /api/access/tokens/<id>/revoke` | Owner session. Idempotent. Future requests with this credential return 401. |
| `GET /api/access/tokens/<id>/audit` | Owner session. Latest 100 authenticated uses, including denied actions. Stores time, method, route template, status and action, excluding secrets and request bodies. |
| `GET /api/agent/me` | Agent token. Returns public id, name, role, projectId and expiresAt. |

A scoped supervisor may list, read and update its project and manage tasks within it. A global supervisor can also create projects, manage unassigned work and call legacy Agent APIs. Workers only have identity and task access. Supply the public worker ID in `workerTokenId` on `assign` to restrict worker access to that credential. Without binding, trusted workers in scope can access the assignment with matching project and session. Owners and supervisors can still record receipts on behalf of a worker. The event records the authenticated identity separately. Revoke a lost credential, recall its active assignment when safe and assign a new worker. Resolve pending owner decisions first.

## Task API

Task endpoints require an admin session (owner), a configured supervisor token or a distinct worker token. Both tokens use `X-PM-Agent-Token`. Unconfigured credentials do not grant task access. The shared worker credential is intended for trusted sessions. See [Skill command examples](../../pilotdeck-skill/references/tasks.md).

| Method and path | Behavior |
| --- | --- |
| `GET /api/tasks/board` | Owner or supervisor. Returns `data.projects` (ID and name) and `data.tasks` (summaries). Optional `projectId` and `state` filters. |
| `GET /api/tasks` | Snapshots. Workers must supply `projectId` and `sessionId` and receive only active assignments. |
| `POST /api/tasks` | Owner or supervisor. Create an item with `title` and `goal`. Omit `projectId` to request routing. |
| `GET /api/tasks/<id>` | Snapshot, ordered `events` and role-specific `availableActions`. Workers must supply matching project and session parameters. |
| `POST /api/tasks/<id>/actions` | Submit `action`, current `version` and action fields. Execution receipts require matching project and session. Only the owner can route or decide approvals. Reload on HTTP 409. |

### Supervisor workflow

Owner and supervisor only. A project-scoped credential sees its own project. Requests for a different project and worker access return 403. The [Skill walkthrough](../../pilotdeck-skill/references/supervision.md) includes sample payloads.

| Method and path | Contract |
| --- | --- |
| `GET /api/tasks/workspaces?projectId=ID` | Optional filter. Includes projects with no mapping at version 0. |
| `PUT /api/tasks/workspaces/<projectId>` | Full mapping with current integer version, area, workspace, notesPath, codexProjectId, evidence and sessions. Each session has sessionId, agent, responsibility and status (candidate, confirmed, inactive). Identical current values preserve the version. Stale writes return 409. |
| `GET /api/tasks/workspaces/<projectId>/history` | Prior and current revisions, newest first. |
| `GET /api/tasks/round?projectId=ID` | Optional filter. One read transaction returns asOf, workspaces, tasks, queues of task IDs and recommended ID or null. stale overlaps assigned/running after 24 hours. No dispatch or scheduling. |

Create tasks with optional `area`, `sourceKey` and `sourceDigest` from the local scan. All actions below require the latest task version.

### Who leads the task

`executionMode` is independent of project, lifecycle state and approvals. Send `"agent"` for delegated work or `"owner"` for personal work. Include a short `executionReason` for the owner. New requests that omit the mode default to `owner`. Existing stored tasks without a mode retain `agent` behavior. Board rows, snapshots and round tasks expose both fields.

- `queues.ownerExecution` contains all open personal task IDs in scope. They never enter the automation queues, recommendation or worker inbox. The owner can record `ownerProgress` with required `detail` and optional `next` (omit to retain, send `""` to clear), `route` an unrouted task, `complete` with a note even without a project, or `revise` a completed report. Supervisors can read these tasks but cannot act on them.
- `changeExecution` requires the target `executionMode` and a nonblank reason in `detail`. It keeps the current state and is available only in `unrouted`, `todo` and `paused`. Only the owner can hand personal work to an Agent. A supervisor can return Agent work to the owner. Confirm any external work has stopped and pause or recall active assignments first. Resolve pending decisions and reviews separately. Changing the mode clears the active assignment, preserves history and grants no permission to send or execute anything.
- For a source-aware round, use the Skill's `round FILE`. Check `executionSupported` before automating. A checklist marker alone never grants approval.

### Agent-led work

- `assess` records detail and finding (open, uncertain, in_progress) before assignment. On `open` only, supply a nonblank `executionReason` to record verified context for a pre-existing Agent task without changing its mode. Optional `observedSessionId` links a thread inspected as evidence without granting worker access. The latter two block recommendation and assignment. `recover` moves a routed todo to review with provenance in detail and the normal delivery fields. It creates no worker grant.
- On a mapped project, `assign` requires workspaceVersion and a confirmed sessionId. A changed mapping blocks a pending claim. Check the external session and recall before reassigning. Projects without mappings still accept manual assignments. `sent` records a confirmed notification once per pending handoff with projectId, sessionId and detail.
- For unrouted, waiting, paused or review tasks, the owner can submit `clarify` or `complete` with nonblank `detail`. Include the matching `approvalId` whenever pending. Clarification keeps the original state and request open. The next round lists the task under `queues.clarification` with the latest note in `lastDetail`. A supervisor replies via `respond` with detail, current version and the same pending ID if applicable. The task then returns to its original queue.
- Owner-only `complete` closes any pending request without granting approval and produces a report from the note and any delivery under review. This sets `ownerCompleted` and allows a null project. Neither action invokes external jobs or edits Markdown.
- A supervisor or owner can `request` before assignment. Owner approval restores todo. During execution it restores assigned for a fresh claim. Denial pauses the task.
- `assess`, `step`, `milestone` and `request` accept artifact, effect, chart and previewPng. Delivery and recovery also accept chart and previewPng. Inline images live only in the task event history.

## API Endpoints Overview

| Category | Endpoint | Method | Auth |
|----------|----------|--------|------|
| **Meta** | `/api/health` | GET | None |
| **Meta** | `/api/meta` | GET | None |
| **Projects** | `/api/projects` | GET | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects` | POST | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects/<id>` | GET | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects/<id>` | PUT/PATCH | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects/<id>` | DELETE | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects/reorder` | POST | Session or supervisor (scope rules above) |
| **Projects** | `/api/projects/batch` | POST | Session or supervisor (scope rules above) |
| **Stats** | `/api/stats` | GET | Session or supervisor (scope rules above) |
| **Stats** | `/api/stats/tokens` | GET | Session or supervisor (scope rules above) |
| **Agent** | `/api/agent/runs` | GET/POST | Agent Token or session for GET only |
| **Agent** | `/api/agent/runs/<id>` | GET/PATCH | Agent Token |
| **Agent** | `/api/agent/events` | GET/POST | Agent Token or session for GET only |
| **Agent** | `/api/agent/actions` | POST | Agent Token |
| **Agent Ops** | `/api/agent/profiles` | GET/POST | Global supervisor or session for GET only |
| **Agent Ops** | `/api/agent/capabilities` | GET/POST | Global supervisor or session for GET only |
| **Agent Ops** | `/api/agent/usage` | GET/POST | Global supervisor or session for GET only |
| **Admin** | `/api/admin/backup` | GET | Admin Token |
| **Admin** | `/api/admin/restore` | POST | Admin Token |
| **Admin** | `/api/admin/deploy` | POST | Admin Token |
| **Admin** | `/api/admin/deploy/status` | GET | Admin Token |
| **Admin** | `/api/admin/deploy/log` | GET | Admin Token |

---

## Quick Examples

### 1. List All Projects

```bash
GET /api/projects
```

**Response**:
```json
{
  "success": true,
  "data": [
    {
      "id": "proj-abc123",
      "name": "My Project",
      "status": "in-progress",
      "priority": "high",
      "progress": 75,
      "budget": 10000,
      "actualCost": 7500,
      "createdAt": "2026-01-15T10:00:00Z",
      "updatedAt": "2026-02-11T14:30:00Z",
      ...
    }
  ]
}
```

### 2. Update Project with Optimistic Locking

```bash
PATCH /api/projects/proj-abc123
Content-Type: application/json

{
  "progress": 80,
  "ifUpdatedAt": "2026-02-11T14:30:00Z"
}
```

**Success**:
```json
{
  "success": true,
  "data": {
    "id": "proj-abc123",
    "progress": 80,
    "updatedAt": "2026-02-11T15:00:00Z",
    ...
  }
}
```

**Conflict** (if project was updated by someone else):
```json
{
  "success": false,
  "error": "Conflict: project was modified by another process",
  "current": { ... }
}
```

### 3. Create Agent Run (Idempotent)

```bash
POST /api/agent/runs
Content-Type: application/json
X-PM-Agent-Token: <your-token>

{
  "id": "run-xyz789",
  "projectId": "proj-abc123",
  "agentId": "claude-sonnet",
  "title": "Implement new feature",
  "status": "running"
}
```

**Response** (creates or returns existing):
```json
{
  "success": true,
  "data": {
    "id": "run-xyz789",
    "projectId": "proj-abc123",
    "status": "running",
    "createdAt": "2026-02-11T15:00:00Z",
    ...
  }
}
```

### 4. Append Agent Event

```bash
POST /api/agent/events
Content-Type: application/json
X-PM-Agent-Token: <your-token>

{
  "id": "evt-001",
  "projectId": "proj-abc123",
  "runId": "run-xyz789",
  "type": "action",
  "level": "info",
  "title": "Created new component",
  "message": "Successfully created timeline component system",
  "data": {
    "files": ["AgentTimeline.vue", "TimelineItem.vue", "DataViewer.vue"]
  }
}
```

**Response**:
```json
{
  "success": true,
  "data": { ... }
}
```

### 5. Agent Action (Semantic Update)

```bash
POST /api/agent/actions
Content-Type: application/json
X-PM-Agent-Token: <your-token>

{
  "id": "action-001",
  "projectId": "proj-abc123",
  "runId": "run-xyz789",
  "agentId": "claude-sonnet",
  "action": "bump_progress",
  "params": {
    "delta": 10,
    "reason": "Completed timeline implementation"
  }
}
```

**Response**:
```json
{
  "success": true,
  "data": {
    "project": {
      "id": "proj-abc123",
      "progress": 85,
      "updatedAt": "2026-02-11T15:30:00Z"
    },
    "event": {
      "id": "action-001",
      "type": "action",
      "title": "Progress updated"
    }
  }
}
```

### 6. Export Database Backup

```bash
GET /api/admin/backup
X-PM-Token: <admin-token>
```

**Response**: File download (`pm_backup_<timestamp>.db`)

### 7. Get Statistics

```bash
GET /api/stats
```

**Response**:
```json
{
  "success": true,
  "data": {
    "total": 15,
    "byStatus": {
      "planning": 3,
      "in-progress": 7,
      "completed": 5
    },
    "byPriority": {
      "high": 4,
      "medium": 8,
      "low": 3
    },
    "financial": {
      "totalCost": 125000,
      "totalRevenue": 180000,
      "netProfit": 55000
    }
  }
}
```

---

## Common Request/Response Patterns

### Success Response
```json
{
  "success": true,
  "data": { ... }
}
```

### Error Response
```json
{
  "success": false,
  "error": "Error message",
  "message": "Optional detailed message"
}
```

### Validation Error
```json
{
  "success": false,
  "error": "Validation failed",
  "details": {
    "field": "name",
    "message": "Name is required"
  }
}
```

---

## Data Types Reference

### Project
```typescript
{
  id: string                    // "proj-xxx"
  name: string
  description: string
  notes: string
  status: 'planning' | 'in-progress' | 'paused' | 'completed' | 'cancelled'
  priority: 'low' | 'medium' | 'high' | 'urgent'
  progress: number              // 0-100
  tags: string[]
  category?: string
  budget: number
  actualCost: number
  cost: { total: number }
  revenue: { total: number }
  github?: string
  workspace?: string
  createdAt: string             // ISO 8601
  updatedAt: string             // ISO 8601
}
```

### AgentRun
```typescript
{
  id: string                    // "run-xxx"
  projectId: string | null
  agentId: string | null
  title: string | null
  summary: string | null
  status: 'running' | 'completed' | 'failed' | 'cancelled'
  createdAt: string
  updatedAt: string
  startedAt: string
  finishedAt: string | null
  links: string[]
  tags: string[]
  metrics: Record<string, any>
  meta: Record<string, any>
}
```

### AgentEvent
```typescript
{
  id: string | null
  ts: string | null             // Timestamp
  type: 'note' | 'action' | 'result' | 'error' | 'milestone'
  level: 'debug' | 'info' | 'warn' | 'error'
  projectId: string | null
  runId: string | null
  agentId: string | null
  title: string | null
  message: string | null
  data: any                     // Arbitrary JSON data
}
```

---

## Agent Actions Reference

Available actions for `/api/agent/actions`:

| Action | Params | Description |
|--------|--------|-------------|
| `set_status` | `{ status: ProjectStatus }` | Update project status |
| `set_priority` | `{ priority: ProjectPriority }` | Update project priority |
| `set_progress` | `{ progress: number }` | Set absolute progress (0-100) |
| `bump_progress` | `{ delta: number, reason?: string }` | Increment progress by delta |
| `append_note` | `{ note: string }` | Append to project notes |
| `add_tag` | `{ tag: string }` | Add tag to project |
| `remove_tag` | `{ tag: string }` | Remove tag from project |

All actions support:
- `recordOnly: boolean` - Only write event, don't update project
- Automatic event creation with action details

---

## Rate Limits & Best Practices

- **No built-in rate limits** (self-hosted)
- **Idempotency**: Use unique IDs for runs/events/actions
- **Optimistic Locking**: Always use `ifUpdatedAt` when updating projects
- **Batch Operations**: Use `/api/projects/batch` for bulk updates
- **Event Append-Only**: Events cannot be modified or deleted
- **Token Security**: Store admin/agent tokens securely, never commit to git

---

## Error Codes

| Status | Meaning |
|--------|---------|
| 200 | Success |
| 400 | Bad Request (validation error) |
| 401 | Unauthorized (missing/invalid auth) |
| 404 | Not Found (resource doesn't exist) |
| 409 | Conflict (optimistic lock failure) |
| 500 | Internal Server Error |

---

## Environment Variables

```bash
PM_PORT=8689                    # Server port (default: 8689)
PM_DEBUG=0                      # Debug mode (0/1)
PM_DB_FILE=data/pm.db           # SQLite database path
PM_ADMIN_TOKEN=<secret>         # Required for admin operations
PM_AGENT_TOKEN=<secret>         # Optional, for agent API
```

---

**Last Updated**: 2026-02-11  
**API Version**: 1.0

For complete Agent API documentation with workflows and examples, see [../../docs/agent/AGENT_API.md](../../docs/agent/AGENT_API.md).
