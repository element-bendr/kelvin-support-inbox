# Repository Context

## Identity

Project: <replace-with-project-name>
Repository: <replace-with-owner/repository>
Purpose: <replace-with-one-sentence-purpose>

Repository class: <production-system | client-code | research | documentation/archive | mixed>
Risk tier: <low | medium | high>
Runtime/dependency role: <standalone | feeds-other-systems | consumed-by-other-systems | both>
CI policy: <required | optional | none>

## Authority

This repository is authoritative for this project's implementation, decisions, and project-specific durable context.

Reusable ICM methodology and tooling are governed by `element-bendr/icm-repo-template`.

## Architecture boundaries

In scope:
- <define>

Out of scope:
- <define>

External systems / dependencies:
- <define or none>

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
- <project-specific protected state>

## Entry path

Read `AGENTS.md`, then this file, then `HANDOFF.md`, then the active workflow contract if one exists.

## Working rules

- substantial or risky changes use isolated branches/worktrees;
- project decisions are recorded before implementation when they materially affect scope or architecture;
- production dependencies must be production-ready before adoption;
- validation matches the actual change class and blast radius;
- status requests do not trigger unnecessary rescans.

## Template adoption

Before substantive implementation begins:

1. replace all `<replace-with-...>` and `<define>` placeholders in this file and `HANDOFF.md`;
2. record repository class, risk tier, dependency role, CI policy, and protected state;
3. record the template source commit/version;
4. create the first project decision or managed workflow contract when substantial work is planned;
5. run `python3 scripts/icm_sync.py` and commit `.icm/`; its `pre-commit` hook keeps the graph fresh after later edits;
6. run `python3 scripts/bootstrap_check.py`.
