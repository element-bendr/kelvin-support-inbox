# ICM Template 2.1.0 Source Release Record

Date: 2026-09-27
Tracking: #26
Integration branch: `feat/icm-graph-compiler`
Promotion target: `main`
Status: SOURCE MERGED TO MAIN; GITHUB TAG/RELEASE AND MAIN GOVERNANCE PENDING
Graph compiler version: `1.0.0`
Template version: `2.1.0`

## Scope

This release adds a graph-native machine layer to the existing hardened ICM folder/workflow model.

The architecture remains:

```text
ordinary repository folders + authored canon
                |
                v
        Git-backed graph/state
                |
       +--------+---------+
       |                  |
 deterministic         bounded
 validation            context
       |                  |
       +--------+---------+
                v
      generated Markdown views
```

No external graph database is required for v1.

## Delivered command surface

- `icm audit`
- `icm init`
- `icm refresh`
- `icm validate`
- `icm status`
- `icm handoff`

## Completed PR train

- PR01 architecture freeze
- PR02 graph schema/invariants
- PR03 deterministic Git-backed store
- PR04 structural validator
- PR05 human-readable projections
- PR06 CLI foundation
- PR07 conservative repository audit
- PR08 safe/idempotent init
- PR09 unified validation
- PR10 protected-state enforcement
- PR11 execution lifecycle
- PR12 graph-derived status/handoff
- PR13 risk-based CI
- PR14 KPDC certification
- PR15 Authority Engine certification
- PR16 PCAS certification
- PR17 red-team hardening
- PR18 release packaging/final gate

## External repository safety

KPDC, Authority Engine, and PCAS were inspected read-only to derive certification fixtures. No compiler build, migration, repair, or graph initialization was written to those repositories.

## Red-team findings repaired

1. actor responsibility omitted from generated handoff;
2. stale/legacy audit proposals could be promoted;
3. partial graph stores were not strongly rejected;
4. nested `docs/decisions/` ADRs were not audited;
5. audit paths could escape repository boundaries;
6. contradictory PCAS P3 canon required explicit unresolved-state handling.

Full matrix: `docs/icm-graph-compiler/RED-TEAM.md`.

## Release acceptance

The integration branch may merge to `main` only if the final pull request to `main` proves:

- Python compilation passes;
- canonical bootstrap self-test passes;
- complete unit-test discovery passes;
- existing workflow structure passes;
- graph compiler validation passes where canonical graph state exists;
- source freshness receipts match both current repository audit inputs and compiler-written graph fingerprints;
- no protected-state or lifecycle regression is reported;
- the PR diff contains only intended 2.1 changes.

The source changes were subsequently merged and the main Actions self-test has run successfully. The original integration-branch acceptance checklist above is historical. A formal immutable GitHub release requires an audited version tag, verified `main` governance, and release evidence; do not infer any of those controls from this document alone.

## Version relationship

The repository template and graph compiler have separate version axes:

- template `2.1.0` is the backward-compatible template release that first includes the graph compiler;
- graph compiler `1.0.0` is the first production release of the compiler command/schema contract.

`icm --version` reports the compiler version.

## Graph freshness

Graph-enabled repositories persist `.icm/state/source.json` when initialized. Validation fails closed if repository audit inputs change after initialization, if the receipt is missing/malformed, or if canonical graph content differs from the last compiler-written graph fingerprint.

Existing graph-enabled repositories adopting this hardened release can repair a missing or malformed receipt with an explicit `icm init --write` only when the current graph still matches the freshly validated candidate. Source-driven graph changes use the explicit refresh path defined separately.

## Safe source-driven updates

`icm refresh` is the v1 graph-evolution path for compiler-owned graphs. It is dry-run by default and refuses to overwrite untracked graph mutations. Graph replacement is staged with rollback protection, and interrupted refreshes are recoverable only when the current graph exactly matches a fresh audit candidate.
