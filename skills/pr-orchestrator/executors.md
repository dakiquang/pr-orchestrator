# Executor

The parent owns intake, reading the diff, final verification, scoring, and every write operation. Auditors do not edit the repo, comment, or merge.

Cross-audit requires two models from different families. A family is a provider's model line (e.g. Claude and GPT), not an id string: a different effort level, or two versions of the same line, does not count.

## Default: parent + one secondary auditor

When the skill runs in a live main thread (a session with its own model), the main thread **is auditor A**. Spawn only **one** secondary auditor from a different model family as auditor B. Do not spawn extra subagents from the parent's family — it costs tokens and adds no new view.

- Secondary auditor: CLI `audit.secondary_cli` (default `codex`). Model, in order: the model the user names in chat (e.g. "review with gpt-6.1-sol") → `audit.secondary_model` → the top-level `model` key in Codex's `config.toml` (`$CODEX_HOME`, default the `.codex` directory in home). Still none → ask once. Codex's default model may differ from the one the user wants; do not silently fall back to the default when chat named a model.
- The parent must be from a different family than the secondary auditor. Same family → pick another secondary auditor or ask once.
- Round 1 runs in parallel: spawn the secondary auditor in the background first, then the parent reviews the full diff itself. The parent **writes its findings log to `$work/a-r1.yaml` per the round-1 contract before reading the secondary auditor's log**. Do not edit that file after reading the other log.
- Round 2, only for the findings the round-2 contract selects: the secondary auditor continues the exact round-1 session and receives those findings from the parent's log. The parent audits the selected findings of the secondary auditor's log per the round-2 contract and records a verdict for each.
- The parent still does the final synthesis and the `file:line` re-read. A blocker or important that only the parent found and only the parent `accept`s is not enough: it needs the secondary auditor's `accept`, or the parent must state why the secondary's `reject` is wrong. A nit is decided by the parent's re-read alone (section "Parent synthesis").

### Parent is the author

The parent is the author when it wrote or committed any line of the diff in this session, or when the PR was created by a runner whose implementer is from the parent's model family. Then the default above cannot be used: a session that wrote the code does not score itself, because it carries the context from writing it.

- Mode `two` is required (section "Choosing a path"): two separate auditors, fresh sessions, from different families. One of them may be from the implementer's family, even the same model. The parent session is not auditor A.
- Findings come only from the two auditors. The parent still re-reads `file:line` and applies the gates, but adds no findings with source `parent` and does not drop an auditor's blocker or important on its own reasoning alone when the other auditor did not `reject` it. An auditor's nit the parent cannot confirm by re-reading is dropped, as in section "Parent synthesis".
- Not enough distinct model families → ask once; do not score, do not lower the bar to one auditor.
- Record in "Review sources": parent is the author, mode `two` was used, the models of both auditors.

### Check the secondary auditor first — parent, before downloading input

`audit.preflight` (default true): one very short run, costing a little quota, to learn early whether the model runs.

```bash
echo "Reply OK" | codex exec --sandbox read-only --skip-git-repo-check -m "$model" --json - 2>/dev/null \
  | jq -r 'select(.type=="error" or .type=="turn.failed") | .message // .error.message' | head -n1
```

Any output → the secondary auditor cannot run (model unsupported, quota exhausted…): print it verbatim, go to the Fallback table. Do not download input, do not score. The exit code of `codex exec` is not reliable; always read the error events in the JSONL, in both round 1 and round 2.

### Prepare input — parent, once, outside the repo

Auditors make no network calls. Every network command in a read-only sandbox needs approval, and each file read via `gh api` takes about 5–17s; reading files one by one like that is the main reason auditors are slow. The parent downloads everything into `$work` up front:

