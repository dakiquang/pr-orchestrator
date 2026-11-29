# PR Orchestrator

[![validate](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml/badge.svg)](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

One model writes, another reviews, a person decides.

PR Orchestrator is an agent skill that reviews a pull request with two models from different families. They cross-check each other's findings, each finding is verified against the code, and the PR gets a score against a weighted rubric. It works with any repository: nothing about the language, package manager or branch names is assumed.

### ☕ Found it useful? Buy me a coffee

If this project saves you time, a coffee keeps it maintained. Any amount helps. More
options on the [donate page](https://dakiquang.github.io/donate/).

| MoMo · VietQR | PayPal |
|:---:|:---:|
| <img src="https://dakiquang.github.io/donate/images/qr-momo.png" width="180" alt="MoMo and VietQR code"> | <img src="https://dakiquang.github.io/donate/images/qr-paypal.png" width="180" alt="PayPal QR code"> |
| [![Open MoMo](https://img.shields.io/badge/Open%20MoMo-%E2%86%92-A50064?style=for-the-badge)](https://me.momo.vn/dakiquang) | [![Open PayPal](https://img.shields.io/badge/Open%20PayPal-%E2%86%92-0070BA?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/dakiquang) |

## Why

A model reviewing its own work tends to agree with itself. A second model catches a different class of mistake, but two opinions are not enough: findings still need evidence, and merging still needs a person's permission.

## Modes

| Mode | What it does | Changes anything? |
|---|---|---|
| `review` | Reads the PR, cross-audits, verifies, scores | No |
| `fix` | Reviews, makes the smallest fix, tests, scores again | Yes, within the findings |
| `full` | Reviews, fixes, tests, comments, merges this PR | Yes |
| `test` | Finds and runs the relevant tests | Runs tests only |
| `sync` | Cherry-picks merged commits to a target branch | Yes, cherry-picks only |

A PR with no mode runs `review`.

## Guardrails

- Repository rules win over the skill: `AGENTS.md`, `CLAUDE.md`, `REVIEW.md`, then contributing docs.
- `review` is read-only, and the working tree must be unchanged afterwards.
- No force-push, `--no-verify`, destructive reset or secret commit.
- Permission covers one PR. Anything else needs a separate request.
- Commands are discovered from the repository, never guessed.
- CI is decided by [`ci_check.py`](skill/scripts/ci_check.py) on the reviewed head, read-only: rollup, the head's check runs and GitHub Actions run conclusions (a workflow that fails before creating jobs has no check in the rollup); only the newest run of each workflow counts. A failed or unreadable CI always closes the merge gate. Exit 2 means CI has not decided yet and names why: `pending` (running, or nothing succeeded yet), `awaiting_approval` (a fork's Actions run waits for a maintainer, so CI never ran) or `no_checks` (the repository reports none). Exit 2 blocks only with `merge.require_ci: true`.
- On your own PR (author matches any `gh` login on the machine), the comment drops the mention and the personal voice: score and findings only.
- When the running agent wrote or committed part of the diff, that session does not review it: two fresh auditors from different model families score it (one may share the implementer's family), or the run asks. Fixes the agent writes after a review go to independent auditors too.
- Each auditor's real model is read from its session metadata (Codex rollout, omp session file), never from what the auditor says about itself; an unverifiable model cancels that pair. Auditors are spawned with a chosen model, never as a generic scout agent.
- Auditor logs copy each command verbatim, run from the work directory with relative paths, cite line numbers from the head snapshot (not the diff), and list per-file coverage; a miscopied command is a method note, not a rejection, and code files nobody read cap the score.
- A rejected finding is kept only if the parent reproduces why the reject is wrong. Re-reviews after new commits use [prompt-followup.md](skill/templates/prompt-followup.md).
- The parent also checks the diff against warnings the repository writes in its own comments, and every report states that one audit pass is not exhaustive.
- Before a commit or push, the commit email (`commit_email`) and the `gh` account are checked; before a push or merge, the workflows it triggers are listed, saying whether anything releases or deploys. With no `merge.method`, the method is inferred from the base branch history before asking.
- A fix to the lower PR of a stack is carried to the upper PR, rewritten if the upper PR changed that code, and retested there.

## Scoring

| Area | Weight |
|---|---|
| Correctness | 35 |
| Requirements | 25 |
| Quality | 15 |
| Tests | 15 |
| Scope | 10 |

Hard caps and merge gates are in [gates.md](skill/gates.md). A repository can override all of this with `.pr-orchestrator.yml`; see [config.example.yml](skill/config.example.yml).

Merge decisions follow industry practice first: severity gates (blockers, important findings, failed or unreadable CI, failing required tests) block a merge regardless of the score, as in GitHub branch protection, SonarQube quality gates and CodeRabbit approval limits. The weighted score summarizes the rest; public sources (Google engineering practices, ISO/IEC 25010, PR-Agent, Qodo, CodeRabbit, SonarQube, review benchmarks) agree on what to check but publish no common split, so the weights are the skill's policy, and each category carries Google's "what to look for" checklist. One set applies to every PR. Each review records where the requirements came from; with no usable requirements the score is marked provisional instead of guessing that category.

Every finding states its likelihood (`likely` / `possible` / `unlikely`) and a realistic trigger. Blockers and important findings need a trigger reachable in normal use; an `unlikely` finding is at most a nit unless it is a security or data-loss risk. An `unlikely` finding is not rejected only because its impact depends on an unproven condition. AI attribution in someone else's commits counts only when the repository forbids it; a PR title alone is not a requirement.

## Install

Install the latest release, pinned to its tag, into your agent's skills folder as `pr-orchestrator`. `main` may hold changes that are not released yet, so a release is the safer thing to run.

```bash
dest=~/.claude/skills/pr-orchestrator   # Codex: ~/.codex/skills/pr-orchestrator, omp: ~/.omp/agent/skills/pr-orchestrator
tag=$(curl -fsSL https://api.github.com/repos/dakiquang/pr-orchestrator/releases/latest \
  | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
tmp=$(mktemp -d)
if [ -n "$tag" ] && curl -fsSL "https://github.com/dakiquang/pr-orchestrator/archive/refs/tags/$tag.tar.gz" \
     | tar -xz -C "$tmp" --strip-components=2 "pr-orchestrator-${tag#v}/skill"; then
  rm -rf "$dest" && mkdir -p "$(dirname "$dest")" && mv "$tmp" "$dest" && echo "installed $tag"
else
  rm -rf "$tmp"; echo "download failed; $dest left unchanged"
fi
```

To update, run the same commands again: the old folder is replaced only after the new release has downloaded, so files a newer release removed are gone and a failed download keeps the current install. For a specific version, set `tag=v0.3.1` instead of asking the API. With several agents on one machine, install once and symlink the other skills folders to that directory, so every agent runs the same release.

To work on the skill itself, symlink the folder to a clone instead (`ln -s "$PWD/pr-orchestrator/skill" ~/.claude/skills/pr-orchestrator`). The agent then runs whatever branch the clone has checked out, including unmerged changes.

Then ask your agent to run it on a PR. The instructions are written in Vietnamese; agents follow them in any language, and comments can use another language through `language` in the config.

## Validate

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

CI runs both on every push: required metadata, internal links (README included), a rubric with non-negative weights that sums to 100 and matches every published rubric table, every config key documented in the skill, no personal paths or secrets, and `ci_check.py` against a stand-in `gh`.

Built by [Quang Dang](https://quangdk.com).
