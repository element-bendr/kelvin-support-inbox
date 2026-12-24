# ICM Conventions

How repositories built from this template structure context. Adapted from the upstream Interpretable Context Methodology conventions (`_core/CONVENTIONS.md` in [RinDig/Interpretable-Context-Methodology](https://github.com/RinDig/Interpretable-Context-Methodology), MIT License, Copyright (c) 2026 Model Workspace Protocol Contributors). One repository is one ICM workspace. The graph layer (`.icm/`) indexes this structure; it never replaces it.

## Five layers

Agents read down the layers and stop when they have what they need.

| Layer | File | Question |
|-------|------|----------|
| 0 | `CLAUDE.md` | Where am I? |
| 1 | `CONTEXT.md` | Where do I go? (Task routing table) |
| 2 | `stages/NN-name/CONTEXT.md` | What do I do? |
| 3 | `references/`, `shared/`, `skills/` | What rules apply? (stable across runs) |
| 4 | `output/` | What am I working with? (changes every run) |

Loading more context does not improve output; it dilutes attention. Map every task to its minimal file set.

## Stage contracts

Every stage `CONTEXT.md` has `## Inputs`, `## Process` and `## Outputs`. Optional sections: `## Checkpoints` (where a human steers) and `## Audit` (pass/fail checks before writing to `output/`).

- Inputs table columns: Source, File/Location, Section/Scope, Why. Put paths in backticks, relative to the stage folder (`references/x.md`, `../01-intake/output/`, `../../shared/y.md`). Name the section to load, or "Full file".
- Outputs table columns: Artifact, Location, Format. Name outputs `output/[topic-slug]-[artifact].md`.

## Rules

1. **Handoffs through `output/`.** Stage N writes to its `output/`; stage N+1 reads `../NN-name/output/`. No other state.
2. **One-way references.** A folder points to what it needs and nothing points back. A later stage never feeds an earlier one.
3. **Selective section routing.** Inputs name sections, not just files.
4. **Canonical sources.** Each fact has one home; other files point to it.
5. **CONTEXT.md routes, it does not hold content.** Keep it to 25–80 lines; rules and examples live in reference files.
6. **Docs over outputs.** Learn patterns from `references/`, never from earlier outputs.
7. **Naming.** `lowercase-with-hyphens`, stage folders `NN-name`, no spaces.

## What the graph checks

`scripts/icm_sync.py` (run by `icm context` and the pre-commit hook) turns this structure into graph nodes, and `icm validate` and CI check it:

| Structure | Graph | Check |
|-----------|-------|-------|
| `stages/NN-name/CONTEXT.md` | `stage.pipeline-NN-name` (status `pending`, `output_state` complete/pending) | |
| Inputs row | `requires` edge to an `artifact` (Layer 3 or 4), with the section scope | missing file: open `unresolved` (warning) |
| Inputs row reading `../NN-name/output/` | `depends_on` edge between stages | a cycle fails validation (rule 2) |
| Outputs row | `produces` edge to an `artifact` | |
| `CONTEXT.md` fields | project attributes (purpose, class, risk tier, dependency role, CI policy) | |
| Protected state bullet | `constraint`, or in rule syntax an enforced `protected_resource` | a bullet that names a match mode or policy but breaks the syntax blocks |

Enforced protected paths use one bullet each in `CONTEXT.md` under `## Protected state`: a backticked path, a match mode (`exact`, `prefix`, `glob`), a policy (`deny`, `approval-required`), then an optional dash and description. Changes to those paths fail CI unless approved; see `docs/icm-graph-compiler/PROTECTED-STATE.md`.

`python3 scripts/icm.py --json context --compact --subject stage.pipeline-NN-name` returns the stage contract and its required inputs to load up front, with earlier-stage contracts and its own outputs on demand.
