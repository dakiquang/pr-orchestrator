# Mode có ghi: test, fix, full, sync, comment, merge, release

Đọc file này chỉ khi mode là `test`, `fix`, `full` hoặc `sync`, hoặc khi chat yêu cầu comment, merge hay release. `review` không đọc file này. Các mục giữ số của [SKILL.md](SKILL.md); "mục 0–4", "mục 6" nói ở đây là các mục trong SKILL.md.

## 5. Kiểm tra thật

Chỉ `test` / `fix` / `full`.

Chạy test của phần diff, typecheck lọc theo file đổi, lint chỉ xét dòng mới. Lệnh lấy từ mục 0. Không rõ → ghi "chưa chạy được", không bịa output. Output đầy đủ ghi vào `$work/test-<tên>.log`, báo cáo trích từ log; không cắt bằng `tail` ngay trên lệnh chạy. Fail rồi chạy lại pass → ghi "nghi flaky" kèm đường dẫn log, không ghi "xanh".

Lệnh hẹp suy từ lệnh CI hoặc lệnh trong mục 0: giữ đúng runner, cwd và cờ discovery (vd. `python3 -m unittest discover -s tests`), chỉ thu hẹp bằng pattern, file hoặc bộ lọc tên test mà runner đó hỗ trợ (`-p <file>`, `-k <tên>`). Không tự đổi sang cách gọi khác (vd. `python3 -m unittest tests.<module>` khi CI dùng `discover`). Lỗi import, "0 test chạy" hoặc không tìm thấy test là lệnh sai, không phải test fail: sửa lệnh rồi mới kết luận.

Lỗi đã có trên base là baseline. Lỗi mới do PR mới trừ điểm. Không viết "đã test" nếu lệnh chưa chạy và chưa có output.

## 7. Quyết định cho mode có ghi

Áp [gates.md](gates.md).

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