```bash
work="${TMPDIR:-/tmp}/pr-orchestrator/<owner>-<repo>-<n>-<sha7>[_<n>-<sha7>…]"   # fixed so a run can resume; several PRs joined with _
mkdir -p "$work"
gh pr diff <n> --repo <slug> > "$work/pr<n>.diff"          # repeat for each PR in the call
gh pr view <n> --repo <slug> --json number,title,body,author,baseRefName,headRefOid,isDraft,commits,files > "$work/pr<n>.json"
gh api "repos/<slug>" --jq .size        # KB
mkdir "$work/head<n>"
gh api "repos/<slug>/tarball/<headRefOid>" > "$work/head<n>.tgz" \
  && tar -xzf "$work/head<n>.tgz" -C "$work/head<n>" --strip-components=1
```

`pr<n>.json` `.headRefOid` must equal the `<headRefOid>` used for the tarball. Different → the PR just got a new commit: redo intake; do not mix the diff of one head with a snapshot of another.

Repo larger than 100000 KB, or tarball fails: do not download the tarball. The parent fetches only the files in the diff (skip files whose `changeType` is `DELETED` in `pr<n>.json`) into the matching paths under `$work/head<n>`:

```bash
mkdir -p "$(dirname "$work/head<n>/<path>")"
gh api "repos/<slug>/contents/<path>?ref=<headRefOid>" --jq .content > "$work/b64" \
  && base64 -d < "$work/b64" > "$work/head<n>/<path>"
```

`gh api` fails, or a file comes out empty while the diff adds lines → stop; do not run auditors on an incomplete snapshot. Files larger than 1 MB have no `.content` through this API: state in the prompt that the file exists only in the diff.

Rule files and `.pr-orchestrator.yml` come from the base branch (SKILL.md, section "Which rules win"): fetch the ones that exist into `$work/base<n>` the same way, with `ref=<baseRefName>`. A 404 there means the file does not exist and is not a failure. For a rule directory, list it, then list every entry of type `dir` the same way until only files remain (local skills keep one folder per skill), and fetch each file:

```bash
gh api "repos/<slug>/contents/<dir>?ref=<baseRefName>" --jq '.[] | "\(.type) \(.path)"'
```

Need to compare with base: fetch the matching base files there too.

`$work` is outside the repo; it is the only temp location `review` may write. Round-1 and round-2 prompts also live in `$work`.

`$work` already has `state.json` (from an earlier blocked run) and `headRefOid` still matches → reuse the input and `a-r1.yaml`; do not rewrite the parent's log; run only the missing secondary-auditor part. Different head → new directory, redo intake.

### Calling Codex

```bash
# Runs "$@" with the caller's stdin/stdout/stderr, stops it after $minutes, and returns its exit status, or 124 when the
# limit fired: Codex exits 0 on SIGTERM, so the command's own status cannot tell a stopped run from a finished one.
# At the limit the timer records the command's whole process tree (Codex runs its tool commands two levels down) and
# sends SIGTERM to all of it; whatever is still alive after 10 s gets SIGKILL, along with anything it started meanwhile,
# even when the command itself already exited (Codex does at once). A process whose own parent has already exited when
# the tree is read is no longer in it and is not reached. Before the limit the timer runs in its own subshell with
# output to /dev/null and is killed with its sleep.
with_limit() {
  "$@" <&0 &
  pid=$!
  ( tree() { for c in $(pgrep -P "$1"); do echo "$c"; tree "$c"; done; }
    fired=0; trap 'if [ "$fired" = 0 ]; then kill "$s" 2>/dev/null; exit 0; fi' TERM
    sleep $((minutes * 60)) & s=$!; wait "$s"
    fired=1; set -- $(tree "$pid"); kill -TERM "$@" "$pid"
    for i in 1 2 3 4 5 6 7 8 9 10; do
      alive=0; for p in "$pid" "$@"; do kill -0 "$p" && alive=1; done
      [ "$alive" = 0 ] && break; sleep 1
    done
    kill -KILL $(for p in "$pid" "$@"; do echo "$p"; tree "$p"; done); exit 124 ) >/dev/null 2>&1 &
  watchdog=$!
  wait "$pid"; rc=$?
  kill "$watchdog" 2>/dev/null; wait "$watchdog"
  [ $? -eq 124 ] && rc=124
  return "$rc"
}

# Round 1: run with the tool's background/async mode; meanwhile the parent reviews the full diff and writes $work/a-r1.yaml, only then reads B.
with_limit codex exec --sandbox read-only --skip-git-repo-check -C "$work" -m "$model" \
  --json -o "$work/b-r1.md" - < "$work/prompt-r1.md" > "$work/b-r1.jsonl" 2> "$work/b-r1.err" \
  || { echo "auditor B failed or timed out: $work/b-r1.err"; exit 1; }   # stop, go to the Fallback table; do not resume
thread=$(jq -r 'select(.type=="thread.started") | .thread_id' "$work/b-r1.jsonl" | head -n1)

# Round 2, only when the round-2 contract selects at least one finding or parent candidate.
with_limit codex exec resume "$thread" --skip-git-repo-check -m "$model" -c 'sandbox_mode="read-only"' \
  -o "$work/b-r2.md" - < "$work/prompt-r2.md" > /dev/null 2> "$work/b-r2.err" \
  || { echo "auditor B round 2 failed or timed out: $work/b-r2.err"; exit 1; }   # stop, go to the Fallback table; never read a partial b-r2.md as verdicts
```

