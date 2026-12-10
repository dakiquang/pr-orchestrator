# Follow-up review prompt for the new part (auditor)

Use when the PR head has new commits after review (usually commits fixing findings). Who receives this prompt (same session or a fresh one, when the parent wrote the new commits) follows [executors.md](../executors.md), paragraph "Head has new commits after review". The parent writes `$work/fix-<sha>.diff` (`git show <sha>` or the diff from the reviewed SHA to the new head) and a new snapshot `head<n>b/`, fills the `<…>` slots, then sends: `codex exec resume <thread>` with the same flags as round 2 (section "Calling Codex"), or messages that omp agent again. Mode two: send to both auditors.

```text
Follow-up audit, read-only, same rules as round 1 (local files only, no writes, no network, cwd = work directory, relative paths, line numbers from the snapshot).
Time: this audit is stopped after <minutes> minutes; plan your reading to report within that time.
The author changed the PR after review in <sha list> (diff: fix-<sha>.diff; new snapshot: head<n>b/). <Other changes on the branch, e.g. "It also merged main; that part is PR #<m>, already reviewed.">
Findings the author says are fixed: <ids>. Findings rejected in round 2 and left unchanged: <ids or "none">.
<Fresh session (no round-1 context): add "Round-1 rules:" with the full Rules and Method parts of the prompt-r1.md that was sent; "Output schema:" with the full YAML block after "Output only this YAML" of prompt-r1.md; "Original diff: pr<n>.diff, snapshot head<n>/"; and "Findings under review:" with the full YAML entry of each id above (claim, file, line, impact, verified_by): round-1 findings copied from the round-1 logs (`a-r1.yaml`, and auditor B's output, e.g. `b-r1.md` when running Codex), with finding N… from `$work/followup-<k>-<auditor>.yaml` of the follow-up run that raised it. Same session: drop this line.>
<Only when the parent is the author and has candidates `P1…` (SKILL.md section 4) about the new part that no auditor has given a verdict on: add "Parent candidates (author mode): for each, add a verdicts entry with verdict: accept|reject|unverified instead of resolved." with the YAML of each candidate. None: drop this line.>
For each fixed finding, check whether the change resolves it. Then look for new defects introduced by the new commits only.

Output only this YAML:
verdicts:
  - id: <id>
    resolved: true|false  # parent candidates: verdict: accept|reject|unverified
    lines_reread: path:start-end
    reason: one sentence
findings: []  # same schema as round 1, ids N1..., empty if none
```

`resolved: false` on a blocker or important, or a new blocker or important `N…` finding → that finding goes through the round-2 process in [executors.md](../executors.md) before it enters the score. A nit (still unresolved or new) is re-read by the parent only, like round-1 nits.
