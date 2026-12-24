# Repository initialization

Tracking: #16

`icm init` promotes an approved audit graph into canonical Git-backed graph storage and generates human-readable structural projections.

## Safety model

Default:

```bash
python3 scripts/icm.py init
```

is a dry run.

Mutation requires:

```bash
python3 scripts/icm.py init --write
```

Before writing, init:

1. loads `.icm/audit/proposal.json` when present, otherwise performs a fresh deterministic audit;
2. validates the complete candidate graph;
3. pre-renders projections;
4. checks for conflicting existing canonical graph state;
5. writes only when no conflict exists.

## Conflict rule

`init` is creation/promotion, not migration.

If canonical `.icm/graph/` state already exists and differs from the candidate, init fails closed. A later explicit migration/update workflow must own graph evolution.

## Idempotence

Running init repeatedly with the same canonical input produces no graph/projection changes and reports `already_initialized=true`.

## Folder structure

The existing repository folder structure remains authoritative organization for authored project artifacts. Init adds machine state under `.icm/`; it does not flatten or replace the repository.

## Source freshness receipt

A successful initialization also writes:

```text
.icm/state/source.json
```

The receipt binds the canonical graph to:

- the audit-contract version;
- the audit-input fingerprint used for initialization;
- the exact canonical graph fingerprint written by the compiler.

This receipt is required for graph-enabled repositories. It lets validation distinguish source drift from untracked canonical-graph mutation.