- Every auditor run (round 1, round 2, follow-up, in any mode) has a time limit of `minutes`: 20 by default, more for a large PR (over ~2,000 diff lines) or high effort. The same number goes into the prompt's time line, so the auditor can plan its reading, and `with_limit` (or the CLI/tool timeout flag, when there is one) stops the run there; the runtime default may be only a few minutes. Record the limit in `state.json`. A stopped run returns 124 from `with_limit`, whatever the auditor's own exit status, and is a timeout: see the Fallback table.

- Round 1 runs in the background: start it with the tool's background/async mode, which keeps the call alive while the parent reviews. The final answer is in `-o`. Take `thread_id` from the `thread.started` event in the JSONL. B fails → follow the Fallback table; do not score with one auditor.
- Round 2 uses `resume`, not a new session: the auditor keeps what it read in round 1 and does not reread from scratch. `resume` has no `--sandbox` flag, so pass `-c 'sandbox_mode="read-only"'`.
- Always pass `-m`. The auditor does not know its own model id (it misreports, e.g. "gpt-6" while running `gpt-6.1-sol`). Take the real model from the session rollout, after each round:

  ```bash
  f=$(find "${CODEX_HOME:-$HOME/.codex}/sessions" -name "rollout-*-$thread.jsonl" | head -n1)
  jq -r 'select(.type=="turn_context") | "\(.payload.model) \(.payload.effort)"' "$f" | sort -u
  ```

  It must be the chosen model. Different, or no rollout found → say so; do not record the model id from `-m`. The parent fills the real model into B's log.
- `audit.codex_ignore_user_config: true` → add `--ignore-user-config` to both commands. The flag saves 3–9s of startup (MCP, plugins, hooks), but also drops the user's provider, profile, and `service_tier`. Off by default.
- No `jq`: take `thread_id` from the first `{"type":"thread.started",...}` line of the JSONL.

Before round 1 and after the last auditor run (round 2, or round 1 when round 2 is skipped), the repo's `git status --porcelain` must be identical. Different in `review` → stop, do not revert.

Use two separate auditors (section "Choosing a path" below) only when config sets `audit.mode: two`, when the user asks, or when the parent is the author (required).

## Choosing a path (mode `two`)

`audit.via` in config: `omp`, `orca`, or `auto`. Default `auto`.

