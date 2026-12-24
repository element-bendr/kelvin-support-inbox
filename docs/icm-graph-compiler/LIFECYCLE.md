# Execution lifecycle

Tracking: #19

The execution DAG shares the graph store but has stricter semantics than the knowledge graph.

## Allowed status sets

Workflow:

```text
planned | active | blocked | certified | completed
```

Stage:

```text
pending | active | blocked | certified | stale
```

Task:

```text
pending | active | blocked | completed | certified | stale
```

## Enforced invariants

- active or terminal execution cannot depend on a non-terminal execution prerequisite;
- terminal workflows/stages cannot contain non-terminal execution children;
- terminal nodes cannot remain behind a live blocker;
- terminal execution nodes that require acceptance criteria must have linked evidence satisfying those criteria;
- invalid status vocabulary fails closed.

Cycle detection remains owned by the structural graph validator.

## Relationship to existing workflow state

Existing folder-based workflow validation remains in place. The graph lifecycle adds relationship-aware checks and is not a replacement for the existing state-machine/certification tools.
