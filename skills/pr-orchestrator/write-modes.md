# Write modes: test, fix, full, sync, comment, merge, release

Read this file only when the mode is `test`, `fix`, `full` or `sync`, or when the chat asks to comment, merge or release. `review` does not read this file. Sections keep the numbers of [SKILL.md](SKILL.md); "sections 0–4", "section 6" mentioned here are sections in SKILL.md.

## 5. Real checks

Only `test` / `fix` / `full`.

Run the tests for the diff, typecheck filtered to changed files, lint only on new lines. Commands come from section 0. Unclear → record "could not run", never invent output. Write full output to `$work/test-<name>.log`, and quote the report from the log; do not cut with `tail` directly on the running command. Failed then passed on rerun → record "suspected flaky" with the log path, not "green".

A narrowed command derived from the CI command or a section-0 command: keep the exact runner, cwd and discovery flags (e.g. `python3 -m unittest discover -s tests`), narrow only with patterns, files or test-name filters that runner supports (`-p <file>`, `-k <name>`). Do not switch to another invocation (e.g. `python3 -m unittest tests.<module>` when CI uses `discover`). Import errors, "0 tests ran" or no tests found mean the command is wrong, not that tests failed: fix the command before concluding.

Errors already present on base are the baseline. Only new errors caused by the PR are deducted. Never write "tested" if the command has not run and produced output.

## 7. Decision for write modes

Apply [gates.md](gates.md).

- Before every commit (`fix`, `full`, `sync`): stage only the files you edited, no `git add -A`; `git diff --cached --check` clean (this also catches leftover conflict markers). Not clean → stop, do not commit. Commit message, body, comment always go through a file (`-F`, `--body-file`).
- Before every commit or push (`fix`, `full`, `sync`): print the repo's `git config user.email` and the `gh api user` account that will be used. Config `commit_email` is set and the email differs → stop. Config `gh_user` is set and the login differs → stop. Report the cause first, with the command for the user to run to fix it; do not edit git config or switch the gh account yourself.
- CHANGELOG conflict: keep both entries, the entry of the PR merged first on top, no blank lines inside the list, do not edit other people's lines.
- `fix`: smallest fix for the exact verified finding. No accompanying refactor. Add a test for the fixed behavior when a test command exists and writing a test is feasible. Rescore once. Still stuck at a gate → stop, ask.
- `fix` on the lower PR of a PR stack: after committing, list open PRs whose `baseRefName` is this PR's head branch (`gh pr list --repo <slug> --base <headRefName> --state open`). Any → ask once whether to carry the fix up. Yes: merge the lower branch into the upper branch, resolve conflicts; if the upper branch has rewritten that code, rewrite the fix to fit, do not take the hunk verbatim; rerun the tests for that part on the upper branch; commit locally; push only if the chat allows.
- `full`: like `fix`, then comment and merge only when the merge gate in [gates.md](gates.md) is open and this chat has called `full` for this PR.
- `test`: report the command, exit code, new errors vs baseline. Do not edit to make tests green unless the mode is `fix` or `full`.
- `sync`: section 8.

## 8. Comment, merge, release, sync

Right before commenting or merging: reread `headRefOid` and rerun the `<skill_dir>/scripts/ci_check.py` command from section 1 with the reviewed SHA. Exit `3` `head_moved` → review the new part, do not post the old score, do not merge. Exit `3` `not_open` → stop, report the PR state, do not review again. Exit `1` or `4` → do not merge.

Comment: fill [templates/pr-comment.md](templates/pr-comment.md) per `language` and `voice`; for `self_review`, follow the "Your own PR" section of the template. No excess praise. No sentence beyond the evidence from sections 3–5. Post with `gh pr comment <n> --repo <slug> --body-file <file>` only when the mode and chat allow. Keep the body in a temp file outside the repo.

Stacked PRs, repo uses squash merge: merge the lower PR first, then `gh pr edit <upper> --base <original base>`. It usually conflicts because the squash commit repeats the lower PR's content.

- By default, no force-push: `git diff <reviewed head of lower PR> <squash commit>` must be empty. Empty → `git merge <remote>/<original base>` into the upper branch, resolve every conflict with `git checkout <reviewed head of upper PR> -- .`, then `git diff <reviewed head of upper PR> HEAD` must be empty. Normal push. The new head has a tree identical to the scored version, so just wait for CI, then merge with `--match-head-commit <new head>`.
- First diff not empty (original base has other commits), or the repo forbids merge commits in the branch: resolve conflicts by hand, rerun tests, review the changed part. If you must `git rebase --onto <original base> <old head of lower PR> <upper branch>`, the push is a force-push: needs its own sentence in the chat.

Before every push or merge: read `on:` in `.github/workflows/*.yml` of the target branch, list the workflows that will run for that event and branch (push to the PR branch, merge into base). Call out separately any workflow that tags, releases, deploys or publishes; if none, record "creates no release or deploy". Org-level rules or required workflows outside the repo are not visible: record that limit.

Merge: `gh pr merge <n> --repo <slug> --match-head-commit <reviewed SHA>` per `merge.method` in config. Config silent: read the methods the repo allows (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`). Only one method → use it. Several methods: look at the last 10 first-parent commits of base (`git log --first-parent -10 --format='%P %s' <remote>/<base>`): majority single parent with subject ending in `(#<number>)` → squash; majority two parents → merge commit; mixed → ask once. Print the inference reasoning before merging. No `--delete-branch` unless asked.

Release, only when the chat asks for a release:

- Squash multiple PRs into one release branch: one commit per PR, message per repo convention, with the PR number.
- Reread the PR head right before squashing. New commits since review → review the new part, do not squash blind.
- Notes in the user's language (or `language`), grouped: Features / Fixes / Deploy notes (backend dependencies, workers, environment variables, removed dependencies).
- Tag points exactly at the tip of the release branch. Branch changes afterwards → update both notes and tag, and say you did.
- Original PRs still open may duplicate: list them and ask before closing.

Sync, only when `--target` is given and the chat calls `sync`:

- Do not assume the target branch name.
- `git status --porcelain` empty. Not empty → stop, ask, do not stash.
- Commits not local yet → `git fetch <remote> <baseRefName>` from the remote matching `<slug>`.
- Determine the commits to bring over (record SHAs only, no cherry-pick yet): `gh pr view <n> --repo <slug> --json mergeCommit,commits,state`. `state` must be `MERGED`.
  - `mergeCommit` has two parents (`git rev-list --parents -n 1 <mergeCommit>`): merge commit → `<mergeCommit>`, cherry-pick with `-m 1`.
  - One parent, squash: exactly `<mergeCommit>`.
  - One parent, rebase: the last `len(commits)` commits of base, up to `mergeCommit` (`git rev-list --reverse -n <len> <mergeCommit>`).
  - Cannot tell squash from rebase → ask once.
- `git switch <target>`, then `git rev-parse --abbrev-ref HEAD` must be `<target>`.
- Cherry-pick once, in order: `git cherry-pick -x <sha>…`, add `-m 1` for a merge commit. Conflict → `git cherry-pick --abort`, stop, report. No force-push, do not resolve by dropping base code.
- Push the target branch only when the chat asks to push.
