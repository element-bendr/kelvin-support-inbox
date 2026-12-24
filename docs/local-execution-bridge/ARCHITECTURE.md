# Local Execution Bridge Architecture

## Goal

Turn GitHub into the durable ICM control plane while a trusted local machine performs implementation and validation.

## Control loop

```text
Coordinator / ChatGPT
        │
        │ creates bounded task
        ▼
GitHub task record / PR
        │
        │ outbound poll
        ▼
Trusted local runner
        │
        ├─ validate trust + schema + base SHA
        ├─ claim task atomically
        ├─ create/reuse isolated worktree
        ├─ dispatch executor
        ├─ run declared validation
        ├─ publish create-only remote candidate ref
        └─ publish structured result
        │
        ▼
GitHub result record
        │
        ▼
Independent reviewer
        │
        ├─ PASS
        ├─ FAIL / FIX_REQUIRED
        └─ STOP / ESCALATE
        │
        ▼
GitHub review record
        │
        ▼
Coordinator chooses next bounded task
```

## Default components

### GitHub control plane

Stores:
- task contract
- exact base SHA
- protected state
- allowed write paths
- validation commands
- result SHA
- test/browser evidence summary
- reviewer verdict
- stage/handoff pointers

GitHub does not become a hidden scheduler database. State remains normal repository/PR evidence.

### Local runner

A small Python service/CLI under `scripts/icm/`.

Responsibilities:
- poll trusted repositories/branches;
- validate task schema and trust policy;
- claim one task;
- maintain an execution lock;
- create/reuse worktree;
- dispatch configured executor;
- run deterministic validation;
- enforce protected paths and protected Git refs;
- publish the exact candidate commit to a create-only remote candidate ref;
- verify the remote candidate SHA before result/review publication;
- publish result;
- recover after interruption.

The runner must never invent scope or the next task.

### Executor

Provider/model agnostic.

The task specifies a role/profile, for example:
- bounded implementation worker
- stronger architecture worker

Executor receives only the bounded task context and required repository context.

### Reviewer

Independent from executor where required.

Returns:
- PASS
- FAIL / FIX_REQUIRED
- STOP / ESCALATE

A reviewer verdict is evidence, not permission to bypass ICM certification.

### Coordinator

Consumes structured result/review evidence and creates the next task.

This may be ChatGPT through the GitHub connector, a human, or a future authorized automation.

## Queue model

Recommended repository representation:

```text
workflow/local-execution/
  queue/
  results/
  reviews/
```

Claim ownership is represented separately by create-only Git refs under `refs/heads/icm/claims/<task-id>`.

Records are immutable by task ID where practical. State transitions should append evidence rather than silently rewrite history.

## Task lifecycle

```text
PLANNED
  → READY
  → CLAIMED
  → RUNNING
  → TESTING
  → AWAITING_REVIEW
  → PASS → DONE

FAIL
  → FIX_REQUIRED
  → READY

STOP_CONDITION
  → ESCALATED
```

## Trust boundary

Default runner accepts only tasks that satisfy all of:

- repository is allowlisted;
- branch/origin is trusted;
- task author/creator policy passes;
- task schema validates;
- base SHA exists and matches expected branch state;
- declared write paths do not intersect protected state improperly;
- commands are from approved task/stage contracts;
- task does not originate from arbitrary fork-controlled execution content.

## Security posture

The default design avoids directly attaching a persistent local workstation to arbitrary public PR execution.

Credentials remain in local environment/configuration and are never written to result files.

## Certification boundary

Local PASS is not ICM certification.

Normal lifecycle remains:

```text
local result
→ independent review
→ integration
→ exact-head certification
→ formal ICM certification
→ promotion
```
