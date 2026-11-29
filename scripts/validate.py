#!/usr/bin/env python3
"""Checks that the skill is complete and safe to publish."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skill"
README = ROOT / "README.md"
errors = []


def check(ok, message):
    if not ok:
        errors.append(message)


def section(text, heading):
    """Body of a markdown section, up to the next heading of the same or higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    match = re.search(rf"^{re.escape(heading)}\b.*$", text, re.M)
    if not match:
        return ""
    rest = text[match.end():]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.M)
    return rest[: end.start()] if end else rest


main = (SKILL / "SKILL.md").read_text(encoding="utf-8")
front = re.match(r"^---\n(.*?)\n---\n", main, re.S)
check(front, "SKILL.md: missing frontmatter")
if front:
    check("name: pr-orchestrator" in front[1], "SKILL.md: wrong name")
    check("description:" in front[1], "SKILL.md: missing description")

docs = sorted(SKILL.rglob("*.md")) + [README]
for path in docs:
    text = path.read_text(encoding="utf-8")
    for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
        check((path.parent / target).exists(), f"{path.name}: broken link {target}")

# Rubric: the block under `rubric:` runs to the next top-level key. Blank and comment lines are skipped;
# every other line must be `  key: <non-negative int>`, with no duplicate keys or blocks.
config = (SKILL / "config.example.yml").read_text(encoding="utf-8")
lines = config.splitlines()
rubric = {}
starts = [i for i, line in enumerate(lines) if re.match(r"rubric:\s*(#.*)?$", line)]
check(len(starts) == 1, f"config: expected one rubric block, found {len(starts)}")
if starts:
    for line in lines[starts[0] + 1:]:
        if re.match(r"\S", line) and not line.startswith("#"):
            break
        if not line.strip() or line.strip().startswith("#"):
            continue
        match = re.fullmatch(r"  (\w+): (\d+)(?:\s+#.*)?\s*", line)
        check(match, f"config: bad rubric line {line.strip()!r}")
        if match:
            check(match[1] not in rubric, f"config: duplicate rubric key {match[1]}")
            rubric[match[1]] = int(match[2])
    check(rubric, "config: empty rubric")
    total = sum(rubric.values())
    check(total == 100, f"config: rubric sums to {total}, expected 100")

# Every published rubric table must list the config categories, by name and weight, in the same order.
LABELS = {  # config key -> (Vietnamese label prefix, English label prefix)
    "correctness": ("Đúng đắn", "Correctness"),
    "requirements": ("Yêu cầu", "Requirements"),
    "quality": ("Chất lượng", "Quality"),
    "tests": ("Test", "Tests"),
    "scope": ("Phạm vi", "Scope"),
}
for key in rubric:
    check(key in LABELS, f"config: rubric key {key} has no label in validate.py")
tables = {
    "SKILL.md ## 6. Chấm": (section(main, "## 6. Chấm"), 0, r"^\|([^|]+)\|\s*(\d+)%\s*\|\s*$"),
    "pr-comment.md ### Bảng điểm": (
        section((SKILL / "templates/pr-comment.md").read_text(encoding="utf-8"), "### Bảng điểm"),
        0,
        r"^\|([^|]+)\|\s*(\d+)%\s*\|",
    ),
    "README.md ## Scoring": (section(README.read_text(encoding="utf-8"), "## Scoring"), 1, r"^\|([^|]+)\|\s*(\d+)\s*\|\s*$"),
}
for name, (body, lang, row) in tables.items():
    found = [(label.strip(), int(n)) for label, n in re.findall(row, body, re.M)]
    expected = [(LABELS.get(key, ("?", "?"))[lang], weight) for key, weight in rubric.items()]
    ok = len(found) == len(expected) and all(
        label.startswith(want) and n == weight for (label, n), (want, weight) in zip(found, expected)
    )
    check(ok, f"{name}: rubric {found} does not match config {expected}")

