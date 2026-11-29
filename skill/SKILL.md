---
name: pr-orchestrator
description: >-
  Điều phối review pull request dùng chung mọi repo: hai model khác nhau audit
  chéo cách tìm và kiểm chứng, rồi chấm điểm. Tuỳ mode mới sửa nhỏ, test,
  comment, merge, release, hoặc sync. Dùng khi người dùng gọi /pr-orchestrator
  hoặc yêu cầu review, chấm điểm, sửa finding, comment, merge, hay đồng bộ một
  PR. Không gắn repo, package manager, runtime, hay tên nhánh.
---

# PR Orchestrator

Skill dùng chung. Không có repo mặc định, không có package manager mặc định, không có nhánh base mặc định, không có lệnh test mặc định.

Đọc hết các file này trước khi kết luận:

1. [executors.md](executors.md) — hai model audit chéo; omp hoặc orca
2. [gates.md](gates.md) — trần điểm, cổng merge, vòng sửa
3. [templates/pr-comment.md](templates/pr-comment.md) — mẫu comment
4. `.pr-orchestrator.yml` ở gốc repo, nếu có. Mẫu nằm cạnh skill này: `config.example.yml`. Không tự tạo file đó trong repo.

Mọi đường dẫn tương đối ở trên nằm trong thư mục skill (`skill://pr-orchestrator/...`).

## Luật nào thắng

Luật repo thắng skill này. Đọc những file tồn tại, theo thứ tự:

1. `AGENTS.md`, `CLAUDE.md`, `REVIEW.md`
2. `.cursor/rules/`
3. `docs/rules/`, `CONTRIBUTING.md`
4. Skill cục bộ của repo (`.omp/skills/`, `.agents/skills/`, `.claude/skills/`, `.codex/skills/`)

Rubric hoặc skill chấm điểm của repo ghi đè rubric mặc định khi nó nói rõ trọng số. Vẫn trích rule cụ thể khi trừ điểm. Không bịa rule.

## Mode

| Mode | Việc làm | Được thay đổi |
|---|---|---|
| `review` | intake đọc → audit chéo → kiểm chứng → chấm | không |
| `fix` | review → sửa nhỏ nhất → test → chấm lại một lần | có, trong phạm vi finding |
| `full` | review → fix → test → comment → merge đúng PR này | có |
| `test` | tìm và chạy test liên quan | chỉ chạy test |
| `sync` | đưa commit đã merge sang nhánh `--target` | có, chỉ cherry-pick |

Chỉ đưa PR, không nêu mode → `review`.

`full` chỉ cho phép, với đúng PR này: push commit sửa, comment điểm, gỡ draft khi cổng khác đã mở, merge. Đóng PR khác, tạo release, sửa body PR, force-push, xoá nhánh: cần một câu riêng trong chat này. Một lần đồng ý không áp dụng cho việc khác, PR khác, hay nhánh khác.

## An toàn

- `review` là read-only với repo. Không checkout, fetch, stash, commit, push, comment, merge, sửa file, tạo worktree, tạo nhánh. Danh sách lệnh được phép nằm ở mục Intake. Ngoại lệ duy nhất: file tạm trong `$work` (thư mục `mktemp -d` ngoài repo) cho diff, snapshot, prompt và log auditor — xem [executors.md](executors.md).
- Worktree bẩn: không tự stash. `fix` / `full` / `test` dừng và hỏi nếu checkout sẽ đè thay đổi chưa commit. `review` vẫn đọc PR từ xa, và ghi nhận worktree bẩn.
- Không `--no-verify`, force-push, reset huỷ diễn, commit secret, xoá nhánh nếu người dùng không yêu cầu.
- Không thêm dòng tác giả, `Co-Authored-By`, hay "Generated with" của AI. Chỉ thêm nếu convention của repo bắt buộc và `forbid_ai_attribution` không phải true. Mặc định là không thêm.
- Stash chỉ khi người dùng buộc dùng, và chỉ ngoài `review`: `git stash push -m <tag>`, lấy SHA, `git stash apply <sha>`, drop theo tag. Không `git stash` trần, không `pop`.
- Sửa thẳng working tree để người dùng tự test: không commit. Nói rõ nhánh và file.
- Sau auditor, `git status --porcelain` phải giống lúc bắt đầu `review`. Nếu khác: dừng, báo file đổi. Không revert, không stash.

