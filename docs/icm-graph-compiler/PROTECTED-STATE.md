# Protected-state enforcement

Tracking: #18

Protected resources are first-class graph nodes.

## Node attributes

Example:

```json
{
  "id": "protected_resource.college-production",
  "type": "protected_resource",
  "attributes": {
    "path": "apps/college",
    "match": "prefix",
    "policy": "deny"
  }
}
```

Supported match modes:

- `exact`
- `prefix`
- `glob`

Supported policies:

- `deny`
- `approval-required`

Unknown policy or match semantics fail closed.

## Validation

Direct path input:

```bash
python3 scripts/icm.py validate --changed-path apps/college/index.ts
```

Git range:

```bash
python3 scripts/icm.py validate --base origin/main --head HEAD
```

Explicit approval for an approval-required node:

```bash
python3 scripts/icm.py validate \
  --changed-path migrations/004.sql \
  --approve-protected protected_resource.migrations
```

A `deny` policy cannot be bypassed by approval.

When protected resources exist but no diff/path set is supplied, ordinary validation emits a warning that protected-state change evaluation was not performed. PR13 CI will always supply an explicit change set for pull-request enforcement.
