# Finalize GitHub main protection and release

The canonical template repository is private. GitHub branch rulesets for private repositories require a qualifying GitHub subscription (such as Pro or Team), plus repository administration permissions.

Run these commands **on your own machine**, not in ChatGPT, to use your GitHub administrator authentication. The automation deliberately does not request or print an access token.

```bash
gh auth status
git clone git@github.com:element-bendr/icm-repo-template.git
cd icm-repo-template
git switch main
git pull --ff-only origin main
python3 scripts/release_admin.py             # read-only preflight
python3 scripts/release_admin.py --apply     # privileged, explicitly authorized action
```

If the repository is already cloned, skip the clone and change to its root directory first. `gh auth status` must confirm an account with **Administration:write** access to this repository. If you use HTTPS instead of SSH, use the normal HTTPS clone URL; credentials remain local.

The finalizer fails closed unless all of the following are true:

1. GitHub reports the expected canonical repository and template flag.
2. Local checkout is a clean `main` at exactly the current remote SHA.
3. That SHA has a successful, completed, **push-triggered canonical self-test** run.
4. The repository ruleset named `ICM protected main` is active, targets `refs/heads/main`, requires the `self-test` check to be current, requires pull requests and linear history, prevents deletion/force pushes, resolves review threads, and has no bypass actors.
5. The release tag is absent, or already resolves to the exact verified main SHA.

On `--apply`, it creates the ruleset if missing and, after verifying the branch is protected, publishes the GitHub release `icm-v<VERSION>` (for example `icm-v2.2.0`) with the authored notes in `docs/releases/<VERSION>.md`. It verifies the remote tag SHA and published release afterward. If the release already exists with the correct SHA, it is idempotent.

Required approvals are **zero** because this is a single-maintainer repository. Changes still require a pull request and passing CI. Adding a mandatory reviewer without another authorized reviewer would permanently obstruct normal merges.

The canonical Actions self-test runs on **every PR** and every push to `main`. Do not reinstate path filters while that check is required: a filtered-out PR can become unmergeable.

If GitHub rejects private repository rulesets due to the account's plan, do **not** change the repository visibility or weaken protection. Change to an eligible GitHub subscription or retain the project unreleased until governance is available.

## Verify afterward

```bash
gh api repos/element-bendr/icm-repo-template/branches/main --jq '.protected'
gh api repos/element-bendr/icm-repo-template/rulesets --jq '.[] | [.id,.name,.enforcement]'
gh api repos/element-bendr/icm-repo-template/git/ref/tags/icm-v2.2.0 --jq '.object.sha'
gh release view icm-v2.2.0 -R element-bendr/icm-repo-template --json url,tagName,isDraft,isPrerelease
```

The first command must print `true`; the named ruleset must be active; the tag SHA must equal the successful release-validated `main` commit. The release must be published, not draft or prerelease.

Document the GitHub URLs, verified SHA, and branch-governance evidence in [issue #2](https://github.com/element-bendr/icm-repo-template/issues/2). This creates a durable administrator audit record without copying release state into every future project.
