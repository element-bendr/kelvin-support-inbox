# CI integration

Tracking: #21

PR13 integrates the graph compiler with the existing risk-based ICM CI model.

## Principles

- low-risk repositories are not forced to install CI;
- repositories that opt into context integrity get graph validation automatically after graph initialization;
- the canonical template self-test remains bounded;
- path filters include `.icm/**`;
- concurrency cancels superseded runs;
- jobs use a five-minute timeout;
- checkout credentials are not persisted;
- graph validation is skipped when canonical graph state has not yet been initialized.

## Pull-request protection

When GitHub provides base/head SHAs, `scripts/icm_ci.py` runs:

```text
icm validate --base <base> --head <head>
```

so protected-resource policy is evaluated against the actual PR change set.

Push/workflow-dispatch runs without a usable base/head still validate canonical graph, projections, lifecycle, unresolved state, and existing workflow mechanics. If protected resources exist without a supplied diff, validation reports a warning rather than claiming the diff was checked.

## Reusable child workflow

`templates/icm/.github/workflows/context-integrity.yml` supports `workflow_call` in addition to direct push/pull_request use.