0. Chat named the model or CLI for both auditors (e.g. "codex + gemini") → use exactly that pair, ahead of `audit.models` and role discovery. Cannot run → print the error verbatim, ask once; do not silently switch to another family, another model, or a lower effort.
1. `audit.models` has two selectors from different model families → use exactly that pair.
2. `omp` or `auto`, and the session has a task tool that accepts `model`: discover roles, spawn two read-only tasks.
3. `orca` or (`auto` where step 2 cannot separate two models): two different agent CLIs via orca, in the current worktree, read-only prompt.
4. No orca: a headless delegator on `PATH` (command name discovered, no hard-coded home paths). Two different `--to`, read-only prompt.
5. Still one model: ask once. Do not invent a second auditor. Do not score as dual-audit.

Each auditor run has the time limit from section "Calling Codex", stated in its prompt and enforced by the CLI/tool timeout flag or `with_limit`.

`review` does not create git worktrees, does not `orca worktree create`, does not checkout. Orca may only open agent terminals in the current worktree, or call headless.

Before spawning and after both reply:

```bash
git status --porcelain
```

Different in `review` → stop. Do not revert.

## Model discovery on omp

```bash
omp config get modelRoles
```

Prints JSON `{role: "provider/model-id[:effort]"}`. Pick two roles with different model ids, and different from the parent's model if there is a choice. Parent is the author: the two auditors must be from different families; one of them may be from the implementer's family. Family is judged by model id, not provider: one provider can serve models from other families (e.g. a proxy provider serving both Claude and Gemini). Do not write this machine's selectors into the skill. Roles unreadable → ask once.

Spawn once, in parallel, read-only agents (a review agent that the session docs say writes no files). One `model` per task, set explicitly at spawn or set on the agent before it runs. Do not spawn auditors as `scout`: that agent runs on the runtime's own role (often a small model or a model outside the chosen pair), not the pair the parent chose. Take each auditor's real model from the agent session metadata (task tool output, transcript or session file, session config), not from the agent's own claim in `auditor.model`; unreadable → treat the model id as unknown (section "Round-1 contract"): cancel the pair, pick again, do not score on that pair. Round-1 prompts are identical and contain no one's findings.

On omp, `agent://<id>/model` may be unreadable. The real model is in the agent's session file: `~/.omp/agent/sessions/<encoded cwd>/<parent session>/<agent name>.jsonl`, field `model` (with `provider`) of the run records. Skip records with `purpose: auto-thinking`: that is a runtime helper role (e.g. a judge choosing the thinking level), not the audit model. More than one audit model in the file → treat the model id as unknown.

Round 2, after both have replied and only when the round-2 contract selects a finding: spawn the same two models again. A receives the selected findings of B's log. B receives the selected findings of A's log. Do not pass the score the parent has in mind.

Head has new commits after review (any mode): review the new part with [templates/prompt-followup.md](templates/prompt-followup.md); do not hand-write a prompt. New commits written by the parent (e.g. `fix`): the parent becomes the author of that part, so the new part follows "Parent is the author": mode two, two auditors that are not the parent session (the two existing mode-two auditor sessions may be resumed; in default mode spawn two fresh sessions, because the parent was auditor A). New commits written by someone else: send to the same auditor sessions that reviewed; in default mode the parent, as auditor A, records its own verdicts before reading B's. Every follow-up output (the parent's and each auditor's) is saved at `$work/followup-<k>-<auditor>.yaml`, where `<k>` is the follow-up run number (1, 2, …) and `<auditor>` is `a` or `b` as in round 1; a later run takes the `N…` finding entries from there.

At most two follow-up runs per PR, because each resume makes the auditor reread the whole session history and tokens grow with every run. After the second run: if only nits remain (no blocker, no unfixed or new important) → stop, list the remaining nits in the report with status "unfixed", no further follow-up. Blockers or importants remain → stop and ask the user whether to run another round, stating how many runs were done; never start a third run on your own. Head has new commits after the second run that nobody reviewed → never start a third run on your own; ask the user, and the report states that the score applies only to the reviewed SHA. When the auditor session history is too long (e.g. over about 500k input tokens per the log), the next run opens a fresh session using the "Fresh session" block of the follow-up template instead of resuming.

