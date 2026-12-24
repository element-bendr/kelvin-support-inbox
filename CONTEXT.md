# Repository Context

## Identity

Project: Kelvin support inbox
Repository: element-bendr/kelvin-support-inbox
Purpose: Explain and prioritize invented support emails offline.

Repository class: client-code
Risk tier: low
Runtime/dependency role: standalone
CI policy: optional

## Authority

This repository is authoritative for this project's implementation, decisions, and project-specific durable context.

Reusable ICM methodology and tooling are governed by `element-bendr/icm-repo-template`.

## Architecture boundaries

In scope:
- Local review, draft preparation and testing

Out of scope:
- Sending replies or live customer integration

External systems / dependencies:
- Node.js 20+ and a browser

## Task routing

| Task | Go to | Produces |
|------|-------|----------|
| Start new work from a request | `stages/01-intake/CONTEXT.md` | a brief in `stages/01-intake/output/` |

Add a row per stage. Stage contracts and rules: `docs/icm-conventions.md`.

## Protected state

Bullets are recorded as graph constraints. A bullet that starts with a backticked path, a match mode and a policy is enforced in CI, for example `` `migrations/` prefix approval-required — database migrations ``.

- main / production baseline
- secrets and credentials
- frozen or certified assets unless explicitly reopened
- Use invented inbox records only

## Entry path

Read `AGENTS.md`, then this file, then `HANDOFF.md`, then the active workflow contract if one exists.

## Working rules

- substantial or risky changes use isolated branches/worktrees;
- project decisions are recorded before implementation when they materially affect scope or architecture;
- production dependencies must be production-ready before adoption;
- validation matches the actual change class and blast radius;
- status requests do not trigger unnecessary rescans.
