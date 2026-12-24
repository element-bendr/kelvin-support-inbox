# Repository validation

Tracking: #17

`icm validate` is the unified validation surface for canonical graph state plus the existing hardened folder/workflow mechanics.

## Current checks

Graph:

- canonical graph exists and loads;
- source freshness receipt exists and matches the current audit inputs;
- canonical graph fingerprint matches the last compiler-written graph;
- structural schema/invariants;
- blocking unresolved state;
- unsupported claims of satisfied/certified acceptance without linked evidence.

Generated views:

- required structural projections exist;
- generated projections match canonical graph exactly.

Existing ICM workflow state:

- every discovered active/completed workflow state passes the existing workflow validator;
- active-workflow index remains coherent.

## Exit behavior

- `PASS` -> exit 0;
- `WARN` -> exit 0;
- `FAIL` -> exit 1;
- command/configuration errors -> exit 2.

This distinction lets CI separate an invalid project state from an invalid invocation.

## Boundary

Protected-resource Git diff enforcement is PR10. Rich execution lifecycle rules are PR11. PR13 integrates the final checks into reusable CI.

## Freshness failures

- `graph.source-stale`: repository audit inputs changed after graph initialization.
- `graph.untracked-mutation`: canonical graph content changed outside the tracked compiler write flow.
- `graph.source-state`: the source receipt is missing or malformed.
- `graph.source-contract-stale`: the audit contract changed and graph state must be refreshed.

These are blocking failures. They prevent a stale graph from being treated as trustworthy bounded context.
