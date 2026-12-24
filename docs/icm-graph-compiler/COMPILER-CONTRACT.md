# ICM Graph Compiler Contract

Status: V1 IMPLEMENTATION CONTRACT

## Commands

V1 core:

```text
icm audit
icm init
icm refresh
icm validate
```

Planned graph-derived operational views:

```text
icm status
icm handoff
```

Later commands may include `impact`, `promote`, `diff`, and `repair`, but they are not allowed to expand v1 scope unless explicitly accepted by a tracked PR.

## `icm audit`

Purpose: inspect repository evidence and produce a graph proposal plus unresolved questions.

Rules:

- must not silently modify application files;
- must identify authoritative repository evidence before inference;
- must distinguish observed facts, derived relationships, and unresolved questions;
- must not fabricate project requirements;
- must support dry-run/report-only operation;
- proposed graph output must validate before it can become canonical.

## `icm init`

Purpose: materialize approved canonical graph/state and required projections.

Rules:

- validate before write;
- detect conflicts;
- preserve protected and unrelated state;
- be idempotent for unchanged input;
- produce a bounded diff;
- fail rather than overwrite ambiguous existing canon.

## `icm refresh`

Purpose: safely rebuild compiler-owned canonical graph state after authoritative repository inputs change.

Rules:

- dry-run by default;
- requires an initialized graph and source freshness receipt;
- refuses untracked/manual graph mutations;
- permits interrupted-refresh recovery only when the current graph exactly equals a fresh audit candidate;
- stages graph replacement with rollback protection;
- regenerates projections and source receipt only after candidate validation.

## `icm validate`

Purpose: evaluate repository, graph, lifecycle, projections, evidence, and protected-state contracts.

Required classes:

- schema/version validation;
- node ID uniqueness;
- edge endpoint/type validity;
- broken reference detection;
- execution-cycle detection;
- lifecycle transition validation;
- required evidence/acceptance linkage;
- protected-state rules;
- generated-projection drift where applicable.

Diagnostics must be deterministic and machine-readable in addition to concise human output. Exit codes must be CI-safe.

## Authority boundaries

The compiler may:

- read repository state;
- build proposed graph structure;
- write approved canonical graph/state;
- render generated projections;
- report violations and unresolved questions.

The compiler may not:

- invent unresolved project facts;
- bypass protected-state policy;
- declare certification without required evidence;
- make an external graph service authoritative;
- treat conversation memory as stronger than repository canon.

## Failure philosophy

Certification-relevant uncertainty fails closed. Advisory incompleteness may warn only when the schema/policy explicitly classifies it as non-blocking.

## Determinism

For equivalent canonical input and compiler version:

- node/edge ordering is stable;
- rendered projections are stable;
- diagnostics are stable in classification and identifiers;
- a repeated no-op init does not create churn.
