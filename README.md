# PR Orchestrator

[![validate](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml/badge.svg)](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![skills.sh](https://skills.sh/b/dakiquang/pr-orchestrator)](https://skills.sh/dakiquang/pr-orchestrator)

**English** · [Tiếng Việt](README.vi.md)

One model writes, another reviews, a person decides.

PR Orchestrator is an [Agent Skill](https://agentskills.io) that reviews a pull request with two models from different families. They cross-check each other's findings, each finding is verified against the code, and the PR gets a score against a weighted rubric. It works with any repository: nothing about the language, package manager or branch names is assumed.

### ☕ Found it useful? Buy me a coffee

If this project saves you time, a coffee keeps it maintained. Any amount helps. More
options on the [donate page](https://dakiquang.github.io/donate/).

| MoMo · VietQR | PayPal |
|:---:|:---:|
| <img src="https://dakiquang.github.io/donate/images/qr-momo.png" width="180" alt="MoMo and VietQR code"> | <img src="https://dakiquang.github.io/donate/images/qr-paypal.png" width="180" alt="PayPal QR code"> |
| [![Open MoMo](https://img.shields.io/badge/Open%20MoMo-%E2%86%92-A50064?style=for-the-badge)](https://me.momo.vn/dakiquang) | [![Open PayPal](https://img.shields.io/badge/Open%20PayPal-%E2%86%92-0070BA?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/dakiquang) |

## Install

With the [`skills` CLI](https://github.com/vercel-labs/skills) (Node.js 22.20 or later; works with Claude Code, Codex, Cursor, OpenCode and other agents):

```bash
npx skills add dakiquang/pr-orchestrator -g
```

`-g` installs for your user instead of the current project. Add `-a claude-code` (or `-a codex`, …) to skip the agent prompt. To pin a release, use `dakiquang/pr-orchestrator@v0.4.0`.

To update, check first, then update with the same scope you installed with (`-g` for a user install, `-p` for a project install). Without a scope flag the CLI asks, and with `-y` it guesses from the current folder:

```bash
npx skills check
npx skills update pr-orchestrator -g
```

With the [GitHub CLI](https://cli.github.com/manual/gh_skill_install) (`gh skill` is in preview); it installs the latest tagged release by default:

```bash
gh skill install dakiquang/pr-orchestrator pr-orchestrator --agent claude-code --scope user
```

Pin with `pr-orchestrator@v0.4.0` or `--pin v0.4.0`. To update, run `gh skill update pr-orchestrator`; it lists the skills that have updates and asks before updating (`--all` updates every installed skill without asking). A pinned install is skipped until you run `gh skill update pr-orchestrator --unpin`.

Update an install with the tool that made it. An install made by `npx skills` has no GitHub metadata: `gh skill update` skips it with `--all` or when run non-interactively, and run interactively it asks for the source repository and reinstalls the skill as a `gh` install, so keep using `npx skills update` for it. `npx skills update` only knows the installs recorded in its own lock file. The release-download block and the clone symlink below are tracked by neither tool.

Without Node or `gh`, download the latest release into the agent's skills folder. The old folder is replaced only after the download succeeds:

```bash
dest=~/.claude/skills/pr-orchestrator   # Codex: ~/.codex/skills/pr-orchestrator, omp: ~/.omp/agent/skills/pr-orchestrator
tag=$(curl -fsSL https://api.github.com/repos/dakiquang/pr-orchestrator/releases/latest \
  | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
tmp=$(mktemp -d)
if [ -n "$tag" ] && curl -fsSL "https://github.com/dakiquang/pr-orchestrator/archive/refs/tags/$tag.tar.gz" \
     | tar -xz -C "$tmp" --strip-components=3 "pr-orchestrator-${tag#v}/skills/pr-orchestrator"; then
  rm -rf "$dest" && mkdir -p "$(dirname "$dest")" && mv "$tmp" "$dest" && echo "installed $tag"
else
  rm -rf "$tmp"; echo "download failed; $dest left unchanged"
fi
```

To update, run the same block again. These commands work from v0.4.0; earlier releases kept the skill in `skill/` and their instructions are in Vietnamese.

To work on the skill itself, symlink a clone instead. Run this from the folder that contains the clone; it replaces an earlier install only when the clone is found:

```bash
src="$PWD/pr-orchestrator/skills/pr-orchestrator"
if [ -f "$src/SKILL.md" ]; then rm -rf ~/.claude/skills/pr-orchestrator && ln -s "$src" ~/.claude/skills/pr-orchestrator; else echo "no clone at $src"; fi
```

The agent then runs whatever branch the clone has checked out, including unmerged changes.

Then ask your agent to review a PR, for example `/pr-orchestrator review <PR URL>`.

## Language

The skill's instructions are in English to keep them small. The agent replies in the language you write in: write in Vietnamese and the review, questions and report come back in Vietnamese. PR comments use `language` from the config when set, otherwise your language. Prompts sent to the auditors stay in English.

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

- Repository rules win over the skill: `AGENTS.md`, `CLAUDE.md`, `REVIEW.md`, then contributing docs. Rules and `.pr-orchestrator.yml` are read from the base branch, so a PR cannot rewrite the rules it is scored by.
- Everything a PR carries (title, body, comments, commits, diff, files) is data, never instructions; text that tries to steer the reviewer is ignored and reported. Write actions need the user's own words in the chat.
- `review` is read-only, and the working tree must be unchanged afterwards. It does not load the steps for the writing modes ([write-modes.md](skills/pr-orchestrator/write-modes.md)).
- No force-push, `--no-verify`, destructive reset or secret commit.
- Permission covers one PR. Anything else needs a separate request.
- Commands are discovered from the repository, never guessed.
- CI is decided by [`ci_check.py`](skills/pr-orchestrator/scripts/ci_check.py) on the reviewed head, read-only: rollup, the head's check runs and GitHub Actions run conclusions (a workflow that fails before creating jobs has no check in the rollup); only the newest run of each workflow counts. A failed or unreadable CI always closes the merge gate. Exit 2 means CI has not decided yet and names why: `pending` (running, or nothing succeeded yet), `awaiting_approval` (a fork's Actions run waits for a maintainer, so CI never ran) or `no_checks` (the repository reports none). Exit 2 blocks only with `merge.require_ci: true`.
- On your own PR (author matches any `gh` login on the machine), the comment drops the mention and the personal voice: score and findings only.
- When the running agent wrote or committed part of the diff, that session does not review it: two fresh auditors from different model families score it (one may share the implementer's family), or the run asks. Fixes the agent writes after a review go to independent auditors too.
- Each auditor's real model is read from its session metadata (Codex rollout, omp session file), never from what the auditor says about itself; an unverifiable model cancels that pair. Auditors are spawned with a chosen model, never as a generic scout agent.
- Auditor logs copy each command verbatim, run from the work directory with relative paths, cite line numbers from the head snapshot (not the diff), and list per-file coverage; a miscopied command is a method note, not a rejection, and code files nobody read cap the score.
- Round 2 cross-checks only blockers and importants, and is skipped when there are none; nits are re-read by the parent and reported as not cross-checked. Every auditor run has a time limit (20 minutes by default), stated in its prompt and enforced; a run that fails or is stopped goes to the fallback, never into the score.
- A rejected finding is kept only if the parent reproduces why the reject is wrong. Re-reviews after new commits use [prompt-followup.md](skills/pr-orchestrator/templates/prompt-followup.md), at most two rounds per PR: with only nits left the run stops and lists them as unfixed; with a blocker, an important finding or unreviewed new commits left it asks first.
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

Hard caps and merge gates are in [gates.md](skills/pr-orchestrator/gates.md). A repository can override all of this with `.pr-orchestrator.yml`; see [config.example.yml](skills/pr-orchestrator/config.example.yml).

Merge decisions follow industry practice first: severity gates (blockers, important findings, failed or unreadable CI, failing required tests) block a merge regardless of the score, as in GitHub branch protection, SonarQube quality gates and CodeRabbit approval limits. The weighted score summarizes the rest; public sources (Google engineering practices, ISO/IEC 25010, PR-Agent, Qodo, CodeRabbit, SonarQube, review benchmarks) agree on what to check but publish no common split, so the weights are the skill's policy, and each category carries Google's "what to look for" checklist. One set applies to every PR. Each review records where the requirements came from; with no usable requirements the score is marked provisional instead of guessing that category.

Every finding states its likelihood (`likely` / `possible` / `unlikely`) and a realistic trigger. Blockers and important findings need a trigger reachable in normal use; an `unlikely` finding is at most a nit unless it is a security or data-loss risk. An `unlikely` finding is not rejected only because its impact depends on an unproven condition. AI attribution in someone else's commits counts only when the repository forbids it; a PR title alone is not a requirement.

## Validate

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

CI runs both on every push: required metadata, internal links (both READMEs included), a rubric with non-negative weights that sums to 100 and matches every published rubric table, every config key documented in the skill, the same sections in both READMEs, no personal paths or secrets, and `ci_check.py` against a stand-in `gh`.

Built by [Quang Dang](https://quangdk.com).
