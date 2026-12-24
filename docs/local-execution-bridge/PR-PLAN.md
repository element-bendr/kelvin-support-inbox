# Local Execution Bridge PR Plan

## PR01 — Architecture and threat model

Deliver:
- decision
- architecture
- security model
- protocol draft

Gate:
- no ambiguity about trust, authority, or public-repository execution.

## PR02 — Task/result/review schemas

Deliver:
- `icm-task.schema.json`
- `icm-result.schema.json`
- `icm-review.schema.json`
- fixtures and validation tests

Gate:
- invalid/stale/untrusted records fail closed.

## PR03 — Local runner core

Deliver:
- polling
- task validation
- atomic claim
- lock/idempotency
- worktree creation/reuse
- bounded command execution

Gate:
- cannot touch protected branch/state outside declared contract.

## PR04 — Result publication

Deliver:
- structured result writer
- exact candidate SHA recording
- summarized validation evidence
- GitHub PR/comment/check integration

Gate:
- coordinator can resume from GitHub evidence without local transcript.

## PR05 — Reviewer dispatch

Deliver:
- independent reviewer contract
- PASS/FAIL/STOP states
- fix-required transition
- reviewer evidence publication

Gate:
- executor cannot self-certify when independent review is required.

## PR06 — Recovery and security hardening

Deliver:
- crash recovery
- stale claim handling
- retry/idempotency
- trust allowlist
- fork/public-repo protections
- secret hygiene tests

Gate:
- interrupted execution cannot duplicate or silently overwrite valid work.

## PR07 — Template adoption surface

Deliver:
- child-repository template files
- local service/runbook
- configuration example
- migration/adoption docs

Gate:
- no project-specific assumptions.

## PR08 — Certification

Certify against at least:
1. static/content-focused repo;
2. application repo with local browser tests;
3. agent/system repo with staged workflow.

Gate:
- existing ICM template self-tests remain green;
- no protected-state or certification regression;
- Terra/red-team review PASS.
