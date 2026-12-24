# ICM CLI foundation

Tracking: #14

PR06 establishes a stable command surface without prematurely mixing command semantics into CLI plumbing.

## Entry point

```bash
python3 scripts/icm.py
```

The eventual packaged `icm` executable will delegate to this interface.

## Registered v1 commands

```text
icm audit
icm init
icm validate
```

PR06 intentionally registers these commands before implementing them. Until their owning PRs land, invoking them returns exit code `2` with an explicit "registered but not implemented" error.

This avoids a worse failure mode: a command appearing to work while silently performing partial behavior.

## Global behavior

- `--version` exposes the compiler version;
- `--repo PATH` selects an explicit repository root;
- otherwise the CLI walks upward from the current directory;
- `--json` provides a machine-readable error surface;
- invalid repository paths fail explicitly;
- help/command registration is deterministic.

## Ownership

- PR07 owns `audit`;
- PR08 owns `init`;
- PR09 owns `validate`;
- later PR12 adds operational `status` and `handoff` commands.
