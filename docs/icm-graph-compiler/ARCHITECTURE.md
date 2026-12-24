# ICM Graph Compiler Architecture

Status: FROZEN FOR V1 IMPLEMENTATION
Decision: `decisions/2026-09-27-graph-native-icm-compiler.md`
Integration branch: `feat/icm-graph-compiler`

## Goal

Turn the hardened ICM repository standard into a graph-native compiler that can audit a repository, initialize canonical ICM state, validate relationships and lifecycle, enforce protected state, and generate bounded human/agent context without making an LLM or external database authoritative.

## Architectural invariants

1. Git is authoritative durable storage.
2. Canonical machine relationships live in versioned graph/state files.
3. Markdown is a human-readable projection unless a document is explicitly authored canon such as a decision or research source.
4. LLM interpretation may propose nodes, edges, or unresolved questions; deterministic code validates and writes canonical state.
5. Unknowns remain unresolved.
6. Production-affecting ambiguity fails closed.
7. Repeated identical inputs produce semantically identical graph state and projections.
8. Existing managed-workflow semantics remain supported during migration.
9. Canonical graph trust is bound to a compiler-written source receipt; source drift or untracked graph mutation fails validation.

## Logical model

### Knowledge graph

Represents what the project is and why.

Initial node vocabulary:

- `project`
- `system`
- `decision`
- `constraint`
- `dependency`
- `artifact`
- `evidence`
- `acceptance_criterion`
- `protected_resource`
- `actor`
- `pull_request`

### Execution DAG

Represents what must happen and in what order.

Initial execution nodes:

- `workflow`
- `stage`
- `task`

Execution edges must preserve DAG semantics where the relation declares ordering or prerequisite behavior.

### Initial typed edges

- `contains`
- `depends_on`
- `blocks`
- `implements`
- `modifies`
- `produces`
- `validates`
- `satisfies`
- `protects`
- `supersedes`
- `derived_from`
- `owned_by`
- `requires`

PR02 owns the exact schema, allowed endpoint pairs, and invariant table. No implementation may silently add edge semantics outside that contract.

## Storage

V1 target:

```text
.icm/
├── graph/
│   ├── nodes.jsonl
│   ├── edges.jsonl
│   └── schema-version.json
├── state/
│   └── source.json
└── generated/
    ├── WORKFLOW.md
    ├── HANDOFF.md
    ├── STATUS.md
    ├── DEPENDENCIES.md
    └── PROTECTED_STATE.md
```

Exact filenames remain subject to PR02/PR03 schema and migration review. The authority split does not.

## Data flow

```text
repository + brief
       |
       v
   icm audit
       |
       v
graph proposal + unresolved questions
       |
       v
schema/invariant validation
       |
       v
approved canonical graph/state
       |
       +--> icm init ------> repository materialization/projections
       |
       +--> source receipt -> input + graph fingerprints
       |
       +--> icm validate --> deterministic diagnostics
       |
       +--> context router -> bounded graph neighborhood for agents
```

## Human projections

Generated Markdown must be reproducible from canonical graph/state and visibly marked when generated. An agent must not treat a generated projection as a second writable source of truth.

Authored decisions, architecture notes, research, and evidence remain first-class repository artifacts and may be referenced by graph nodes.

## Protected state

Protected resources are graph nodes tied to explicit policy. A change may be evaluated through relationships such as:

```text
task -> modifies -> artifact -> belongs_to/system -> protected_by -> rule
```

Required outcomes include allow, approval-required, and deny. Certification-critical uncertainty blocks promotion.

## Selective context

Given a task/stage node, context assembly should traverse only policy-approved relevant neighborhoods: decisions, prerequisites, constraints, acceptance criteria, affected artifacts, protected resources, and evidence. Full-repository context is not the default.

## Non-goals for v1

- external graph database
- hosted coordination service
- cross-repository global knowledge graph
- autonomous merge/promotion without existing authority rules
- replacing Git history
- replacing authored decision/evidence documents
- embedding vendor-specific LLM logic into graph persistence