## 0. Khám phá — không đoán

Lấy từ repo hoặc config. Thiếu và không suy được từ file thì hỏi một lần, hoặc ghi "chưa chạy được". Không bịa lệnh.

| Việc | Nguồn |
|---|---|
| Repo slug | URL PR, hoặc `gh repo view --json nameWithOwner`, hoặc `git remote get-url origin` |
| Base | `baseRefName` của PR. Không điền tên nhánh nếu metadata không có |
| Head | `headRefOid` / `headRefName` của PR |
| Lệnh test, typecheck, lint | config `commands` → workflow CI → script manifest / Makefile / tài liệu đóng góp. Không chọn sẵn một trình quản lý gói. Lệnh hẹp giữ runner, cwd và cờ discovery của lệnh gốc (mục 5) |
| Package manager, runtime | lockfile, trường package manager, file version, `engines`. Đọc giá trị thật |
| Ngôn ngữ comment, giọng | config `language` (mặc định `vi`), `voice` (mặc định `a/anh` = người nói `a`, người được gọi `anh`) |
| Tự review | tác giả PR so với các login gh trên máy, cộng `self_logins` trong config. Xem mục 1 |
| Tài khoản gh | config `gh_user`: có → mọi lệnh `gh` và push của skill dùng `GH_TOKEN=$(gh auth token --user <gh_user>)` theo từng lệnh (push qua credential helper tạm đọc biến đó). Không đổi tài khoản active, không ghi token vào lệnh hay file |
| Identity commit | `git config user.email` của repo; config `commit_email` có giá trị thì phải khớp. Kiểm trước mọi commit/push (mục 7) |
| Auditor | mặc định parent + `audit.secondary_cli` / `audit.secondary_model`; `audit.models` chỉ khi `audit.mode: two`. Chi tiết: [executors.md](executors.md) |
| Đường cấm sửa | chỉ `protected_paths` trong config. Không có danh sách mặc định |

Config thiếu field → dùng mặc định của skill, rồi vẫn khám phá lệnh và nhánh như trên. `repo` trong config chỉ dùng khi PR được đưa bằng số, không phải URL.

## 1. Intake

Tách args: mode, một hoặc nhiều PR (URL hoặc số), `--target`, `--filter`.

Nhiều PR (tối đa 3, hoặc ~2.000 dòng diff tổng; vượt thì chạy riêng): intake từng PR, một `$work` và một phiên auditor phụ chung, mỗi finding ghi `pr`. PR nối nhau (base là head của PR khác) thì ghi quan hệ vào prompt; mỗi diff so với base của chính PR đó. Chấm, cổng, comment, merge vẫn riêng từng PR. Một PR đơn vượt ~2.000 dòng: coverage bắt buộc, auditor phụ có thể chia theo nhóm file ([executors.md](executors.md)).

 `--wait` / `--background` chỉ là gợi ý chờ auditor, không mở thêm quyền sửa.

Đọc PR:

```bash
gh pr view <pr> --repo <slug> --json number,title,body,author,baseRefName,headRefName,headRefOid,state,isDraft,url,mergeable,mergeStateStatus,additions,deletions,changedFiles,files,commits,reviews,comments,statusCheckRollup
gh pr diff <pr> --repo <slug>
python3 <skill_dir>/scripts/ci_check.py --repo <slug> --pr <pr> --head <headRefOid> [--gh-user <gh_user>]
```

