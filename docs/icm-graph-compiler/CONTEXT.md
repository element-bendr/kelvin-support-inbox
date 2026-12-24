# Graph-backed bounded context

Tracking: #84

`icm context` exposes a deterministic context manifest for one ICM execution subject. Before building it, the CLI syncs the graph through `scripts/icm_sync.py` (initialize when missing, refresh when stale; refresh refuses to overwrite a hand-edited graph) and reports any sync on stderr, so stdout stays the manifest. `--no-sync` skips this and makes the call strictly read-only. The canonical template repository is never synced.

It exists so agents can consume the smallest trustworthy graph neighborhood around a workflow, stage, task, or idle project without loading the whole repository or generated human projections by default.

## Command

Explicit subject:

```bash
python3 scripts/icm.py --json context --subject task.fix-mobile-nav
```

Compact runtime projection for Bedrock/agents:

```bash
python3 scripts/icm.py --json context --compact --subject task.fix-mobile-nav
```

Automatic subject resolution:

```bash
python3 scripts/icm.py --json context
```

Automatic resolution selects exactly one active task, otherwise exactly one active stage, otherwise exactly one active workflow. When no execution node is active, it falls back to the repository's single project node and emits `mode: "project-idle"`; zero or multiple project nodes fail clearly. An explicit project subject is also supported.

## Authority

The command is a projection over existing Git-backed ICM authority.

It does not:

- write graph state;
- write generated projections;
- modify workflow state;
- make an LLM authoritative;
- replace the hardened ICM folder/workflow structure.

The manifest binds to current Git HEAD plus the compiler-written graph and source fingerprints.

## Trust gate

Before emitting context, the command reuses repository validation.

Structural, source-freshness, lifecycle, workflow-integrity, acceptance-evidence, and other context-safety failures stop manifest generation.

Two classes are intentionally nonfatal for context generation:

- blocking unresolved state, because Bedrock must receive the blocker in order to stop safely;
- generated-projection drift/missing state, because generated Markdown is not canonical graph authority.

A selected blocking unresolved node changes manifest status to `BLOCKED`.

## Bounded traversal

The resolver never performs an unrestricted recursive graph walk.

For a task it considers direct policy-approved relationships such as:

- `depends_on`;
- `implements`;
- `modifies`;
- `produces`;
- `satisfies`;
- `requires`;
- `owned_by`;
- incoming `blocks`, `validates`, and containment ancestry.

It additionally performs bounded semantic expansion for:

- acceptance criterion -> supporting evidence;
- constraint -> protected resource;
- protected resource -> protecting constraint;
- artifact -> declared dependency / validating evidence;
- decision/constraint/artifact -> supersession relationship.

Containment traversal walks parents only and is depth-bounded. Direct open execution children are included for workflow/stage subjects.

Execution neighborhoods refuse to silently truncate if they exceed the fixed node limit. Project mode stays shallow (the project and direct relationships only); if those relationships exceed the limit, nodes are selected deterministically by decision, workflow, stage, task, artifact, then other type and id, and the manifest records the omitted count in `truncated.omitted`.

## Single-source rule

The full manifest returns bounded node/edge metadata and source references, not concatenated source bodies. Each selected node classifies its source handling as `bootstrap`, `on_demand`, or `metadata_only`. The `--compact` projection is the preferred Bedrock runtime surface: it dictionary-encodes nodes under load class, node type, and node status; uses `ref` for a single source pointer and `refs` only for multiple pointers; omits empty/redundant fields; and retains only path/hash identity for bootstrap sources. The full manifest remains the audit/debug surface.

Generated human views under `.icm/generated/*.md` are excluded by default in valid graph mode.

If two referenced files are byte-identical, their SHA-256 identifies the duplicate and only one contributes to the unique-source budget.

This preserves three distinct layers:

```text
authored canon
  -> compact graph/index
  -> deterministic human projections
```

An agent should normally consume the graph manifest first, then dereference only the authored source needed to resolve a named uncertainty.

## Size accounting

For UTF-8 text files up to the bounded estimator size, the manifest reports a conservative heuristic:

```text
estimated tokens = ceil(unicode characters / 4)
```

The method is explicitly labeled as an estimate. It is not presented as an exact model tokenizer count.

