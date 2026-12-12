# Shtab backlog

Updated 2026-12-12. [Roadmap and design decisions](docs/PLAN.md).
Checked items have implementation or verification evidence. Future priorities
are proposals. Keep the release table in [README](README.md) current.

## Stage 1 — stabilization

- [x] Preserve local changes in the three repositories and publish versioned releases.
- [x] Pin Todo 0.4.0 and Notes 0.1.5 by tag and commit, including MCP entry points.
- [x] Confirm a new installation mounts both plugins and rejects anonymous requests.
- [x] Check task persistence across an API restart with an authenticated session.
- [x] Restrict Swagger and its schema to administrators. Redirect browser navigation to login.
- [x] Register task and note tools through the core MCP gateway.
- [x] Document the actual architecture, local startup, upgrade limits and recovery.
- [x] Run automated checks for every repository, including PostgreSQL and Redis in core CI.
- [x] Add daily backup jobs and verify each database dump in isolated PostgreSQL.
- [x] Report dependency failures through HTTP 503 on /api/health.

## Stage 2 — daily use

- [ ] Keep local wall time for repeats across daylight saving changes. Test Amsterdam and Moscow.
- [ ] Add a Today widget for overdue tasks and tasks due today, with completion counts.
- [ ] Refresh shared changes without discarding in-progress edits.
- [ ] Add reminders and mentions with user preferences.
- [ ] Add comments and an activity history, then trash and recovery.
- [ ] Implement a catalog upgrade flow with compatibility checks and rollback.
- [ ] Add encrypted off-host backups and alerts for missed backups.

## Stage 3 — teams

- [ ] Design project roles, owner transfer, removal and data retention.
- [ ] Add membership API and screens, project-level plugins and scoped access tests.
- [ ] Migrate task snapshots to individual rows while preserving IDs, images and series.
- [ ] Add project notes, restricted tasks, observers, multiple assignees and tags.

## Stage 4 — integrations

- [ ] Extend MCP with editing, search and project permissions.
- [ ] Evaluate background jobs, video publishing and SEO analytics.
- [ ] Evaluate Direct AI Control, monitoring, messaging and Bitrix24 integration.