`<skill_dir>` là thư mục chứa file SKILL.md này (đường dẫn tuyệt đối runtime đã dùng để đọc nó), không phải cwd: lệnh chạy trong repo đang review, và repo đó có thể có `scripts/` riêng. `scripts/ci_check.py` của skill là nguồn quyết định CI: chỉ đọc, xét rollup, check run của đúng `headRefOid` và GitHub Actions run kèm `conclusion` (workflow hỏng trước khi tạo job không có check trong rollup, nên rollup hay `gh pr checks` có thể xanh giả). Chỉ run mới nhất của mỗi workflow và check mới nhất của mỗi tên được tính; run đã bị run mới thay trên cùng head không quyết định CI. In JSON; exit `0` success, `1` failed, `2` chưa quyết được với status `pending` (check đang chạy, hoặc chưa có check nào thành công, vd. chỉ có check skipped), `awaiting_approval` (GitHub Actions run chờ maintainer duyệt, thường gặp ở PR từ fork của người đóng góp lần đầu; CI chưa chạy, không phải CI hỏng; check của app khác báo `action_required` vẫn là failed) hoặc `no_checks` (repo không báo check nào cho head này), `3` với status `head_moved` (head khác SHA đã review) hoặc `not_open` (PR đã đóng hoặc merge), `4` lỗi công cụ. Có `--gh-user` thì token lấy cho host trong `GH_HOST` (mặc định `github.com`). Đây là CI từ xa, không phải "đã chạy test local".

Xác định `self_review` (PR của chính người chạy skill):

```bash
gh auth status --hostname <host> --json hosts --jq '.hosts[][].login'
```

`self_review` = `author.login` của PR, không phân biệt hoa thường, nằm trong tập login đó hợp với `self_logins` của config. Một người có thể đăng nhập nhiều tài khoản gh; `gh api user` chỉ thấy tài khoản active nên không đủ. `self_review` chỉ đổi cách viết comment ([templates/pr-comment.md](templates/pr-comment.md)), không đổi cách chấm hay cổng. Khác với nó, parent là tác giả của diff (viết hoặc commit trong phiên này) đổi cách chấm: xem mục "Parent là tác giả" trong [executors.md](executors.md).

So sánh head với base bằng API đọc, không fetch:

```bash
gh api repos/<slug>/compare/<baseRefName>...<headRefOid> --jq '{status,ahead_by,behind_by}'
```

Ghi nếu head chậm hơn base. Không cập nhật nhánh.

`review` dừng ở đây về git. Không tạo `pr-<n>-review`.

`fix` / `full` / `test` mới được tạo nhánh local, và chỉ sau khi `git status --porcelain` rỗng. Không rỗng → dừng, hỏi, không stash.

Trước fetch, kiểm tra ref `pr-<n>-review`. Đã tồn tại mà người dùng không bảo ghi đè → dừng và hỏi. Không reset nhánh review cũ.

Chọn remote có URL trỏ đúng `<slug>` (`git remote -v`). Không có remote nào khớp → dừng và hỏi, không fetch từ `origin` đoán mò.

```bash
git fetch <remote> pull/<n>/head:pr-<n>-review
git rev-parse pr-<n>-review    # phải bằng headRefOid; khác → dừng
git checkout pr-<n>-review
```

`test` không commit. `sync` không dùng bước checkout này; xem mục 8.

## 2. Yêu cầu nghiệp vụ

Tìm issue từ body PR, tên nhánh, message commit, link bot. Tracker: config `issue_tracker`, không thì nhận từ URL (GitHub issue, Linear, Jira).

Lấy được: bảng yêu cầu ↔ diff (đạt / chưa / ngoài scope), mỗi dòng trỏ file hoặc "không có trong diff".

Luôn ghi **nguồn yêu cầu**: `issue`, `acceptance trong mô tả PR`, hoặc `chỉ mô tả PR`. Nguồn không đổi trọng số của hạng Yêu cầu; nó cho người đọc biết hạng đó được chấm trên nền nào. Danh sách yêu cầu đánh số cùng nguồn được đưa vào dòng `Requirements` của prompt vòng 1, để hai auditor chấm trên cùng một nền thay vì mỗi bên tự hiểu yêu cầu.

Không lấy được issue (chưa auth, không quyền, không có link): nói rõ, chấm theo mô tả PR, nguồn `chỉ mô tả PR`. Không bịa acceptance criteria.

Không có yêu cầu nào dùng được (không issue, và mô tả PR không nói PR phải làm gì): báo cáo là **tạm thời**. Tiêu đề PR một mình không là yêu cầu dùng được: nó nói PR đổi gì, không nói thế nào là xong. Hạng Yêu cầu ghi "chưa đủ cơ sở đánh giá acceptance", không chấm 0 hay 10. Điểm tổng tạm thời tính trên bốn hạng còn lại, chia lại theo tỉ lệ trọng số của chúng, và ghi công khai cách tính cạnh điểm. Cổng merge không đổi vì quy tắc này. Khi có yêu cầu, chấm lại hạng Yêu cầu và bỏ nhãn tạm thời.