The budget reports the cost if all unique referenced text sources were loaded. The manifest itself contains references rather than source bodies.

## Manifest shape

Representative fields:

```json
{
  "schema_version": 1,
  "status": "PASS",
  "subject": "task.fix-mobile-nav",
  "repository": "owner/repository",
  "base_sha": "<git-sha>",
  "graph_fingerprint": "<sha256>",
  "source_fingerprint": "<sha256>",
  "fresh": true,
  "budget": {
    "referenced_files": 5,
    "referenced_bytes": 42000,
    "estimated_tokens_if_all_text_sources_loaded": 10500
  },
  "items": [],
  "edges": [],
  "sources": [],
  "excluded": [],
  "unresolved": [],
  "blocking_unresolved": []
}
```

Each context item includes its node identity, role/type, status, origin, attributes, priority, non-compressible marker, inclusion reasons, graph paths, and source references. For workflow/stage nodes, an authored contract recorded in `attributes.context` is treated as a source reference so scope, acceptance, protected state, and stop conditions are not lost.

## Bedrock integration rule

Bedrock should consume this manifest rather than implement a second graph traversal policy.

Default behavior:

1. call/reuse `icm context`;
2. inspect required/relevant node metadata;
3. dereference only required authored source/code;
4. query optional memory/code-intelligence capabilities only for a named unresolved question;
5. avoid generated human projections unless compatibility/debugging requires one;
6. invalidate cached context when Git HEAD, graph fingerprint, source fingerprint, active subject, or relevant capability state changes.

## Human projections

STATUS, HANDOFF, WORKFLOW, DEPENDENCIES, PROTECTED_STATE, and GRAPH Markdown remain useful for humans, audit, debugging, and runtimes that cannot consume canonical graph state.

They are not default model context when this graph manifest is available.


## Bootstrap versus on-demand sources

Graph relevance does not imply immediate model dereference.

Default bootstrap loading includes the current execution subject contract and direct safety/execution inputs needed immediately by that subject, such as implemented decisions, required constraints/acceptance state, modified artifacts, and direct blockers. `depends_on` relationships remain visible in the compact graph projection, but their source bodies are on-demand until a named uncertainty requires them.

The following remain graph-visible but are normally on-demand:

- outputs reached through `produces`;
- source bodies of dependencies reached through `depends_on`, including upstream execution-stage contracts and artifact/file dependencies;
- containment ancestors such as project/workflow source prose;
- validation evidence not needed to establish current execution safety;
- other relevant source bodies that are not required to orient safely.

The full manifest retains all source references for auditability. The compact runtime projection exposes the bootstrap set explicitly and reports both bootstrap-source cost and its own serialized token estimate.

Bedrock should start from the compact projection plus bootstrap sources and expand only for a named uncertainty.


## Compact projection shape

The compact runtime projection preserves every selected node while reducing repeated serialization overhead.

Conceptually:

```json
{
  "subject": "stage.example",
  "base_sha": "<sha>",
  "graph_fingerprint": "<sha256>",
  "source_fingerprint": "<sha256>",
  "routes": {
    "bootstrap": {
      "stage": {
        "active": [{"id": "stage.example", "ref": "workflow/.../CONTEXT.md"}]
      }
    },
    "on_demand": {
      "artifact": {
        "present": [{"id": "artifact.large-dependency", "ref": "src/store.ts"}]
      }
    },
    "metadata_only": {
      "workflow": {
        "active": ["workflow.example"]
      }
    }
  },
  "bootstrap_sources": [
    {"path": "workflow/.../CONTEXT.md", "sha256": "<sha256>"}
  ]
}
```

Grouping is a serialization optimization only. It does not remove graph nodes, change source-load policy, or weaken freshness/authority bindings.


The route dictionary is lossless relative to runtime routing metadata: each compact entry can reconstruct node ID, node type, node status, source-load class, and source references. `__none__` is reserved for nodes without an explicit status.


## Runtime budget telemetry

The compact model-visible projection carries only two budget values:

- estimated bootstrap-source tokens;
- estimated compact-manifest tokens.

File counts, byte counts, serialized character counts, and estimate-method labels remain available in the full audit manifest rather than consuming model context. Tooling that needs bootstrap file count derives it from `bootstrap_sources`.