## Orca

Only when `orca status --json` runs. Do not change the orca executable between commands.

No `worktree create` in `review`. Two terminals, two installed and different agent ids:

```text
orca terminal create --worktree active --command "<agent>" --json
orca terminal wait --terminal <handle> --for tui-idle --timeout-ms 60000 --json
orca terminal send --terminal <handle> --text "<round-1 prompt>" --enter --wait-submit 30 --json
orca terminal wait --terminal <handle> --for tui-idle --timeout-ms <minutes * 60000> --json
```

`wait.satisfied` must be true before send. If send has not proven the turn started, do not resend. Read output with `orca terminal read`. Round 2 is another send on the same terminal, with the other auditor's log, and another wait with the time limit.

Start both limit waits right after their sends, side by side in the tool's background/async mode: each limit counts from the start of its own wait. A wait the runtime cut off is not a timeout; wait again for the time that is left.

The last wait enforces the time limit (section "Calling Codex"). It exits 1 with `error.code` `timeout` when the limit passes, but the agent keeps running: stop it with `orca terminal close --terminal <handle> --json`, which kills its process (`ptyKilled: true`). Never use what a stopped terminal printed as a log. It is a timeout: see the Fallback table; the rerun needs a new terminal. Close only terminals this run created, never `--worktree … --all`.

An agent may still write files even when the prompt forbids it. Porcelain changed → stop, treat that pass as invalid.

Only `fix` / `full` may create a separate worktree when the fix needs isolation. `review` does not.

## Headless

Only when neither omp tasks nor orca can separate two models. Find the delegator binary on `PATH`. Do not guess absolute paths.

Two calls, two different targets, prompt on stdin, long enough timeout, no extra write-permission flags. Round 1 in parallel. Round 2 after both logs exist.

## Round-1 contract

Same input for every auditor, per [templates/prompt-r1.md](templates/prompt-r1.md): for each PR `pr<n>.diff`, `pr<n>.json` (body, commits with messages), snapshot `head<n>/` (and `base<n>/` if present), the repo rules and config read from base, if any. Auditors read local files, no network calls. The template keeps the prohibitions and the YAML output as is; do not rewrite it by hand.

