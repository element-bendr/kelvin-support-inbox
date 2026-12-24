# Validation Policy

Validation must match the change and the risk.

## Default validation classes

| Change class | Minimum relevant validation |
| --- | --- |
| Documentation | diff plus link/reference sanity |
| Static content | targeted content/render check |
| Visual-only layout | visual inspection |
| Localized code | targeted unit/component tests |
| Schema or API contract | contract plus affected integration tests |
| Shared runtime/library | affected package and dependent tests |
| Dependency/configuration | build plus affected integration tests |
| Security or production workflow | targeted tests plus relevant certification |
| Frozen asset | integrity/hash check unless modified |

## Rules

- Do not run a full suite merely for reassurance.
- Do not rerun builds/tests after purely visual changes unless the visual change affects generated/runtime code.
- Before finishing, inspect diff/status.
- A certified unchanged component stays certified until its code, dependencies, requirements, configuration, or relevant upstream inputs change.
- A failed or stale stage invalidates dependent downstream certification, not unrelated work.

## Evidence

Completion reports should record exactly which validation ran and its result. Avoid replacing evidence with generic claims such as "everything looks good."
