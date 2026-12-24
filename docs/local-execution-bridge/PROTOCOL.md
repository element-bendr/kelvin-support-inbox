# Local Execution Bridge Protocol

## Records

V1 defines three canonical machine-readable records:

1. Task
2. Result
3. Review

Schemas are introduced in Stage 02.

## Task

Required semantic fields:

```json
{
  "schema_version": 1,
  "task_id": "stage06-home-mobile-overflow",
  "repository": "owner/repository",
  "workflow_id": "portfolio-world-rebuild",
  "stage_id": "06-performance-accessibility",
  "base_sha": "<exact commit>",
  "executor_profile": "bounded-implementation",
  "review_policy": "independent",
  "scope": ["single bounded objective"],
  "write_paths": ["declared/path/**"],
  "protected_paths": ["other/protected/**"],
  "protected_refs": ["refs/heads/main"],
  "validation": ["approved validation identifier"],
  "stop_conditions": ["explicit stop condition"]
}
```

Stage 02 freezes the exact field contract. Branch/ref protection and filesystem path protection are separate concepts and must not be conflated.

## Result

Required semantic fields:

```json
{
  "schema_version": 1,
  "task_id": "stage06-home-mobile-overflow",
  "status": "pass",
  "base_sha": "<exact base>",
  "candidate_sha": "<exact result>",
  "candidate_ref": "refs/heads/icm/candidates/<task-id>",
  "changed_paths": [],
  "validation": [],
  "protected_state": "unchanged",
  "blockers": [],
  "next_action": "await_review"
}
```

Result status must not imply formal ICM certification.

## Review

Required semantic fields:

```json
{
  "schema_version": 1,
  "task_id": "stage06-home-mobile-overflow",
  "candidate_sha": "<exact candidate>",
  "reviewer_profile": "independent-review",
  "verdict": "pass",
  "findings": [],
  "required_fixes": []
}
```

## Lifecycle

```text
PLANNED
→ READY
→ CLAIMED
→ RUNNING
→ TESTING
→ AWAITING_REVIEW
→ PASS
→ DONE
```

Alternative transitions:

```text
AWAITING_REVIEW → FAIL → FIX_REQUIRED → READY
RUNNING/TESTING → STOP_CONDITION → ESCALATED
CLAIMED/RUNNING → interrupted → RECOVERY_REQUIRED
```

Invalid/unexpected transitions fail closed.

## Claiming

V1 claim ownership uses an atomic Git ref creation primitive.

For task `<task_id>`, the runner attempts to create:

```text
refs/heads/icm/claims/<task_id>
```

The claim ref points to the task's exact `base_sha`.

Rules:

- ref creation is create-if-absent; an existing claim ref means the task is already claimed;
- the runner must never force-update an existing claim ref;
- the runner must verify the created ref resolves to the declared `base_sha` before execution;
- claim metadata records the runner identity and claim timestamp/sequence in the normal control-plane evidence;
- local filesystem locks are secondary process-safety only and never authoritative claim ownership;
- stale claims are not silently stolen by another runner;
- stale-claim release or takeover requires explicit coordinator policy and auditable GitHub evidence;
- ambiguous claim state fails closed.

This primitive is frozen before runner implementation so Stage 03 cannot invent a weaker locking scheme.

## Publication

Results are summarized to GitHub/repository state.

The coordinator should be able to decide the next task from:
- task;
- result;
- review;
- current workflow state;

without replaying raw local logs.

Large logs/screenshots may be retained as workflow artifacts when needed rather than committed permanently.

## Coordinator behavior

The coordinator:
- reads current task/result/review evidence;
- verifies current repository head;
- creates a bounded next task;
- does not reinterpret FAIL as PASS;
- does not ask the executor to exceed declared authority.

The executor does not self-schedule subsequent work.

## ChatGPT integration

V1 supports ChatGPT as coordinator through GitHub connector access:
- read result/review;
- inspect current branch/PR state;
- create/update the next bounded task.

Automatic event-triggered coordinator wake-up is a later integration and requires explicit authorization/configuration. The repository protocol must not depend on a chat session being continuously alive.

## Human-readable PR surface

A Stage PR may mirror machine state with concise comments:

```text
ICM TASK
task: stage06-01
status: RUNNING

ICM RESULT
candidate: abc123
tests: PASS
protected state: PASS

ICM REVIEW
verdict: PASS
```

Machine-readable repository records remain authoritative over prose comments.


## Candidate publication

A passing result is not publishable until the exact candidate commit is durable in GitHub.

The canonical ref is:

```text
refs/heads/icm/candidates/<task-id>
```

Publication is create-only by task ID. Repeating publication of the same SHA is an idempotent recovery action. A different SHA at the same candidate ref is a conflict and fails closed.

The local Git remote used for publication must resolve to the task repository. The control loop re-reads the remote candidate ref before and after independent review.
