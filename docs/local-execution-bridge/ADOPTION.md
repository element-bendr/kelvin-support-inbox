# Local Execution Bridge Adoption

Status: Certified

## Purpose

Adopt the GitHub-controlled ICM execution loop without turning a developer workstation into an unbounded CI runner.

The v1 production path is:

```text
coordinator
  -> trusted GitHub queue record
  -> exact control-branch head fetch
  -> exact code-base SHA verification
  -> atomic remote claim
  -> isolated local worktree
  -> bounded executor
  -> allowlisted validation
  -> local recovery receipt
  -> create-only remote candidate ref
  -> immutable GitHub result
  -> detached independent review
  -> immutable GitHub review
  -> coordinator action
```

GitHub remains durable authority. Local state is execution/recovery state only.

## Recommended branch model

Use separate code and control refs:

- code/ref under test: `refs/heads/main` or another explicitly trusted implementation branch;
- control ref: `refs/heads/icm/control`.

The task field `trusted_ref` names the code ref whose exact head must equal `base_sha`.

The task field `origin.ref` names the GitHub control branch containing the queue record.

Do not use a public fork branch as the trusted control ref for a persistent local worker.

## Durable queue layout

```text
workflow/local-execution/
  queue/<task-id>.json
  results/<task-id>.json
  reviews/<task-id>.json
```

Claim ownership and candidate publication use separate create-only refs:

```text
refs/heads/icm/claims/<task-id>
refs/heads/icm/candidates/<task-id>
```

Queue/result/review records are append-oriented. Existing result or review records are never silently overwritten.

## Task-source provenance

`control_loop.py` does not trust a locally copied task file.

It:

1. resolves the trusted control branch to an exact Git commit SHA;
2. fetches the queue record at that exact commit SHA;
3. retains the GitHub blob SHA;
4. rechecks the control branch before execution;
5. fails closed if the branch moved during fetch.

The returned local run record contains `source_ref`, `source_head_sha`, `source_blob_sha`, and `task_path`.

The task's `origin.commit_sha` is part of the coordinator-authored contract/context. It is not used as a self-referential claim that the task knows the SHA of the commit that contains itself. Transport provenance is the exact GitHub source-head/blob receipt above.

## Local-only policy

Copy the policy examples to a machine-local location. Do not put credentials in them.

Runner policy selects:

- repository;
- trusted control refs;
- Git remote used to publish candidate commits (default `origin`);
- executor profile -> argv mapping;
- validation ID -> argv mapping;
- worktree/state roots;
- timeout;
- optional environment variable allowlist.

Reviewer policy separately selects:

- reviewer profile -> argv mapping;
- detached review worktree root;
- local review state root;
- optional environment variable allowlist;
- timeout.

Task records contain identifiers, not arbitrary shell commands.

## Credential boundary

By default, executor, validation, and reviewer subprocesses receive only:

- `PATH`
- `HOME`
- `TMPDIR`
- `LANG`
- `LC_ALL`

Additional variable names must be explicitly configured in the relevant local policy.

This means `GITHUB_TOKEN`, model/API keys, SSH material, cookies, and other ambient process credentials are not inherited by implementation or review workers merely because the control loop has them.

The local `.icm-local/` directory is ignored by the canonical template.

The configured candidate Git remote must resolve to the same GitHub `owner/repository` named by the task. Candidate publication uses a create-only lease: an absent ref may be created, an existing same-SHA ref is an idempotent resume, and an existing different SHA fails closed. Git authentication for this push remains a coordinator/local-machine responsibility and is never exposed to executor or reviewer subprocesses.

## One-shot execution

Example:

```bash
export GITHUB_TOKEN=... # local credential source, never committed

python3 scripts/icm/control_loop.py \
  --repo-root /path/to/repo \
  --repository owner/repository \
  --task-id stage06-home-mobile-overflow \
  --control-ref refs/heads/icm/control \
  --runner-policy /secure/local/runner-policy.json \
  --reviewer-policy /secure/local/reviewer-policy.json \
  --executor-identity local/worker-01:executor \
  --reviewer-profile independent-review \
  --reviewer-identity local/worker-01:reviewer
```

