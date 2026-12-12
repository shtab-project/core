# Shtab roadmap

Updated 2026-12-12. See the [backlog](../TODO.md) for completion status.
The [original design](https://github.com/shtab-project/core/blob/73836a6/docs/PLAN.md)
records the earlier architecture and decisions. This document distinguishes
what ships from proposed work.

## Product direction

One installation serves one organization on its own infrastructure. People
have a private workspace and share organization-wide tasks and notes. The
next product goal is collaboration inside projects with explicit membership.
Plugins can expose the same operations to authorized AI clients through MCP.

## Current architecture

- Nginx serves the production React application and proxies API and MCP requests.
  Native macOS development uses Vite. PostgreSQL stores core and plugin data.
  Redis stores invitation state, login throttling, session revocations and MCP tokens.
- FastAPI runs trusted plugins in one process. Each plugin owns its tables and
  migrations and registers routes at startup. The browser loads Web Components
  from the same origin. A missing plugin can prevent startup. Keep plugin files
  and database backups together. See the [contract](../PLUGIN_CONTRACT.md).
- Accounts are invitation-only. Passwords use Argon2id. HttpOnly cookies carry
  short-lived access tokens and rotating refresh tokens. Disabling an account
  revokes browser sessions and MCP tokens. Use HTTPS for external access.
- Administrators manage users and installations. Trusted users and administrators
  can edit shared notes and manage shared tasks. Authors manage their own tasks.
  Other assignees can change status. Private scopes belong to the signed-in user.
- Todo stores one JSON snapshot per workspace with a revision and a 5,000-task
  limit. A concurrent edit can yield HTTP 409 even for unrelated tasks. Images
  are separate records. Notes use individual entries and workspace revisions.
- Today supports widget registration. The shipped Todo and Notes manifests
  currently register pages only. Project models, repositories and services
  exist, but project screens, scoped plugin data and membership APIs are pending.

## Delivery sequence

1. **Stabilization.** Keep published versions, catalog commits, CI and backups
   aligned. Require a clean install, recovery check and working dependency probes
   before rolling out updates. See [recovery](BACKUPS.md).
2. **Everyday work.** Prioritize reliable deadlines, Today, shared refresh,
   reminders and recovering edits. Keep user drafts intact on conflicts.
3. **Project collaboration.** A creator owns a project and invites existing
   accounts. Members see project content. Restricted tasks are visible to the
   author and explicitly permitted participants. Administrative roles alone
   should not reveal private projects. Test access through both HTTP and MCP.
   Establish ownership transfer and retention rules before deletion features.
4. **Extensions.** Consider [video publishing](VIDEO-PLUGIN-PLAN.md) and
   [SEO analytics](SEO-PLUGIN-PLAN.md). These are design proposals. Other
   candidates include search with Russian morphology, note revisions and export,
   collaborative editing, messaging, monitoring and a Bitrix24 bridge.

## Open decisions

- Choose an off-host backup destination, encryption key management and recovery targets.
- Decide how to coordinate plugin upgrades across workers before horizontal scaling.
- Evaluate separate services and isolated origins before supporting untrusted code.
- Decide on OAuth client support, external connectors and background job infrastructure.
- Agree on project visibility, archive policy and migration rollback criteria.
