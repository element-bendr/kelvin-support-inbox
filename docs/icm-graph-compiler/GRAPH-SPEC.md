# ICM Graph Specification v1

Status: FROZEN SCHEMA CONTRACT
Tracking: #10
Architecture: `ARCHITECTURE.md`

## Canonical identifiers

Node IDs are stable, lowercase, namespaced identifiers:

```text
<type>.<slug>
```

Examples:

```text
project.icm-repo-template
workflow.graph-compiler
task.define-schema
decision.graph-native-v1
artifact.docs-architecture
```

The identifier prefix must match the node `type`. IDs are durable identity, not display titles. Renaming a title does not require changing an ID.

Edge IDs use:

```text
edge.<stable-slug>
```

Edges are first-class records because diagnostics, provenance, diffs, and later supersession need stable references.

## Node contract

Every node has:

- `schema_version`
- `id`
- `type`
- `title`
- optional `status`
- `origin`
- `attributes`

`origin.kind` is one of:

- `authored`: explicitly asserted in repository canon;
- `observed`: directly discovered from repository state;
- `derived`: deterministically inferred from canonical inputs;
- `generated`: materialized by compiler mechanics.

LLM guesses are not a fifth origin class. An uncertain interpretation becomes an `unresolved` node.

## Edge contract

Every edge has:

- `schema_version`
- stable `id`
- `type`
- `from`
- `to`
- `origin`
- `attributes`

Allowed endpoint type combinations are machine-readable in `.icm/schema/edge-rules.json`.

## Graph invariants

PR04 must enforce at least:

1. node IDs are unique;
2. edge IDs are unique;
3. every edge endpoint exists;
4. node ID prefix equals node type;
5. self-edges are rejected;
6. endpoint type pairs obey `edge-rules.json`;
7. `contains` is acyclic;
8. `supersedes` is acyclic;
9. ordering dependencies between execution nodes are acyclic;
10. schema versions are supported explicitly, never guessed.

## Knowledge graph versus execution DAG

Knowledge relationships may contain legitimate bidirectional or cyclic real-world relationships. They must not be globally forced into DAG semantics.

Execution ordering is stricter. When `workflow`, `stage`, or `task` nodes are connected by ordering relations such as `depends_on` or `blocks`, the execution subgraph must remain acyclic.

## Unresolved information

Unknown or ambiguous facts are represented as `unresolved.<slug>` nodes. They may block execution through explicit edges. Resolution requires repository evidence or an authorized human decision; absence of uncertainty from the graph is not evidence that uncertainty does not exist.

## Attributes

`attributes` is intentionally open in schema v1 so subsequent bounded PRs can add type-specific payload without breaking the common graph envelope. Stable semantics that become enforcement-critical must graduate into a versioned schema or invariant rather than living forever as informal keys.

## Storage relationship

These schemas define record shape and graph invariants. PR03 owns canonical JSONL persistence, ordering, parsing, and write safety. PR04 owns cross-record validation.

JSON graph envelopes are used for fixtures/import-export tests. Canonical repository storage remains the JSONL design frozen in the architecture decision.
