# Round-2 prompt (auditor, same session as round 1)

Send with `codex exec resume <thread>` (see executors.md). The parent copies `a-r1.yaml` verbatim into the `<…>` slot, keeping its `auditor` block and only the findings selected for round 2 (executors.md, section "Round-2 contract"). Nothing selected (no blocker, no important, no parent candidate) → round 2 is skipped; do not send this prompt. Only candidates selected → the log slot is "none" and the candidate block is sent.

```text
Round 2. Below is the other auditor's round-1 log. Audit its method, not its tone.
Time: this audit is stopped after <minutes> minutes; plan your reading to report within that time.

For every finding, re-read the cited file and lines yourself, then give one verdict:
- accept: the search could produce the claim, the cited line contains it, the check reproduces, and it is not a pre-existing defect.
- reject: wrong line, the command could not produce the claim, a pre-existing defect counted as the PR's, a required caller ignored, or it contradicts a stated repository rule.
- unverified: the claim may be true but the log is not enough to re-check it.

If the cited line contains the claim and your own re-check reproduces it, but the logged command is miscopied (for example quoting or escapes differ), answer unverified with a reason that starts "method transcription:". Do not reject for that alone.

Also check the stated likelihood and trigger. If the defect is real but the trigger is unrealistic or the likelihood is overstated, still accept, and start the reason with "likelihood:" followed by the level you found and why.

Do not reject an unlikely finding only because its impact depends on a condition that has not been shown to occur: its likelihood already says so. Judge it by the accept criteria above. Reject it if the snapshot shows the condition cannot occur (then the defect is not real), or for the reasons listed above.

Do not add new findings. Same rules as round 1: read-only, no network.

Output only this YAML:
verdicts:
  - id: A1
    verdict: accept|reject|unverified
    lines_reread: path:start-end
    reason: one sentence

Other auditor's log (blocker and important findings only):
<contents of a-r1.yaml, selected findings only>

<Only when the parent is the author and found patterns the repo warns against (SKILL.md section 4): add "Parent candidates (author mode): give each a verdict like the findings above; do not stay silent." with the YAML of each candidate `P1…` (same finding schema, with the `file:line` of the warning and of the diff spot using that pattern). None: drop this block.>
```