The command processes one known task. A later service/timer wrapper may invoke the same primitive, but v1 does not make an always-on scheduler or public self-hosted Actions runner part of the trust boundary.

## Coordinator behavior

After the immutable review exists:

- `pass` -> complete the bounded task / decide the next task;
- `fix_required` -> create a new bounded fix task;
- `stop` -> escalate.

The executor and reviewer never schedule their own next work.

## Recovery and idempotency

V1 deliberately prefers fail-closed recovery over claim stealing.

### Result already exists

Do not rerun the executor. Continue from the durable result/review state.

### Review already exists

Do not repeat review merely for reassurance. Apply the recorded coordinator action.

### Claim exists but result is missing

Do not force-update or steal the claim.

Inspect:

- `.icm-local/state/outcomes/<task-id>.json`;
- the isolated `icm/run/<task-id>` worktree/branch;
- the exact candidate SHA and changed paths;
- validation evidence.

A successful runner writes the local outcome receipt before returning control for GitHub publication. It contains no captured stdout/stderr and is mode 0600 where supported.

If the candidate is intact, resume publication/review from that evidence under an explicit operator/coordinator action.

If the candidate cannot be trusted, preserve the old claim as historical evidence and create a replacement task with a new task ID after recording why the prior task was abandoned. Do not silently recycle the old task ID.

### Local lock exists

A local lock is secondary process safety, not authority. Remove it only after proving no live runner owns it and after inspecting the GitHub claim/result state.

## Security invariants

- exact base SHA is mandatory;
- trusted code ref and trusted control ref are explicit;
- task content is fetched from GitHub at an exact source head;
- arbitrary public fork task/code execution is not the default;
- no arbitrary task-provided shell strings;
- shell execution is disabled;
- executor writes are checked against declared write/protected paths;
- executor, validation, and reviewer phases snapshot task-declared `protected_refs` and fail closed on movement, deletion, or creation of a previously absent protected ref;
- main is never the execution worktree;
- candidate output must be committed and clean before it can be identified by SHA;
- the candidate commit must be durably published to `refs/heads/icm/candidates/<task-id>` before a PASS result can be published;
- the remote candidate ref is rechecked before and after independent review;
- remote claims and candidate refs are create-only;
- result/review records are create-only;
- reviewer identity must differ from executor identity;
- reviewer worktree is detached at the exact candidate SHA;
- reviewer mutation fails closed;
- PR comments are human mirrors, not machine authority;
- local PASS and reviewer PASS do not bypass formal ICM certification or merge/deploy authority.

## Representative certification

Stage 06 exercises three repository shapes without project-specific runner branches:

1. static/content repository;
2. application repository;
3. staged agent/system repository.

The committed standard-library adoption suite proves the same task -> claim -> isolated implementation -> validation -> immutable result -> independent review -> immutable review semantics across all three.

The Stage 06 local certification additionally exercises the application shape with headless Chromium against the produced HTML. Browser tooling is certification evidence, not a runtime dependency of the canonical ICM template.

## Adoption checklist

Before enabling the bridge in a child repository:

1. inherit the canonical schemas/scripts from the certified template release;
2. create/protect a same-repository control branch;
3. keep production/main outside executor write authority;
4. create machine-local runner/reviewer policy files;
5. verify `.icm-local/` is ignored;
6. configure distinct executor/reviewer identities and command profiles;
7. expose only required environment variables;
8. create one bounded queue task with an exact current code-base SHA;
9. run one dry/fixture task before production work;
10. retain result/review/claim evidence;
11. use formal ICM certification before promotion/merge;
12. treat ambiguous claim/recovery state as STOP, not permission to improvise.

## Non-goals

V1 does not provide:

- autonomous merge to main;
- autonomous production deployment;
- automatic stale-claim takeover;
- a central database;
- vendor-specific model routing;
- public-fork self-hosted Actions execution;
- a requirement for a continuously alive ChatGPT session.
