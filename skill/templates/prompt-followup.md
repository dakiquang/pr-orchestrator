# Prompt review lại phần mới (auditor)

Dùng khi head của PR có commit mới sau lần review (thường là commit sửa finding). Ai nhận prompt này (cùng phiên hay phiên mới, khi parent viết commit mới) theo [executors.md](../executors.md), đoạn "Head có commit mới sau review". Parent ghi `$work/fix-<sha>.diff` (`git show <sha>` hoặc diff từ SHA đã review tới head mới) và snapshot mới `head<n>b/`, điền các chỗ `<…>`, rồi gửi: `codex exec resume <thread>` với cùng cờ như vòng 2 (mục "Gọi Codex"), hoặc nhắn lại agent omp đó. Mode hai: gửi cho cả hai auditor.

```text
Follow-up audit, read-only, same rules as round 1 (local files only, no writes, no network, cwd = work directory, relative paths, line numbers from the snapshot).
The author changed the PR after review in <sha list> (diff: fix-<sha>.diff; new snapshot: head<n>b/). <Other changes on the branch, e.g. "It also merged main; that part is PR #<m>, already reviewed.">
Findings the author says are fixed: <ids>. Findings rejected in round 2 and left unchanged: <ids or "none">.
<Phiên mới (không có ngữ cảnh vòng 1): thêm "Round-1 rules:" kèm nguyên phần Rules và Method của prompt-r1.md đã gửi; "Output schema:" kèm nguyên khối YAML sau "Output only this YAML" của prompt-r1.md; "Original diff: pr<n>.diff, snapshot head<n>/"; và "Findings under review:" kèm nguyên entry YAML của từng id ở trên (claim, file, line, impact, verified_by): finding vòng 1 chép từ log vòng 1 (`a-r1.yaml`, và output của auditor B, vd. `b-r1.md` khi chạy Codex), với finding N… từ `$work/followup-<k>-<auditor>.yaml` của lượt follow-up đã nêu nó. Cùng phiên: bỏ dòng này.>
<Chỉ khi parent là tác giả và có candidate `P1…` (SKILL.md mục 4) về phần mới chưa được auditor nào ra verdict: thêm "Parent candidates (author mode): for each, add a verdicts entry with verdict: accept|reject|unverified instead of resolved." kèm YAML của từng candidate. Không có thì bỏ dòng này.>
For each fixed finding, check whether the change resolves it. Then look for new defects introduced by the new commits only.

Output only this YAML:
verdicts:
  - id: <id>
    resolved: true|false  # parent candidates: verdict: accept|reject|unverified
    lines_reread: path:start-end
    reason: one sentence
findings: []  # same schema as round 1, ids N1..., empty if none
```

`resolved: false` hoặc có finding `N…` mới → finding đó đi qua đúng quy trình vòng 2 trong [executors.md](../executors.md) trước khi vào điểm.
