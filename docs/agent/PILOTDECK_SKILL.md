# PilotDeck Skill

Track one verifiable outcome per task. A supervisor selects candidates and records handoffs. Project sessions claim tasks and submit evidence. The human Owner resolves project ambiguity and handles approvals. The supervisor verifies deliveries and publishes versioned reports.

From the repository root run `python pilotdeck-skill/scripts/pilotdeck.py install`. The default destination is `$CODEX_HOME/skills/pilotdeck-skill` or `~/.codex/skills/pilotdeck-skill`. Use `--skills-dir DIR` to select a different parent. Review and back up local changes before `install --upgrade`. Python 3.10+ is sufficient.

Inject the Owner-issued `PILOTDECK_TOKEN` and authorized `PILOTDECK_URL` through the host. Use HTTPS for remote services. Keep credentials out of commands, files and chats. From the installed directory run `python scripts/pilotdeck.py doctor` and `python scripts/pilotdeck.py whoami` to verify the service and identity. The [standalone Skill](../../pilotdeck-skill/SKILL.md) includes a command reference via `--help`.

- Use `scan FILE --count` locally, then review candidates before sending anything.
- Use `workspaces` to inspect project directories, documentation paths and confirmed sessions. Save full revisions with `set-workspace ID`. Export with `workspaces --markdown` only to an authorized private location.
- Use `round FILE` once per host invocation to compare a local checklist with a consistent server snapshot. Require `executionSupported: true` and select only from the filtered queues. Never dispatch `ownerExecution` or `sourceReview` items. Review duplicates, changed items and existing work. Record inspected sessions with `assess`. Submit past results with `recover` for review. A cleanup candidate still requires local verification and authorization.
- Use `projects`, `tasks`, `create` and `recommend` for authorized supervision. Writes take a UTF-8 JSON object on stdin. Read the task and its history with `get ID`. Send the current task version and action with `act ID`. Bind `assign` to the managed worker’s public `workerTokenId` and include `workspaceVersion` and a confirmed session ID on mapped projects. Prepare the brief with `handoff ID`. Only the authorized host sends messages. Record `sent` with the receipt after checking delivery. See [supervisor workflow](../../pilotdeck-skill/references/supervision.md).
- Workers add `--worker --project ID --session THREAD` to `inbox`, `get ID` and `act ID`. Stop at `request` until a human decision. Report the delivery back to the supervisor.
- Use `approvals` for outstanding requests, `reports` for accepted work and `report ID --revision 1` for a specific report version.
