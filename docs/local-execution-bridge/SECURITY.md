# Local Execution Bridge Security Model

## Principle

A local execution worker has access to a real developer machine. Therefore task origin and execution authority must be stricter than ordinary CI.

Fail closed.

## Default trust policy

The v1 local runner may execute a task only when all required checks pass:

1. repository is explicitly allowlisted;
2. task record is on an approved same-repository branch/control surface;
3. task record validates against the canonical task schema;
4. exact base SHA exists and matches the expected trusted ref;
5. task creator/origin satisfies configured trust policy;
6. write paths are explicit and do not violate protected state;
7. requested validation commands are permitted by stage/repository policy;
8. no unresolved stale claim exists for the same task;
9. no local secret is requested for publication;
10. fork-controlled code is not treated as trusted merely because it opened a PR.

## Public repository rule

A persistent local machine must not automatically execute arbitrary code from public fork pull requests.

Default public-repository operation uses outbound polling from the local runner and trusted control records authored within approved repository state.

A self-hosted GitHub Actions runner is optional future functionality and requires a separate threat-modelled mode.

## Secrets

Secrets live only in local environment/credential stores or approved secret managers.

Task/result/review records must never contain:
- GitHub tokens;
- model/API keys;
- SSH private keys;
- cookies/session credentials;
- plaintext production secrets.

Logs and evidence must redact secret-like values.

## Protected state

The runner validates declared write scope before and after execution.

Changes outside allowed paths cause failure and must not be auto-published as PASS.

Protected branches such as `main` are never execution worktrees.

The runner snapshots every task-declared `protected_refs` value before executor work and verifies the snapshot after the executor and after every validation command. The independent reviewer performs the same protected-ref check around reviewer execution. Any protected ref movement, deletion, or creation when the ref was initially absent fails closed and contaminates the run for operator inspection; it is never reported as PASS.

Production deployment requires a separate explicitly authorized workflow.

## Exact-SHA rule

Every task names an exact base SHA.

Before execution:
- base must exist;
- expected trusted branch must resolve consistently with the task's policy;
- stale base handling must be explicit.

Every result records:
- base SHA;
- candidate/result SHA;
- repository;
- branch/worktree identity;
- validation summary.

## Command execution

The runner does not accept arbitrary shell strings from untrusted PR bodies/comments.

Commands come from one of:
- repository-approved stage contract;
- allowlisted command identifier;
- trusted task record validated under repository policy.

Implementation agents may propose commands, but execution remains subject to runner policy.

## Executor/reviewer separation

When independent review is required:
- executor cannot write the reviewer verdict;
- reviewer consumes committed diff/evidence;
- FAIL cannot be silently converted to PASS by executor;
- coordinator creates a bounded fix task.

## Recovery

Claims require an owner, claim timestamp/sequence, and deterministic task ID.

Crash recovery must distinguish:
- safe resume;
- stale claim;
- completed result already published;
- ambiguous state.

Ambiguous state escalates rather than re-executing blindly.

## Audit

Retain sufficient evidence to reconstruct:
- who/what created task;
- exact base;
- claim;
- execution result;
- candidate commit;
- validations;
- reviewer verdict;
- coordinator next action.

The audit trail should not require access to raw model chain-of-thought or private local transcripts.
