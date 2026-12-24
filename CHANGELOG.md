# Changelog

All notable changes to the canonical ICM repository template are recorded here.

## [2.4.0] - 2026-12-12

### Added
- the upstream Interpretable Context Methodology layout (RinDig/Interpretable-Context-Methodology) as the default repository structure, alongside `workflow/`: `CLAUDE.md` (Layer 0), a Task routing table in `CONTEXT.md` (Layer 1), `stages/NN-name/CONTEXT.md` contracts with `references/` and `output/` (Layers 2–4), `shared/`, `skills/`, a sample `stages/01-intake` stage, and `docs/icm-conventions.md` (adapted, MIT).
- `scripts/icm_structure.py`: the graph models pipeline stages (`stage.pipeline-NN-name`), their Inputs (`requires`, with section scope) and Outputs (`produces`) as artifacts, stage handoffs through `output/` (`depends_on`; a backward-reference cycle fails), missing inputs (open `unresolved`), and inputs outside the repository.
- `CONTEXT.md` is modelled (#110): project title and fields (purpose, class, risk tier, dependency role, CI policy) become project attributes; Protected state bullets become `constraint` nodes, or enforced `protected_resource` nodes when written as `` `path` <match> <policy> [- description] ``. A bullet that names a match mode or policy but breaks that syntax blocks; backticked prose such as `` `main` and reviewed canon `` stays a constraint.
- `icm_adopt.py` seeds the scaffold into existing repositories: `CLAUDE.md` only when missing, the sample stage only when there is no `stages/`, `shared/` and `skills/` only when missing; `docs/icm-conventions.md` is a runtime file kept current by `--upgrade`.

### Changed
- audit contract version 3; graph inputs now include stage contracts, their referenced paths and `output/` files, so the auto-sync refreshes the graph when a stage changes or produces output.
- `AGENTS.md` context loading routes to the pipeline stage named by the `CONTEXT.md` Task routing table.

## [2.3.0] - 2026-12-12

### Added
- `scripts/icm_sync.py`: initializes a missing ICM graph, refreshes a stale one, and installs a `pre-commit` hook that refreshes and stages `.icm/` on every commit. Hand-edited graphs are never overwritten, existing hooks are never replaced, and the canonical template repository is never synced.

### Changed
- `icm context` syncs the graph first, so agents get a fresh graph in a new or edited repository; `--no-sync` keeps the strictly read-only behaviour.

### Fixed
- the project node's identity no longer comes from the checkout directory name, which renamed the project in every differently named clone or worktree (and, with automatic sync, committed that churn). It now comes from `CONTEXT.md` `Repository:`, then the origin remote's repository name, then the directory name. `AUDIT_CONTRACT_VERSION` is 2, so existing graphs report `graph.source-contract-stale` until the next sync refreshes them.
- repositories created from the template now get a working ICM graph from zero; previously no step created `.icm/graph`, so `icm context` and `icm validate` failed in every new repository.
- `bootstrap_check.py` validates the committed ICM graph in child repositories and names the `icm_sync.py` fix.
- `bootstrap_check.py` ignores placeholder examples inside inline code, so the documented adoption instructions in `CONTEXT.md` no longer fail the check.
- the fresh-child distribution test starts from a graph-free copy, so the child CI unit-test step no longer fails once a child commits its graph; it now proves bootstrap from zero, hook staging and refresh on edit with no manual graph command.
- child repositories that remove the inert canonical `template-self-test.yml` no longer fail two shipped unit tests.

## [2.2.0] - 2026-12-07

### Added
- `scripts/icm_adopt.py`: dry-run-first adoption/upgrade of the ICM runtime (scripts, schemas, `.icm/schema` graph contract, templates, workflow seed) into any existing Git repository; refuses non-Git targets, never overwrites differing files without `--upgrade`, refuses upgrades over uncommitted changes, and blocks on non-ICM `.icm/graph` stores.

### Changed
- context selection now falls back to a bounded, deterministic project neighborhood for idle repositories and reports its mode and any truncation.
- incomplete graph-store errors now name the move-aside remedy for pre-2.1 or foreign `.icm/graph` directories.

## [2.1.0] - 2026-09-27

### Added
- graph-native, Git-backed ICM compiler with versioned node/edge schemas and deterministic JSONL storage;
- `icm audit`, `icm init`, `icm validate`, `icm status`, and `icm handoff` command surfaces;
- graph-derived human projections while preserving the existing repository folder structure;
- protected-resource diff enforcement with deny and approval-required policies;
- execution-DAG lifecycle checks, evidence-linked acceptance, bounded status/handoff views, and reusable CI validation;
- read-only certification fixtures derived from KPDC, Authority Engine, and PCAS project shapes;
- red-team coverage for stale proposals, partial/corrupt stores, path escapes, cycles, missing evidence, projection drift, and protected-state failures.

### Changed
- generated Markdown is explicitly a projection of canonical graph/state rather than competing machine authority;
- repository audit discovers ADRs from both `decisions/` and `docs/decisions/`;
- audit proposals carry a versioned input fingerprint and cannot be promoted after relevant repository inputs change;
- graph handoff includes responsible actors and unresolved state.

### Fixed
- partial graph stores are rejected instead of being interpreted as empty/default state;
- repository-audit paths are confined to the repository boundary;
- stale/legacy audit proposals fail closed during initialization.

## [2.0.0] - 2026-09-25

### Added
- hardened bootstrap validation and enum enforcement;
- production-first execution ownership and audit-mode controls;
- deterministic certification/completion lifecycle tooling;
- durable decision/ADR contract;
- canonical template self-testing and updated optional child CI;
- versioning and migration policy.

### Changed
- workflow state and validation are fail-closed around provenance, stale dependencies, completion, and identity;
- generic executor routing replaces model-name-specific canonical policy;
- promotion records use domain-neutral source terminology.

### Fixed
- malformed Python string literals in workflow tooling/tests;
- historical workflow validation semantics;
- certified-stage re-pinning bypass.