## 3. Review và audit chéo

Parent đọc toàn bộ diff song song với hai auditor. Không giao diff rồi bỏ qua.

Hai auditor là hai model khác họ (khác model id, không chỉ khác mức effort). Chúng audit lẫn nhau về cách tìm và cách kiểm chứng, không chỉ về kết luận.

Mặc định: luồng chính là auditor A, cộng **một** auditor phụ khác họ (Codex CLI headless). Parent ghi log của mình trước khi đọc log phụ. Hai auditor riêng (omp/orca) khi `audit.mode: two`, khi người dùng yêu cầu, hoặc bắt buộc khi parent là tác giả. Chi tiết: [executors.md](executors.md).

Một model, hoặc hai lần cùng model: không phải audit chéo. Không chấm như thể đã có hai model. Hỏi một lần model thứ hai, hoặc dừng phần điểm dual-audit và nói rõ.

Finding của auditor chỉ vào điểm sau khi parent đọc lại đúng dòng đã trích, hoặc chạy lại lệnh đọc đã trích. Đồng ý của cả hai không thay bước đó.

## 4. Kiểm chứng thêm — parent, read-only khi đang `review`

Với mỗi finding còn sống:

- Đọc caller, route, reducer, test quanh dòng đó, từ head SHA của PR (snapshot `$work/head<n>`, `gh api repos/<slug>/contents/<path>?ref=<headRefOid>`, hoặc `git show <sha>:<path>` nếu object đã có local). Grep working tree chỉ là bằng chứng nếu HEAD local đúng là head của PR. Nếu không, nói rõ và không dùng grep đó để kết tội PR.
- Cùng mẫu ở chỗ khác trong đúng revision của PR.
- Mẫu repo tự cảnh báo: grep comment và tài liệu trong file bị sửa (và tài liệu đóng góp) tìm lời cảnh báo về chính cấu trúc mà diff dùng (vd. comment "grep without -q … pipefail" trong khi diff thêm `| grep -q` dưới `pipefail`). Diff dùng đúng mẫu repo đã cảnh báo → finding, kể cả khi hai auditor im. Parent là tác giả (không được thêm finding nguồn `parent`): không đưa vào context vòng 1 (vòng 1 vẫn mù); chạy grep này trước khi gửi prompt vòng 2, rồi gửi cho cả hai auditor một candidate `P1…` cùng schema finding, kèm `file:line` của lời cảnh báo và của chỗ diff dùng mẫu đó, qua khối "Parent candidates" của `prompt-r2.md`. Thấy muộn hơn trên cùng head: gửi lại `prompt-r2.md` cho cùng phiên, phần log để "none", chỉ có khối candidate. Phần mới sau commit mới: khối candidate của `prompt-followup.md`. Candidate vào điểm khi ít nhất một auditor `accept` và không auditor nào `reject` với lý do parent tái hiện được; cả hai phải ra verdict, không được im.
- Hồi quy so với base: dòng base mất khi giải conflict, hoặc hành vi base bị đổi ngoài yêu cầu.
- Commit không liên quan lẫn trong PR.
- Secret, file env bị commit.
- Convention commit của repo (`commit_convention_doc` nếu config có, không thì tài liệu đóng góp). Attribution AI trong commit hay mô tả PR chỉ là finding khi rule của repo cấm rõ; `forbid_ai_attribution` chỉ áp cho commit và comment do skill tạo, không dùng để chấm PR của người khác.
- Test có lệnh chạy được không. `review` không chạy lệnh đó.

Tách "do PR gây ra" và "có từ trước". Chỉ trừ điểm phần do PR gây ra. Phần có từ trước ghi riêng, không trừ.

Finding loại: một dòng lý do (sai, có từ trước, thiếu ngữ cảnh, lệnh không tái hiện được).

## 5. Kiểm tra thật

Chỉ `test` / `fix` / `full`.

