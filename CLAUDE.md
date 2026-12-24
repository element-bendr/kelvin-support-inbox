# Layer 0: where am I?

This repository follows Interpretable Context Methodology (ICM): the folder structure routes agents to the smallest context that does the job. Policy lives in `AGENTS.md`; read it first.

## Folder map

```
CLAUDE.md          (you are here: Layer 0)
AGENTS.md          (operating policy)
CONTEXT.md         (Layer 1: project identity and task routing)
HANDOFF.md         (current state for resuming work)
stages/NN-name/    (Layer 2: stage contract CONTEXT.md, references/, output/)
shared/            (Layer 3: reference material used by several stages)
skills/            (Layer 3: bundled domain skills)
decisions/         (durable decisions)
workflow/          (one-off governed work; see docs/icm-git-workflow.md)
.icm/              (generated graph index; do not edit by hand)
```

## Routing

1. `AGENTS.md`, then `CONTEXT.md`; its Task routing table names the stage.
2. Run `python3 scripts/icm.py --json context --compact --subject stage.pipeline-NN-name` for the stage's minimal file set, or read the stage's `CONTEXT.md` Inputs table.
3. Load only what the stage names, at the section scope it names. Do not scan the repository.

## Stage handoffs

Each stage writes to its own `output/` folder and the next stage reads from there. Edited output files are what the next stage picks up. Conventions: `docs/icm-conventions.md`.