# Every config key must be documented: top-level as `key` or `key.…`, keys under audit/merge as `parent.key`.
skill_text = "\n".join(p.read_text(encoding="utf-8") for p in SKILL.rglob("*.md"))
parent = None
for line in lines:
    match = re.match(r"^( *)(\w+):", line)
    if not match:
        continue
    indent, key = match[1], match[2]
    if not indent:
        parent = key
        check(re.search(rf"`{key}[`.]", skill_text), f"config: `{key}` not documented in skill/*.md")
    elif parent in ("audit", "merge"):
        check(re.search(rf"`{parent}\.{key}[`: ]", skill_text), f"config: `{parent}.{key}` not documented in skill/*.md")

# Audit method contract: commands logged verbatim, per-file coverage, and no reject for a miscopied command alone.
r1 = (SKILL / "templates" / "prompt-r1.md").read_text(encoding="utf-8")
r2 = (SKILL / "templates" / "prompt-r2.md").read_text(encoding="utf-8")
check("verbatim" in r1, "prompt-r1.md: commands must be logged verbatim")
check("coverage:" in r1, "prompt-r1.md: missing per-file coverage")
check("method transcription" in r2, "prompt-r2.md: missing the method transcription verdict")
check("not the position in pr" in r1, "prompt-r1.md: line numbers must come from the head snapshot, not the diff")
check("no shell variables" in r1, "prompt-r1.md: logged commands must be rerunnable from the work directory")
check("Requirements (source:" in r1, "prompt-r1.md: missing the shared requirements block")
check("chưa đủ cơ sở đánh giá acceptance" in main, "SKILL.md: missing the provisional rule for missing requirements")
check("hoặc `forbid_ai_attribution` là true" not in main and "chỉ áp cho commit và comment do skill tạo" in main,
      "SKILL.md: forbid_ai_attribution governs the skill's own output, not findings on someone else's PR")
executors = (SKILL / "executors.md").read_text(encoding="utf-8")
check("tái hiện lời reject" in executors and "không có lệnh nào kiểm được → tin lời reject" in executors,
      "executors.md: a reject must be reproduced before the parent overrules it")
check("Tiêu đề PR một mình không là yêu cầu dùng được" in main, "SKILL.md: a title alone must not count as requirements")
check("Không spawn auditor bằng `scout`" in executors, "executors.md: mode-two auditors must not be spawned as scout")
check("không lấy theo lời agent tự khai" in executors and "không xác minh được model" not in executors,
      "executors.md: auditor model must come from session metadata; unreadable means cancel the pair")
check("Commit mới do parent viết" in executors, "executors.md: fixes written by the parent need independent follow-up auditors")
followup = SKILL / "templates" / "prompt-followup.md"
followup_text = followup.read_text(encoding="utf-8") if followup.is_file() else ""
check("resolved: true|false" in followup_text and "Findings under review:" in followup_text,
      "templates/prompt-followup.md: missing the follow-up review template or the context for fresh sessions")
check("prompt-followup.md" in executors, "executors.md: follow-up review must use templates/prompt-followup.md")
for phrase, why in [("file phiên của agent", "the omp model comes from the agent session file"),
                    ("Bỏ qua bản ghi có `purpose: auto-thinking`", "auto-thinking records are not the audit model"),
                    ("Có hơn một model làm audit trong file → coi như không biết model id", "several audit models mean unknown")]:
    check(phrase in executors, f"executors.md: {why}")
for phrase, why in [('"Output schema:" kèm nguyên khối YAML', "fresh follow-ups need the round-1 output schema"),
                    ("với finding N… từ `$work/followup-<k>-<auditor>.yaml`", "fresh follow-ups need the source of N… findings")]:
    check(phrase in followup_text, f"templates/prompt-followup.md: {why}")