Chạy test của phần diff, typecheck lọc theo file đổi, lint chỉ xét dòng mới. Lệnh lấy từ mục 0. Không rõ → ghi "chưa chạy được", không bịa output. Output đầy đủ ghi vào `$work/test-<tên>.log`, báo cáo trích từ log; không cắt bằng `tail` ngay trên lệnh chạy. Fail rồi chạy lại pass → ghi "nghi flaky" kèm đường dẫn log, không ghi "xanh".

Lệnh hẹp suy từ lệnh CI hoặc lệnh trong mục 0: giữ đúng runner, cwd và cờ discovery (vd. `python3 -m unittest discover -s tests`), chỉ thu hẹp bằng pattern, file hoặc bộ lọc tên test mà runner đó hỗ trợ (`-p <file>`, `-k <tên>`). Không tự đổi sang cách gọi khác (vd. `python3 -m unittest tests.<module>` khi CI dùng `discover`). Lỗi import, "0 test chạy" hoặc không tìm thấy test là lệnh sai, không phải test fail: sửa lệnh rồi mới kết luận.

Lỗi đã có trên base là baseline. Lỗi mới do PR mới trừ điểm. Không viết "đã test" nếu lệnh chưa chạy và chưa có output.

`review`: không chạy test, lint, hay typecheck nếu lệnh có thể ghi cache, build, hoặc lockfile. Trạng thái CI lấy từ `scripts/ci_check.py` (chỉ đọc, chạy được trong `review`) và ghi là CI, không ghi là test local.

## 6. Chấm

Rubric mặc định, mỗi hạng 0–10, rồi nhân trọng số:

| Hạng | Trọng số |
|---|---:|
| Đúng đắn / bảo mật / blocker | 35% |
| Yêu cầu / acceptance | 25% |
| Chất lượng và kiến trúc | 15% |
| Test và kiểm chứng | 15% |
| Phạm vi và bảo trì | 10% |

Repo có rubric riêng thì dùng rubric đó; không có thì config `rubric` (nếu có) thay trọng số mặc định. Làm tròn 0.5 sau khi cộng. Trần điểm trong [gates.md](gates.md) áp sau khi làm tròn; trần thắng nếu làm tròn vượt trần. Đối chiếu điểm với khung điểm trong [gates.md](gates.md).

Cách chấm gộp hai phần: cách ngành quyết định merge, và rubric có trọng số của skill.

- **Gate quyết định trước, như ngành làm** (GitHub branch protection, SonarQube quality gate, CodeRabbit approval limit): blocker, important do PR gây ra, CI failed hoặc không đọc được, test bắt buộc fail thì không merge, dù điểm cao. Chi tiết và trần điểm ở [gates.md](gates.md).
- **Điểm có trọng số tóm tắt phần còn lại.** Các nguồn công khai đã đối chiếu (Google engineering practices, ISO/IEC 25010, PR-Agent, Qodo, CodeRabbit, SonarQube, các benchmark review) thống nhất về nội dung cần xem nhưng không công bố tỷ lệ chung, nên 35/25/15/15/10 là chính sách của skill. Điểm vẫn là một điều kiện của cổng (ngưỡng), nhưng không bù được gate.
- Một bộ trọng số cho mọi PR, kể cả PR chỉ đổi docs hoặc chỉ đổi test. Repo muốn tỷ lệ khác thì ghi đè qua `rubric`. Chỉ đổi bộ mặc định khi có PR thật bị chấm sai vì trọng số, không phải vì bỏ sót finding, thiếu context hay chấm severity không đều.

Nội dung cần xem theo danh sách của Google ("What to look for in a code review"), gắn vào hạng hiện có. Mỗi finding có đúng một hạng chính, để không trừ hai lần:

