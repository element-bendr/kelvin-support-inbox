# Versioning and Migration Policy

The canonical template follows semantic versioning.

- **MAJOR**: breaking workflow/state/bootstrap contract changes requiring child-repository migration.
- **MINOR**: backwards-compatible capabilities, templates, checks, or optional policy additions.
- **PATCH**: backwards-compatible fixes, documentation corrections, and test improvements.

Child repositories record the template version or source commit in `HANDOFF.md`/repository context. They do not automatically track `main`.

## Migration rule

A child repository upgrades deliberately:

1. identify current template version/commit;
2. read intervening changelog entries and migration notes;
3. apply changes on an isolated branch/worktree;
4. preserve project-specific policy intentionally;
5. run bootstrap/workflow/tests appropriate to the repository risk;
6. record the adopted version and migration evidence.

## 2.0.0 migration notes

Repositories created before 2.0.0 should review:

- workflow execution metadata (mode, branch/worktree, owner, write scope);
- provenance enforcement;
- active-stage contract completeness;
- completed-workflow terminal-state rules;
- optional child CI trigger/check updates;
- decision-record location and template.

Do not mass-migrate stable repositories merely to chase the template version. Upgrade when the repository is actively worked on or when a fixed control materially affects its risk.

## 2.4.0 migration notes

2.4.0 is backward-compatible with 2.3.0.

- `icm_adopt.py --write --upgrade` seeds the ICM scaffold (`CLAUDE.md`, `stages/01-intake/`, `shared/`, `skills/`) only where it is missing and adds `docs/icm-conventions.md`. An existing `CLAUDE.md` is kept: add the routing from the template's `CLAUDE.md` by hand if it lacks one.
- Audit contract version 3: the first sync refreshes the graph with stage, artifact, constraint and protected-resource nodes.
- A repository without a root `CONTEXT.md` gets one open warning from the sample stage, whose input is `../../CONTEXT.md`. Add a Layer 1 `CONTEXT.md`, or edit the stage.
- Protected state bullets written as `` `path` <exact|prefix|glob> <deny|approval-required> `` are now enforced by `icm validate` and CI. One that names a match mode or policy but breaks the syntax blocks; other bullets, including backticked prose, stay constraints.

## 2.3.0 migration notes

2.3.0 is backward-compatible with 2.2.0. Graph schemas and stored graphs are unchanged.

- `icm context` now syncs the graph before building the manifest (initialize when missing, refresh when stale). Callers that need a strictly read-only call pass `--no-sync`.
- `scripts/icm_sync.py` builds or refreshes the graph and installs a `pre-commit` hook that refreshes and stages `.icm/` on every commit. Run it once in an upgraded repository; an existing `pre-commit` hook is left alone, so add `python3 scripts/icm_sync.py --stage` to it.
- `bootstrap_check.py` now fails in a child repository whose committed graph is missing, stale or invalid.
- The audit contract is version 2: the project node id comes from `CONTEXT.md` `Repository:` (else the origin remote, else the directory name). An upgraded repository's graph reports `graph.source-contract-stale` until `icm_sync.py` (or the hook, or `icm context`) refreshes it; commit the refreshed `.icm/`.
- `tests/test_template_distribution.py` no longer fails in a child repository that has committed its own graph.

## 2.2.0 migration notes

2.2.0 is backward-compatible with 2.1.0. Graph schemas, stored graphs, workflow state and CLI commands are unchanged; no graph rebuild is needed.

- Upgrade a 2.1.0 repository on a branch with `python3 scripts/icm_adopt.py <repo-root> --write --upgrade` from a 2.2.0 template checkout, then run `icm validate` and the repository's own checks.
- `icm context` manifests gain `mode` (`execution` or `project-idle`) and `subject_kind`, plus `truncated.omitted` when a project-idle neighbourhood is capped. Execution-subject manifests are otherwise unchanged; consumers that ignore unknown keys need no change.
- With no active workflow/stage/task, `icm context` now returns a bounded project manifest instead of failing.

## 2.1.0 migration notes

2.1.0 is backward-compatible with the 2.0 folder/workflow contract. Existing repositories may continue using the hardened folder model without initializing a graph.

Repositories created from the template at 2.3.0 or later build the graph during bootstrap and keep it fresh automatically (`BOOTSTRAP.md`); the steps below are for existing repositories.

Existing repositories adopting the graph compiler (steps current as of 2.3.0) should:

1. on an isolated branch, run `python3 scripts/icm_adopt.py <repo-root>` from a template checkout, review the plan, then rerun with `--write` (add `--upgrade` to replace older ICM runtime files as a reviewable diff); this also installs the `.icm/schema/` graph contract that `audit`/`init` require. If it reports a non-ICM `.icm/graph` store, move that store aside (for example `git mv .icm/graph .icm/legacy-graph`) and migrate its records deliberately;
2. run `python3 scripts/icm.py audit` without writes and review unresolved state;
3. optionally persist the proposal with `icm audit --write`;
4. review the proposed graph and protected-resource policy;
5. run `icm init` as a dry run;
6. materialize only with `icm init --write`;
7. run `icm validate` plus the repository's existing tests/workflow checks;
8. add the optional child context-integrity workflow only when repository risk justifies continuous enforcement;
9. run `python3 scripts/icm_sync.py` once to install the `pre-commit` hook that keeps the graph fresh;
10. record the adopted template version/commit and migration evidence.

Do not copy the KPDC, Authority Engine, or PCAS certification fixtures into child project canon. They are template-level regression evidence only.