check("`$work/followup-<k>-<auditor>.yaml`" in executors, "executors.md: say where every follow-up output is saved")
check("likelihood: likely|possible|unlikely" in r1 and "trigger:" in r1, "prompt-r1.md: findings must state likelihood and a trigger path")
check("`unlikely` tối đa là nit (không được là blocker hay important), trừ rủi ro bảo mật hoặc mất dữ liệu" in main
      and "Parent hạ mức khi trigger không thực tế" in main, "SKILL.md: severity must account for likelihood")
check("still accept, and start the reason with \"likelihood:\"" in r2, "prompt-r2.md: round 2 must accept an overstated likelihood with a likelihood: reason")
check("Do not reject an unlikely finding only because its impact depends on a condition" in r2
      and "Judge it by the accept criteria above" in r2
      and "Reject it if the snapshot shows the condition cannot occur" in r2,
      "prompt-r2.md: an unlikely finding with a conditional impact is judged by the normal accept criteria")
check("impact phụ thuộc điều kiện chưa chứng minh" in executors,
      "executors.md: the parent must not trust a reject based only on an unproven condition")
comment_tpl = (SKILL / "templates" / "pr-comment.md").read_text(encoding="utf-8")
check("Mẫu repo tự cảnh báo" in main and "mẫu repo tự cảnh báo" in executors
      and "không đưa vào context vòng 1 (vòng 1 vẫn mù)" in main and "candidate `P1…`" in main,
      "SKILL.md/executors.md: the parent must check diff code against the repository's own warnings, also in author mode")
check("Parent candidates (author mode)" in r2 and "Parent candidates (author mode)" in followup_text
      and "candidate `P1…` về mẫu repo tự cảnh báo" in executors,
      "prompt-r2.md/prompt-followup.md/executors.md: author-mode candidates need a template slot and a contract exception")
check("**Giới hạn:**" in comment_tpl and "một lượt audit không vét hết" in comment_tpl,
      "pr-comment.md: the report must say one audit pass is not exhaustive")
write_modes = SKILL / "write-modes.md"
write_text = write_modes.read_text(encoding="utf-8") if write_modes.is_file() else ""
check("Comment, merge, release, sync" in write_text and "Comment, merge, release, sync" not in main
      and "`review` không đọc" in main,
      "SKILL.md: write-mode steps live in write-modes.md, which review does not load")
for phrase in ["Lỗi đã có trên base là baseline", "`git diff --cached --check`", "Config `commit_email` có giá trị mà email khác → dừng",
               "--match-head-commit <SHA đã review>", "đa số hai parent → merge commit", "`git cherry-pick -x <sha>…`",
               "Tag trỏ đúng đầu nhánh release"]:
    check(phrase in write_text and phrase not in main, f"write-modes.md: moved rule missing or duplicated in SKILL.md: {phrase}")
for phrase in ["Tối đa hai lượt follow-up", "chỉ còn nit", "không tự chạy lượt thứ ba",
               "Head có commit mới sau lượt thứ hai", "khối \"Phiên mới\" của mẫu follow-up"]:
    check(phrase in executors, f"executors.md: follow-up cap rule missing: {phrase}")

# Bundled scripts run from the skill directory, never relative to the repository under review.
check("<skill_dir>/scripts/ci_check.py" in main, "SKILL.md: ci_check.py must be invoked as <skill_dir>/scripts/ci_check.py")
check(not re.search(r"python3 scripts/ci_check", skill_text), "skill: ci_check.py invoked relative to the reviewed repository")

for path in [p for p in SKILL.rglob("*") if p.is_file()] + [README]:
    text = path.read_text(encoding="utf-8")
    check(not re.search(r"/Users/|/home/\w", text), f"{path.name}: personal path")
    check(not re.search(r"\b(ghp_|sk-ant-|AKIA)[A-Za-z0-9]", text), f"{path.name}: looks like a secret")

for error in errors:
    print(f"FAIL {error}")
print(f"{'FAILED' if errors else 'OK'}: {len(docs)} documents checked")
sys.exit(1 if errors else 0)