| Hạng | Google: nội dung cần xem | Thêm của skill |
|---|---|---|
| Đúng đắn / bảo mật | Functionality: hành vi đúng ý tác giả và có lợi cho người dùng, edge case, concurrency | Bảo mật, an toàn dữ liệu, hồi quy so với base, performance vượt ngưỡng chấp nhận được |
| Yêu cầu | Ý định của thay đổi | Đối chiếu từng yêu cầu với diff, theo nguồn đã ghi |
| Chất lượng và kiến trúc | Design, complexity, naming, comments, style | Performance chưa vi phạm ngưỡng |
| Test và kiểm chứng | Tests: có, đúng, hữu ích, sẽ fail khi code hỏng | Kiểm chứng đã thật sự chạy; với docs là link, lệnh, ví dụ chạy được |
| Phạm vi và bảo trì | Documentation đi kèm thay đổi; không over-engineer; consistency | Thay đổi ngoài yêu cầu, chi phí đổi về sau |

Mức độ (blocker / important / nit) là trục riêng, không phải một hạng. Mức độ xét cả tác động lẫn khả năng xảy ra: mỗi finding ghi `likelihood` (`likely` / `possible` / `unlikely`) và `trigger` (đường đi thực tế làm lỗi xảy ra). Blocker và important cần một trigger có thể gặp khi dùng bình thường; finding `unlikely` tối đa là nit (không được là blocker hay important), trừ rủi ro bảo mật hoặc mất dữ liệu, khi đó ghi lý do trong impact. Parent hạ mức khi trigger không thực tế, và ghi lý do cạnh finding.

Không trừ hai lần cho cùng một finding.

## 7. Quyết định

Áp [gates.md](gates.md).

- `review`: in báo cáo trong chat. Không đăng, không sửa.
- Trước mọi commit (`fix`, `full`, `sync`): chỉ stage đúng file đã sửa, không `git add -A`; `git diff --cached --check` sạch (lệnh này bắt cả dấu conflict còn sót). Không đạt → dừng, không commit. Commit message, body, comment luôn qua file (`-F`, `--body-file`).
- Trước mọi commit hoặc push (`fix`, `full`, `sync`): in `git config user.email` của repo và tài khoản `gh api user` sẽ dùng. Config `commit_email` có giá trị mà email khác → dừng. Config `gh_user` có giá trị mà login khác → dừng. Báo nguyên nhân trước, kèm lệnh người dùng tự chạy để sửa; không tự sửa git config hay đổi tài khoản gh.
- Conflict CHANGELOG: giữ cả hai mục, mục của PR merge trước ở trên, không dòng trống trong list, không sửa dòng của người khác.
- `fix`: sửa nhỏ nhất đúng finding đã kiểm chứng. Không refactor kèm. Test cho hành vi vừa sửa khi có lệnh test và viết test là khả thi. Chấm lại một lần. Còn kẹt cổng → dừng, hỏi.
- `fix` trên PR dưới của chồng PR: sau khi commit, liệt kê PR mở có `baseRefName` là head branch của PR này (`gh pr list --repo <slug> --base <headRefName> --state open`). Có → hỏi một lần có đưa bản sửa lên không. Có: merge nhánh dưới vào nhánh trên, giải conflict; nếu code ở nhánh trên đã viết lại chỗ đó thì viết lại bản sửa cho khớp, không lấy nguyên hunk; chạy lại test phần đó trên nhánh trên; commit local; push chỉ khi chat cho phép.
- `full`: như `fix`, rồi comment và merge chỉ khi cổng merge trong [gates.md](gates.md) mở và chat này đã gọi `full` cho PR này.
- `test`: báo lệnh, exit code, lỗi mới so với baseline. Không sửa để cho test xanh trừ khi mode là `fix` hoặc `full`.
- `sync`: mục 8.

## 8. Comment, merge, release, sync

Ngay trước comment hoặc merge: đọc lại `headRefOid` và chạy lại lệnh `<skill_dir>/scripts/ci_check.py` ở mục 1 với SHA đã review. Exit `3` `head_moved` → review lại phần mới, không đăng điểm cũ, không merge. Exit `3` `not_open` → dừng, báo trạng thái PR, không review lại. Exit `1` hoặc `4` → không merge.

Comment: điền [templates/pr-comment.md](templates/pr-comment.md) theo `language` và `voice`; `self_review` thì theo mục "PR của chính mình" trong template. Không khen thừa. Không câu nào vượt quá bằng chứng ở mục 3–5. Đăng bằng `gh pr comment <n> --repo <slug> --body-file <file>` chỉ khi mode và chat cho phép. Body để ở file tạm ngoài repo.

