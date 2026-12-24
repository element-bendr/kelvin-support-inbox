# Local Execution Bridge Template

This directory contains local-only configuration examples for the GitHub-controlled ICM execution bridge.

## Authority

GitHub repository records remain durable authority. Local policy/configuration selects trusted executors, validation commands, and filesystem locations; it must not be generated from an untrusted PR body or task record.

## Local policy

Copy `policy.example.json` outside the repository or into an ignored machine-local configuration location. Replace the example repository/ref and command mappings deliberately.

Task records select only configured identifiers such as `bounded-implementation` or `unit-tests`. They do not carry arbitrary shell commands.

Supported command placeholders are exact argv tokens:

- `{task_file}`
- `{task_id}`
- `{base_sha}`
- `{worktree}`

No shell interpolation is performed.

## GitHub credentials

Provide the GitHub token through a local credential mechanism or environment variable. Do not put it in task/result/review records, policy examples, repository files, logs, or PR comments.

The default CLI reads `GITHUB_TOKEN`; `--token-env` may select another local environment variable name.

## Control-plane records

Recommended layout:

```text
workflow/local-execution/
  queue/
  results/
  reviews/
```

Claim ownership is represented by create-only refs:

```text
refs/heads/icm/claims/<task-id>
```

A claim ref is never force-updated by the runner. Stale takeover requires an explicit later recovery policy and auditable coordinator action.

## Result publication

`result_publish.py` creates immutable result files under:

```text
workflow/local-execution/results/<task-id>.json
```

A pre-existing result path is treated as a conflict rather than overwritten. Optional PR comments are concise mirrors only; the machine-readable repository record remains authoritative.

## One-command control loop

For production use, prefer `scripts/icm/control_loop.py` over manually relaying task JSON between commands. It fetches the queue record from an exact GitHub control-branch head, verifies the remote trusted base ref, claims the task remotely, executes/validates in an isolated worktree, publishes the immutable result, runs independent review, and publishes the immutable review record.

Executor and validation subprocesses receive only a small default environment (`PATH`, `HOME`, `TMPDIR`, `LANG`, `LC_ALL`) plus names explicitly listed in `environment_allowlist`. GitHub/model credentials are therefore not inherited by default.

Successful local execution also writes a mode-0600 recovery receipt under `.icm-local/state/outcomes/<task-id>.json`. It contains candidate/validation metadata but no captured stdout or stderr.
