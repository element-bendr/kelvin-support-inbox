# Graph structural validation

Tracking: #12

PR04 introduces semantic validation over the record/storage contracts frozen in PR02 and PR03.

## Failures

The validator emits deterministic diagnostics for:

- invalid record shapes covered by the common v1 contract;
- node/edge duplicate IDs;
- node ID/type-prefix mismatch;
- missing edge endpoints;
- forbidden self edges;
- illegal edge endpoint type combinations;
- `contains` cycles;
- `supersedes` cycles;
- execution ordering cycles across workflow/stage/task dependencies;
- orphan execution nodes.

Disconnected knowledge nodes emit `WARN`; an isolated `project` root is permitted. This lets incomplete knowledge be surfaced without pretending it is an execution-safe workflow.

## Diagnostic shape

```json
{
  "severity": "FAIL",
  "code": "edge.missing-target",
  "subject": "edge.task-dep",
  "message": "target node does not exist: 'task.missing'"
}
```

Diagnostics are sorted deterministically. Overall status is:

- `FAIL` if any failure exists;
- `WARN` if warnings exist and no failure exists;
- `PASS` otherwise.

## Boundary

This validator does not yet implement protected-state policy, lifecycle transition policy, generated-projection drift, or evidence sufficiency. Those remain owned by later bounded PRs.