PR nối nhau, repo squash merge: merge PR dưới trước, rồi `gh pr edit <trên> --base <base gốc>`. Thường sẽ conflict vì commit squash lặp lại nội dung PR dưới.

- Mặc định, không force-push: `git diff <head đã review của PR dưới> <commit squash>` phải rỗng. Rỗng → `git merge <remote>/<base gốc>` vào nhánh trên, giải mọi conflict bằng `git checkout <head đã review của PR trên> -- .`, rồi `git diff <head đã review của PR trên> HEAD` phải rỗng. Push thường. Head mới có cây giống hệt bản đã chấm, nên chỉ cần chờ CI rồi merge với `--match-head-commit <head mới>`.
- Diff đầu không rỗng (base gốc có thêm commit khác), hoặc repo cấm merge commit trong nhánh: giải conflict tay, chạy lại test, review phần đổi. Nếu phải `git rebase --onto <base gốc> <head cũ của PR dưới> <nhánh trên>` thì push là force-push: cần một câu riêng trong chat.

Trước mọi push hoặc merge: đọc `on:` trong `.github/workflows/*.yml` của nhánh đích, liệt kê workflow sẽ chạy cho event và branch đó (push lên nhánh PR, merge vào base). Nêu riêng workflow có tag, release, deploy hoặc publish; không có thì ghi "không tạo release hay deploy". Không thấy được rule cấp org hay required workflow ngoài repo: ghi giới hạn đó.

Merge: `gh pr merge <n> --repo <slug> --match-head-commit <SHA đã review>` theo `merge.method` trong config. Config không nói: đọc method repo cho phép (`gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed`). Chỉ một method → dùng nó. Nhiều method: xem 10 commit first-parent gần nhất của base (`git log --first-parent -10 --format='%P %s' <remote>/<base>`): đa số một parent và subject kết thúc bằng `(#<số>)` → squash; đa số hai parent → merge commit; lẫn lộn → hỏi một lần. In lý do suy luận trước khi merge. Không `--delete-branch` trừ khi được yêu cầu.

Release, chỉ khi chat yêu cầu release:

- Squash nhiều PR vào một nhánh release: mỗi PR một commit, message theo convention repo, có số PR.
- Đọc lại head PR ngay trước squash. Có commit mới sau lần review → review lại phần mới, không squash mù.
- Note tiếng Việt (hoặc `language`) theo nhóm: Tính năng / Sửa lỗi / Lưu ý khi deploy (phụ thuộc backend, worker, biến môi trường, dependency bị gỡ).
- Tag trỏ đúng đầu nhánh release. Nhánh đổi sau đó → cập nhật cả note lẫn tag, và nói đã làm vậy.
- PR gốc còn mở có thể trùng: liệt kê và hỏi trước khi đóng.

Sync, chỉ khi có `--target` và chat gọi `sync`:

- Không giả định tên nhánh đích.
- `git status --porcelain` rỗng. Không rỗng → dừng, hỏi, không stash.
- Commit chưa có local → `git fetch <remote> <baseRefName>` từ remote khớp `<slug>`.
- Xác định commit cần đưa (chỉ ghi SHA, chưa cherry-pick): `gh pr view <n> --repo <slug> --json mergeCommit,commits,state`. `state` phải là `MERGED`.
  - `mergeCommit` có hai parent (`git rev-list --parents -n 1 <mergeCommit>`): merge commit → `<mergeCommit>`, cherry-pick với `-m 1`.
  - Một parent, squash: đúng `<mergeCommit>`.
  - Một parent, rebase: `len(commits)` commit cuối của base, tính tới `mergeCommit` (`git rev-list --reverse -n <len> <mergeCommit>`).
  - Không phân biệt được squash với rebase → hỏi một lần.
- `git switch <target>` rồi `git rev-parse --abbrev-ref HEAD` phải là `<target>`.
- Cherry-pick một lần, theo thứ tự: `git cherry-pick -x <sha>…`, thêm `-m 1` nếu là merge commit. Conflict → `git cherry-pick --abort`, dừng, báo. Không force-push, không tự giải bằng cách bỏ code base.
- Push nhánh đích chỉ khi chat yêu cầu push.
