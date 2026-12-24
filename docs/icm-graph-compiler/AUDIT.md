# Repository audit

Tracking: #15

`icm audit` deterministically translates evidence already present in the repository folder/workflow structure into a proposed ICM graph.

## Sources currently inspected

- repository identity and README title;
- `decisions/*.md`;
- `workflow/active/*/state.json`;
- `workflow/completed/*/state.json`;
- declared stage dependencies;
- declared outputs;
- stage context headings.

The auditor is intentionally conservative. It does not recursively infer arbitrary code relationships and does not use an LLM in v1.

## Default behavior

```bash
python3 scripts/icm.py audit
```

prints a summary and does not write files.

```bash
python3 scripts/icm.py audit --write
```

writes only:

```text
.icm/audit/proposal.json
```

The proposal is not canonical graph state. `icm init` owns promotion/materialization.

## Uncertainty

Missing declared dependencies, broken workflow references, or unreadable workflow state become explicit `unresolved` nodes. The auditor does not manufacture replacement facts.

## External graph adapters

Code-intelligence tools such as Graphify may later provide optional observed/derived artifacts to the audit pipeline. They are not required for the v1 authority model and cannot override repository canon.
