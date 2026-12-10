# Comment template

The template is in English. Render it in the output language: config `language` when set, otherwise the user's language. Translate the structure and labels; do not keep English when the output language is another one.

`voice` (default `a/anh`) applies only to Vietnamese output: the speaker is the first part (`a`), the PR author is addressed with the second part (`anh`). Other languages ignore `voice`.

Before posting or printing: apply voice and language per the above. No praise. No sentence without evidence in the report.

An excluded finding gets one line of reason, no long explanation.

## Your own PR

`self_review` (SKILL.md section 1) is true → still score, still list findings, still post if the caller asks. Differences from a normal PR:

- Drop the `cc @<author> …` line. Do not mention the author.
- No "review done" or "please take another look" phrases.
- No pronouns in any section, including "Review sources" and "Excluded". Write subjectless sentences: "Excluded", "Re-read the cited lines".
- Replace the opening line with one line: `Score X/10 — <verdict>. <N findings left to fix | no findings blocking merge>.`

`voice` does not apply to your own PR.

## Template

```markdown
## Scored review — <issue-id or "no issue"> / PR #<number>

**Total score: X / 10** <no usable requirements: "(provisional — not enough basis to assess acceptance; computed on the other four categories)">
**Verdict:** Can merge | Fix before merge | Do not merge yet

<opening line — see end of file>

### Review sources
- **Auditors:** <model A> and <model B> — cross-audit of how findings were found and verified. Disagreements: <short, or none>. <Round 2 covered: blockers, importants and parent candidates, or "skipped: no blocker or important finding"; nits re-read by the parent only, not cross-checked>. <Parent is the author: "Parent is the author — mode two, parent is not an auditor">
- **Coverage:** <full, or list of unchecked files>
- **Parent:** re-read the cited lines before scoring them
- **Rules / issue:** <rule paths applied, issue id, or "issue unavailable — scored against the PR description">
- **Requirements source:** <issue | acceptance in PR description | PR description only | none — provisional report>
- **CI:** <status and exit of scripts/ci_check.py on the reviewed SHA, with the reason if not success. Do not call it local tests if none ran>
- **Limits:** one audit pass is not exhaustive; another pass on the same head may find more. <paths not reached by CI or tests, if any>

### Merge gate
- Blockers: <count, file:line, or none>
- Remaining importants: <count, or none>
- Tests / CI: <commands run + exit, or "not run locally"; CI separately>
- Score cap: <cap applied, or none>
- Mergeable: <state>

### Requirements ↔ diff
<!-- Drop the whole section if there is no issue and no acceptance in the PR description. -->

| Requirement | Diff | Result |
|---|---|---|
| <condition> | <file or "none"> | met / not met / out of scope |

### Score table
<!-- One row per category of the applied rubric, exact name and weight. Below is the default rubric. No usable requirements: the Requirements row says "not enough basis" in the Score column. -->

| Category | Weight | Score | Evidence |
|---|---:|---:|---|
| Correctness / security / blocker | 35% | … | … |
| Requirements / acceptance | 25% | … | … |
| Quality and architecture | 15% | … | … |
| Tests and verification | 15% | … | … |
| Scope and maintenance | 10% | … | … |

### Findings
<!-- Numbered, blockers first, then importants, then nits. Only verified findings caused by the PR. -->

1. **[blocker|important|nit]** `file:line` — problem. Impact: … Fix: …

### Not blocking merge
- <verified nits, or pre-existing defects not deducted, or head behind base>

### Excluded
- <id> `file:line` — <wrong / pre-existing / could not verify / auditor reject correct>

### Conclusion
<1–2 sentences. Can it merge, and because of which gate.>
```

Take the verdict from the Verdict table in [gates.md](../gates.md). Do not set other conditions.

## Opening line

Someone else's PR:

- Cannot merge yet: `cc @<author> review done; findings below, not merging yet, please take another look.`
- Can merge: `cc @<author> review done, score X/10, can merge.`

In Vietnamese output, use the speaker and address form from `voice`. Do not keep the default `a` if config sets another voice.

Your own PR: the neutral line from section "Your own PR", no cc, no pronouns.
