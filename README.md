# ICM Repo Template

Canonical hardened ICM + Git repository foundation for new `element-bendr` repositories.

## Separation of responsibility

- `element-bendr/icm-repo-template`: reusable repository standard and tooling.
- `element-bendr/ideas-others`: unassigned ideas, exploratory research, and incubating work.
- dedicated project repositories: authoritative project implementation and project-specific decisions.

## Default rule

Every new repository should be created from this template unless an explicit exception is recorded.

After creation:

1. customize `CONTEXT.md` and `HANDOFF.md`, and rewrite this `README.md` for the project;
2. record the inherited `VERSION` or template source commit;
3. run `python3 scripts/icm_sync.py` and commit `.icm/`: it builds the ICM graph and installs a `pre-commit` hook that keeps it fresh from then on (`icm context` also syncs automatically);
4. run `python3 scripts/bootstrap_check.py`;
5. run `python3 scripts/workflow_check.py`;
6. for substantial work, create and activate a managed workflow before implementation.

CI is risk-based. The reusable child-repository CI workflow lives at `templates/icm/.github/workflows/context-integrity.yml`. The canonical template repository uses its own self-test workflow.

Template releases deliberately exclude maintainer development workflows, completed certification histories, and maintainer-only architecture decisions from the tracked payload. Those records remain available through Git history and GitHub PRs/issues. New repositories start with `workflow/index.json` set to `primary: null`.

After creation, replace the repository-specific README content as well as filling in `CONTEXT.md` and `HANDOFF.md`. Do not promote a child repository while bootstrap validation is still pending.

## Repository structure

Repositories follow the Interpretable Context Methodology layout from [RinDig/Interpretable-Context-Methodology](https://github.com/RinDig/Interpretable-Context-Methodology): `CLAUDE.md` (Layer 0), `CONTEXT.md` with a Task routing table (Layer 1), `stages/NN-name/CONTEXT.md` contracts with `references/` and `output/` (Layers 2–4), `shared/` and `skills/`. The graph in `.icm/` indexes that structure so `icm context --subject stage.pipeline-NN-name` returns a stage's minimal file set. Rules: `docs/icm-conventions.md`. One-off governed work still uses `workflow/`.

## Canonical references

- `VERSION` and `CHANGELOG.md` — released template contract and changes.
- `BOOTSTRAP.md` — new-repository adoption contract.
- `docs/hardened-operating-profile.md` — compact hardened acceptance checklist.
- `docs/icm-git-workflow.md` — managed workflow model.
- `docs/repository-governance.md` — canonical template governance.
- `docs/versioning-and-migrations.md` — versioning and child-repository migration rules.
- `PROVENANCE.md` — origin of the hardened standard.

## Graph compiler

Template 2.1 adds an optional graph-native machine layer **inside the existing ICM folder structure**. Git and repository files remain authoritative; no external graph database is required.

Core commands:

```bash
python3 scripts/icm.py audit
python3 scripts/icm.py audit --write
python3 scripts/icm.py init
python3 scripts/icm.py init --write
python3 scripts/icm.py refresh
python3 scripts/icm.py refresh --write
python3 scripts/icm.py validate
python3 scripts/icm.py status
python3 scripts/icm.py handoff
python3 scripts/icm.py context --subject <workflow|stage|task-id>
python3 scripts/icm_sync.py            # init or refresh the graph, install the pre-commit hook
```

Adoption is deliberate. Existing repositories do not need to migrate merely because 2.1 exists. Apply it on an isolated branch when graph-backed validation, protected-state impact analysis, or bounded agent context materially helps the repository.

Adopt into (or upgrade) any existing Git repository from a template checkout:

```bash
python3 scripts/icm_adopt.py <repo-root>                      # dry run: create/update/conflict plan
python3 scripts/icm_adopt.py <repo-root> --write              # copy the ICM runtime
python3 scripts/icm_adopt.py <repo-root> --write --upgrade    # also replace older ICM runtime files
```

It copies `scripts/`, `schemas/`, `.icm/schema/` and `templates/icm/`, seeds `workflow/` only when missing, never overwrites a differing file without `--upgrade`, upgrades only tracked, clean, regular files (refusing ignored, skip-worktree, assume-unchanged, symlinked, or locally deleted/renamed runtime paths), reports a dirty source checkout in `source_dirty`, and blocks on a non-ICM `.icm/graph` store instead of reinterpreting it. Then run `audit`, `init`, `init --write`, `validate` inside the target. The graph models repository governance artifacts (`CONTEXT.md`, `HANDOFF.md`, `decisions/`, managed workflows); a repository without them initializes a valid single-project graph.

`icm context` is a graph-backed context projection. By default it first syncs the graph (`scripts/icm_sync.py`: initialize when missing, refresh when stale, never overwrite a hand-edited graph); pass `--no-sync` for a strictly read-only call. It returns compact node/edge/source references for one execution subject and excludes generated human projections from default model context. See `docs/icm-graph-compiler/CONTEXT.md`.