`cmd` in the log is the command that ran, copied verbatim; one miscopied command makes round 2 unable to re-check. Commands run from `$work` with relative paths and no session shell variables (a verbatim `"$W/…"` still cannot be rerun on the other auditor's side). `line` is the line number in the `head<n>/` snapshot file, not the position in `pr<n>.diff`. `coverage` lists every assigned file with `full`, `partial` or `no`.

A single PR over ~2,000 diff lines: coverage is mandatory. The secondary auditor may be split by file groups (several `codex exec` runs, same prompt, each with its own list under "Files assigned to you"); record the groups in the log. Round 2 resumes the session of the group that holds the cited file.

The parent does not know which model id ran, or both logs are from the same model family → cancel the pair, pick again. Do not score on that pair.

`introduced_by_pr: unknown` must not lower the score. The parent verifies it or leaves it out of the score.

## Round-2 contract — audit the method, not the impression

Round 2 covers only findings whose severity is blocker or important, as logged or as the parent judges it after re-reading the cited line, plus parent candidates `P1…`. Each auditor's log is sent with its `auditor` block and only those findings. Parent candidates count as selected even when no finding is: then the prompt carries only the candidate block. Nothing selected → skip round 2 and say so in the report ("round 2 skipped: no blocker or important finding"). Nits skip round 2 because they never cap the score or close the gate, while each resume rereads the whole session (in one measured run, round 2 read 1.45 times the input tokens of round 1). The parent still re-reads every nit (Parent synthesis, step 1), drops a nit it cannot confirm, and lists the rest as "not cross-checked".

Each auditor re-reads the lines the other side cited. For each finding:

| Verdict | When |
|---|---|
| `accept` | The search had a path, the cited line contains the claim, the check reproduces, no pre-existing defect mixed in |
| `reject` | Wrong line, the command could not produce that claim, an old defect counted as the PR's, a required caller ignored, contradicts a stated repo rule |
| `unverified` | The claim may be true but the log is not enough to re-check. Cited line correct and own re-check reproduces the claim, but the logged command is miscopied: `unverified` with reason `method transcription:`, not `reject` |

No new findings in round 2. New findings come only from round 1 or from the parent after it verifies them itself and records source `parent`. When the parent is the author there is no source `parent`; the only exception is a candidate `P1…` about patterns the repo warns against (SKILL.md section 4), sent through the "Parent candidates" block of `prompt-r2.md` or `prompt-followup.md`; a candidate enters the score only through an auditor verdict.

Prompt and verdict YAML: [templates/prompt-r2.md](templates/prompt-r2.md).

An empty method field is a method error, even if the conclusion sounds reasonable. `accept` without `files_read` pointing at the claim → the parent downgrades it to `unverified`.

## Parent synthesis

A finding enters the score only when:

1. The parent re-reads `file:line` at the PR head revision, or reruns the cited read command and the output matches the claim.
2. Blocker or important: the other auditor did not `reject` it for a reason the parent confirms. A nit has no round-2 verdict; step 1 alone decides it. If the other `reject`s but the parent still sees evidence: reproduce the reject, i.e. run a read command or a small command that checks exactly what the reject asserts. Output contradicts the reject (e.g. the auditor says "`step` still prints the failing command", the parent runs `step` with the same `2>/dev/null` redirect and nothing is printed) → record the command, the output and why the reject is wrong, then keep the finding. Output matches the reject, or no command can check it → trust the reject. Exception: for an `unlikely` finding, a reject only because the impact depends on an unproven condition is not a valid reason (see `prompt-r2.md`); the parent ignores that reject, records why, and judges the finding like any other. Drop it only if the snapshot shows the condition cannot occur.
3. `introduced_by_pr` is true, checked against base.
4. Coverage: the union of both auditors' coverage. A code file in the diff that both marked `no` → write "unchecked" in the report and apply the coverage cap in [gates.md](gates.md). To read it, the parent reads it itself and records source `parent`, unless the parent is the author.

Both `accept` but the parent cannot open the line → not scored. Record as unverified.

Record method disagreements briefly in the report. Do not average the two models' scores. One score, the parent's, after the gates above.

A finding the parent sees itself, absent from both logs: may be added under the same evidence standard, with source `parent`, and the score is not raised just because the parent likes it.

## What the parent never fully delegates

Even if both auditors are silent: secrets, odd commits, commit convention, base code lost while resolving conflicts, the same pattern outside the diff, patterns the repo warns against in comments, CI from `scripts/ci_check.py`. These stay the parent's job per SKILL.md section 4.

## Fallback for missing tools

| Missing | Do |
|---|---|
| `gh` not authenticated | Stop intake. Do not review a diff guessed from a local directory unless the user gives the exact head SHA and diff |
| No task tool | Go to orca, then headless |
| Orca not running | Do not open the app yourself to review. Go headless or ask |
| One auditor times out | Do not score with the remaining auditor. Rerun that auditor once, same model and effort, double the timeout; still over → write `state.json`, ask. Do not lower model or effort on your own |
| Secondary auditor out of quota, or model will not run | Do not score with one auditor, do not retry in a loop. Write `$work/state.json` (`{pr, head, model, done: [...], error, a_r1}`) and print the error verbatim (with reset time if Codex reports one). `audit.backup_model` set and from a different family than the parent → ask once whether to use it; not set → ask whether to wait or change model |
| Auditor modified the tree in `review` | Stop. Report the files. Do not clean up |
| Test command not discoverable | Write "could not run". Do not invent commands, do not invent results |
