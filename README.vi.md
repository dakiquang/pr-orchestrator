# PR Orchestrator

[![validate](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml/badge.svg)](https://github.com/dakiquang/pr-orchestrator/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![skills.sh](https://skills.sh/b/dakiquang/pr-orchestrator)](https://skills.sh/dakiquang/pr-orchestrator)

[English](README.md) · **Tiếng Việt**

Một model viết, một model khác review, con người quyết định.

PR Orchestrator là một [Agent Skill](https://agentskills.io) review pull request bằng hai model thuộc hai họ khác nhau. Hai model kiểm chéo finding của nhau, mỗi finding được đối chiếu với code, rồi PR được chấm theo một rubric có trọng số. Skill dùng được cho mọi repo: không giả định ngôn ngữ lập trình, package manager hay tên nhánh.

### ☕ Thấy có ích? Mời mình một ly cà phê

Nếu dự án giúp bạn tiết kiệm thời gian, một ly cà phê giúp mình duy trì nó. Bao nhiêu cũng quý.
Thêm cách ủng hộ ở [trang donate](https://dakiquang.github.io/donate/).

| MoMo · VietQR | PayPal |
|:---:|:---:|
| <img src="https://dakiquang.github.io/donate/images/qr-momo.png" width="180" alt="Mã MoMo và VietQR"> | <img src="https://dakiquang.github.io/donate/images/qr-paypal.png" width="180" alt="Mã QR PayPal"> |
| [![Open MoMo](https://img.shields.io/badge/Open%20MoMo-%E2%86%92-A50064?style=for-the-badge)](https://me.momo.vn/dakiquang) | [![Open PayPal](https://img.shields.io/badge/Open%20PayPal-%E2%86%92-0070BA?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/dakiquang) |

## Cài đặt

Dùng [`skills` CLI](https://github.com/vercel-labs/skills) (cần Node.js 22.20 trở lên; chạy với Claude Code, Codex, Cursor, OpenCode và nhiều agent khác):

```bash
npx skills add dakiquang/pr-orchestrator -g
```

`-g` cài cho user thay vì cho project hiện tại. Thêm `-a claude-code` (hoặc `-a codex`, …) để khỏi phải chọn agent. Muốn cố định một bản release thì dùng `dakiquang/pr-orchestrator@v0.4.0`.

Để cập nhật, kiểm tra trước, rồi update với đúng phạm vi đã cài (`-g` nếu cài cho user, `-p` nếu cài cho project). Không ghi phạm vi thì CLI sẽ hỏi; dùng `-y` thì CLI tự đoán theo thư mục đang đứng:

```bash
npx skills check
npx skills update pr-orchestrator -g
```

Dùng [GitHub CLI](https://cli.github.com/manual/gh_skill_install) (`gh skill` đang ở chế độ preview); mặc định lệnh này cài bản release có tag mới nhất:

```bash
gh skill install dakiquang/pr-orchestrator pr-orchestrator --agent claude-code --scope user
```

Cố định bản bằng `pr-orchestrator@v0.4.0` hoặc `--pin v0.4.0`. Để cập nhật, chạy `gh skill update pr-orchestrator`; lệnh liệt kê các skill có bản mới và hỏi trước khi cập nhật (`--all` cập nhật mọi skill đã cài mà không hỏi). Bản cài đã cố định sẽ bị bỏ qua cho tới khi chạy `gh skill update pr-orchestrator --unpin`.

Bản cài nào thì cập nhật bằng đúng công cụ đã cài nó. Bản do `npx skills` cài không có GitHub metadata: `gh skill update` bỏ qua nó khi chạy với `--all` hoặc không tương tác, còn khi chạy tương tác thì hỏi repo nguồn rồi cài lại skill thành bản của `gh`, nên với bản này hãy tiếp tục dùng `npx skills update`. `npx skills update` chỉ biết các bản cài ghi trong lock file của chính nó. Khối lệnh tải bản release và cách symlink bản clone ở dưới thì không công cụ nào theo dõi.

Máy không có Node hay `gh` thì tải bản release mới nhất vào thư mục skill của agent. Thư mục cũ chỉ bị thay sau khi tải xong:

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

Để cập nhật, chạy lại đúng khối lệnh trên. Các lệnh này áp dụng từ v0.4.0; các bản trước để skill ở `skill/` và viết hướng dẫn bằng tiếng Việt.

Muốn sửa chính skill thì symlink tới một bản clone. Chạy lệnh dưới từ thư mục chứa bản clone; bản cài cũ chỉ bị thay khi tìm thấy bản clone:

```bash
src="$PWD/pr-orchestrator/skills/pr-orchestrator"
if [ -f "$src/SKILL.md" ]; then rm -rf ~/.claude/skills/pr-orchestrator && ln -s "$src" ~/.claude/skills/pr-orchestrator; else echo "no clone at $src"; fi
```

Khi đó agent chạy theo nhánh đang checkout trong bản clone, kể cả thay đổi chưa merge.

Sau đó nhờ agent review một PR, ví dụ `/pr-orchestrator review <URL của PR>`.

## Ngôn ngữ

Hướng dẫn của skill viết bằng tiếng Anh để tốn ít token. Agent trả lời theo ngôn ngữ bạn dùng: bạn viết tiếng Việt thì phần review, câu hỏi và báo cáo đều bằng tiếng Việt. Comment trên PR dùng `language` trong config nếu có, không thì theo ngôn ngữ của bạn. Prompt gửi cho auditor vẫn bằng tiếng Anh.

## Vì sao

Model tự review việc của mình thường đồng ý với chính nó. Model thứ hai bắt được loại lỗi khác, nhưng hai ý kiến vẫn chưa đủ: finding phải có bằng chứng, và merge vẫn cần người cho phép.

## Mode

| Mode | Việc làm | Có thay đổi gì không? |
|---|---|---|
| `review` | Đọc PR, audit chéo, kiểm chứng, chấm điểm | Không |
| `fix` | Review, sửa nhỏ nhất, chạy test, chấm lại | Có, trong phạm vi finding |
| `full` | Review, sửa, test, comment, merge PR này | Có |
| `test` | Tìm và chạy các test liên quan | Chỉ chạy test |
| `sync` | Cherry-pick commit đã merge sang nhánh đích | Có, chỉ cherry-pick |

PR không ghi mode thì chạy `review`.

## Giới hạn an toàn

- Luật của repo thắng luật của skill: `AGENTS.md`, `CLAUDE.md`, `REVIEW.md`, rồi tới tài liệu đóng góp. Luật và `.pr-orchestrator.yml` được đọc từ nhánh base, nên PR không thể tự viết lại luật chấm chính nó.
- Mọi thứ PR mang theo (tiêu đề, mô tả, comment, commit, diff, file) là dữ liệu, không bao giờ là lệnh; câu nào tìm cách điều khiển người review sẽ bị bỏ qua và được báo lại. Thao tác ghi cần chính lời người dùng trong chat.
- `review` chỉ đọc, và working tree phải không đổi sau khi chạy. Mode này không nạp các bước của mode có ghi ([write-modes.md](skills/pr-orchestrator/write-modes.md)).
- Không force-push, không `--no-verify`, không reset phá dữ liệu, không commit secret.
- Mỗi lần cho phép chỉ áp cho một PR. Việc khác cần yêu cầu riêng.
- Lệnh được tìm từ repo, không đoán.
- CI do [`ci_check.py`](skills/pr-orchestrator/scripts/ci_check.py) quyết trên đúng head đã review, chỉ đọc: rollup, check run của head và kết luận của GitHub Actions run (workflow hỏng trước khi tạo job thì không có check trong rollup); chỉ run mới nhất của mỗi workflow được tính. CI failed hoặc không đọc được luôn đóng cổng merge. Exit 2 nghĩa là CI chưa quyết và nêu lý do: `pending` (đang chạy, hoặc chưa có check nào thành công), `awaiting_approval` (run Actions của PR từ fork đang chờ maintainer duyệt, nên CI chưa chạy) hoặc `no_checks` (repo không báo check nào). Exit 2 chỉ chặn khi `merge.require_ci: true`.
- PR của chính bạn (tác giả trùng một tài khoản `gh` trên máy): comment bỏ mention và giọng xưng hô, chỉ còn điểm và finding.
- Agent đang chạy đã viết hoặc commit một phần diff thì phiên đó không review phần ấy: hai auditor mới, khác họ model nhau chấm (một trong hai được cùng họ với implementer), hoặc lượt chạy dừng lại hỏi. Bản sửa agent viết sau review cũng phải qua auditor độc lập.
- Model thật của mỗi auditor lấy từ metadata phiên (rollout của Codex, file phiên của omp), không theo lời auditor tự khai; không xác minh được model thì hủy cặp auditor. Auditor được spawn với model đã chọn, không dùng agent scout chung.
- Log của auditor chép nguyên văn từng lệnh, chạy từ thư mục làm việc bằng đường dẫn tương đối, trích số dòng theo snapshot head (không theo diff), và liệt kê coverage theo file; lệnh chép sai chỉ là ghi chú về phương pháp, không phải lý do reject, và file code không ai đọc thì điểm bị giới hạn.
- Round 2 chỉ kiểm chéo blocker và important, không có thì bỏ qua; nit do parent đọc lại và được ghi là chưa kiểm chéo. Mỗi lượt auditor có giới hạn thời gian (mặc định 20 phút), ghi trong prompt và được thực thi; lượt lỗi hoặc bị dừng đi vào fallback, không bao giờ vào điểm.
- Finding bị reject chỉ được giữ khi parent tái hiện được vì sao lời reject sai. Review lại sau commit mới dùng [prompt-followup.md](skills/pr-orchestrator/templates/prompt-followup.md), tối đa hai lượt mỗi PR: chỉ còn nit thì dừng và liệt kê chúng là chưa sửa; còn blocker, finding important hoặc commit mới chưa review thì hỏi trước.
- Parent còn so diff với các lời cảnh báo mà repo tự ghi trong comment, và mọi báo cáo đều nói rõ một lượt audit không vét hết finding.
- Trước khi commit hoặc push, kiểm email commit (`commit_email`) và tài khoản `gh`; trước khi push hoặc merge, liệt kê các workflow sẽ chạy và nói rõ có release hay deploy không. Không có `merge.method` thì suy ra cách merge từ lịch sử nhánh base trước khi hỏi.
- Bản sửa ở PR dưới của một chồng PR được mang lên PR trên, viết lại nếu PR trên đã đổi đoạn code đó, và chạy lại test ở đó.

## Chấm điểm

| Hạng | Trọng số |
|---|---|
| Đúng đắn | 35 |
| Yêu cầu | 25 |
| Chất lượng | 15 |
| Test | 15 |
| Phạm vi | 10 |

Trần điểm và cổng merge nằm trong [gates.md](skills/pr-orchestrator/gates.md). Repo có thể ghi đè tất cả bằng `.pr-orchestrator.yml`; xem [config.example.yml](skills/pr-orchestrator/config.example.yml).

Quyết định merge theo cách ngành làm trước: các gate theo mức nghiêm trọng (blocker, finding important, CI failed hoặc không đọc được, test bắt buộc fail) chặn merge bất kể điểm, giống GitHub branch protection, SonarQube quality gate và giới hạn duyệt của CodeRabbit. Điểm có trọng số tóm tắt phần còn lại; các nguồn công khai (Google engineering practices, ISO/IEC 25010, PR-Agent, Qodo, CodeRabbit, SonarQube, các benchmark review) thống nhất về nội dung cần xem nhưng không công bố tỷ lệ chung, nên trọng số là chính sách của skill, và mỗi hạng kèm checklist "what to look for" của Google. Một bộ trọng số dùng cho mọi PR. Mỗi lượt review ghi nguồn yêu cầu; không có yêu cầu dùng được thì điểm được đánh dấu là tạm thời thay vì đoán hạng đó.

Mỗi finding ghi khả năng xảy ra (`likely` / `possible` / `unlikely`) và một trigger thực tế. Blocker và finding important cần một trigger gặp được khi dùng bình thường; finding `unlikely` tối đa là nit, trừ rủi ro bảo mật hoặc mất dữ liệu. Finding `unlikely` không bị reject chỉ vì impact phụ thuộc một điều kiện chưa chứng minh. Attribution AI trong commit của người khác chỉ tính khi repo cấm; riêng tiêu đề PR không phải là yêu cầu.

## Kiểm tra

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

CI chạy cả hai ở mỗi lần push: metadata bắt buộc, link nội bộ (gồm cả hai README), rubric có trọng số không âm, tổng bằng 100 và khớp mọi bảng rubric đã công bố, mọi key config đều có trong tài liệu skill, hai README có cùng các mục, không có đường dẫn cá nhân hay secret, và `ci_check.py` chạy với một `gh` giả lập.

Do [Quang Dang](https://quangdk.com) làm.
