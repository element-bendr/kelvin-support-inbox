# Git-backed graph store

Tracking: #11

The v1 graph store persists canonical machine relationships under `.icm/graph/`:

```text
.icm/graph/
├── nodes.jsonl
├── edges.jsonl
└── schema-version.json
```

## Guarantees

- one JSON object per JSONL line;
- records are ordered by stable `id` before writing;
- JSON object keys are canonicalized;
- duplicate record IDs fail closed;
- unsupported graph schema versions fail closed;
- writes use same-directory temporary files plus `os.replace`;
- reading a repository with no graph store returns an empty v1 graph rather than mutating the repository.

The store deliberately does not perform cross-record graph validation. PR04 owns endpoint existence, endpoint-type compatibility, cycles, and graph invariants. Keeping persistence and semantic validation separate makes both easier to test and reason about.

## API

`scripts/icm_graph_store.py` exposes:

- `load_graph(root)`
- `write_graph(root, nodes=..., edges=..., schema_version=1)`
- `GraphStoreError`

The storage layer uses only the Python standard library.

## V1 publication semantics

Canonical graph creation is staged under a sibling temporary directory. The complete `nodes.jsonl`, `edges.jsonl`, and `schema-version.json` payload is prepared before one same-filesystem directory rename publishes `.icm/graph/`.

V1 deliberately treats an existing different canonical graph as immutable through `write_graph`. An identical repeat is a no-op; a different rewrite fails closed and requires a future explicit migration workflow. This keeps initialization atomic without pretending the three-file store supports in-place transactional mutation.

## Guarded replacement

`replace_graph(..., expected_current=...)` is reserved for the explicit refresh flow.

It:

1. verifies the live canonical graph still equals the caller's planned `expected_current`;
2. prepares the full candidate store in a sibling staging directory;
3. moves the existing graph to a temporary backup;
4. promotes the staged candidate;
5. restores the backup if candidate promotion fails;
6. removes staging/backup artifacts after a successful swap.

This is not a general-purpose mutation API. The refresh layer must prove compiler ownership and candidate validity before calling it.
