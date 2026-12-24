# Stage 01: Intake

Turn a request into a short brief that later stages can work from. Rename or replace this stage to fit the project; keep the three-section contract.

## Inputs

| Source | File/Location | Section/Scope | Why |
|--------|--------------|---------------|-----|
| Project | `../../CONTEXT.md` | "Architecture boundaries" and "Protected state" | Scope and limits |
| User | Request from the conversation | Full | What to do |

## Process

1. Restate the request in one sentence.
2. Check it against the architecture boundaries and protected state.
3. List open questions and ask them before writing the brief.
4. Write the brief to `output/`.

## Outputs

| Artifact | Location | Format |
|----------|----------|--------|
| Brief | `output/[topic-slug]-brief.md` | Markdown: goal, scope, out of scope, open questions |
