# Gates

Repo rules and the repo's required checks override this file. The merge threshold is `merge.min_score` in config, default 8.0. Everywhere below, "threshold" means that value.

This file is the only place that defines the merge gate, score caps and score bands. The comment template and SKILL.md refer here; they do not redefine them.

## Merge gate

The gate opens when all of these hold:

1. Score ≥ threshold, computed after caps.
2. No blocker remains, and no important finding caused by the PR remains (any kind, not only correctness or security).
3. Required tests do not fail. CI comes from `scripts/ci_check.py` on the exact reviewed SHA: exit `1` (failed) and exit `4` (CI unreadable) always close the gate, even when `merge.require_ci` is false. Exit `2` (`pending`, `awaiting_approval`, `no_checks`) means CI has not decided: `require_ci: true` demands exit `0`, so all three close the gate; with the default `require_ci: false` they do not block on their own, but record the exact status and reason; do not call it green or broken.
4. PR is open, mergeable, no conflicts.
5. No unresolved review request that the repo treats as required.
6. The PR head is still the reviewed SHA. New commits → review the new part first.
7. PR is no longer a draft. Draft is the only condition `full` may clear by itself, with `gh pr ready`, and only when conditions 1–6 already hold; record that it was done.

One condition missing → gate closed. Do not lower the gate just to get a merge done.

An open gate only says the PR passes technically. Merging still needs permission:

- Only `full`, and only for the exact PR that chat called `full` on.
- Chat has not narrowed it to review-only after calling `full`.
- `fix` does not merge unless chat also says merge.

## Score caps

Apply after rounding to 0.5. When several caps apply, take the lowest. The cap wins if rounding exceeds it.

| Condition caused by the PR | Cap |
|---|---:|
| 1–2 blockers | 6.5 |
| ≥ 3 blockers | 5.0 |
| An important correctness or security finding remains | 7.5 |
| Required tests fail because of the PR | 7.5 |

Coverage: a code file in the diff that both auditors marked `no` (and the parent has not read itself) → cap 8.5, write "unchecked" for each file. This cap is not caused by the PR and does not close the gate by itself.

Pre-existing blockers do not trigger caps. Record them separately.

Nits do not trigger caps and do not block merge. Still list them.

An important finding outside correctness/security does not trigger a cap, but still closes the merge gate (condition 2).

## Score bands

Use to cross-check the weighted score against the remaining findings. The 8.0 mark is the default threshold; when config sets another threshold, that mark moves with it.

| Band | Findings caused by the PR | Verdict |
|---|---|---|
| 9.0–10 | No blocker, no important; few or no nits | Can merge if the gate is open |
| 8.0–8.5 | No blocker, no important; nits or a small test gap remain | Can merge if the gate is open |
| 7.0–7.5 | Important remains, or below threshold. Required tests fail (cap 7.5) → "Do not merge yet" per the Verdict table | Fix before merge |
| 5.5–6.5 | 1–2 blockers | Do not merge yet |
| ≤ 5.0 | ≥ 3 blockers, or misses the main requirement | Do not merge yet |

Anchor examples (real reviews, same default rubric):

| PR | Remaining findings | Score |
|---|---|---:|
| `dakiquang/qk#35` | none; full regression tests; one extra blank line fixed while resolving a conflict | 9.5 |
| `dakiquang/qk#37` | important fixed in the PR with a test; one scope limit stated in the description | 9.0 |

A score outside the band that matches the findings → recheck each category score, then record the reason if you keep it. Caps always beat bands.

## Verdict

| Condition | Verdict |
|---|---|
| Merge gate open (section Merge gate, conditions 1–7) | Can merge |
| No blocker, required tests do not fail, but the gate is closed (below threshold, important remains, CI failed, required CI not green, not mergeable, required review request remains) | Fix before merge |
| Blocker remains, or required tests fail | Do not merge yet |

## Fix round

`fix` / `full`: verify → smallest fix → test the fixed part → parent re-reads the fix diff → rescore once.

Lower PR of a PR stack: the fix must be carried up to the upper PR per write-modes.md section 7 before rescoring or merging the upper PR; if the upper PR still contains the old defect, that finding still stands on the upper PR.

No third round. Still stuck at the gate → stop, present the remaining findings, ask. Do not loosen tests, disable hooks, or delete assertions to get green.

Fixes must not touch `protected_paths`. Diff touches such a path → finding; do not keep fixing within those paths.

## Review

No write commands. No comment unless chat asks for one after seeing the score — even then it is a separate action and does not raise the mode to `full`.

## Failing checks

Fix failures caused by the PR, only in `fix` / `full`. Failure exists on base: report it as baseline, do not deduct, do not "fix it on the side" unless chat asks.

Do not weaken CI, do not change check config to dodge errors.

## Sync

`--target` is required. Missing → ask once; do not pick a branch. Conflict → stop. No force-push. Steps are in write-modes.md section 8.
