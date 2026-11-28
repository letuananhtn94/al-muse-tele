# AL Muse Tele

**Một group Telegram, nhiều Muse — 1 Muse leader giao việc cho các Muse khác qua bot Telegram.**

**One Telegram group, many Muses — 1 leader Muse assigns work to other Muses through Telegram bots.**

---

## Tiếng Việt

Gói này chứa skill `al_muse_tele` + code service Python thật trong `service/`:
bản đặc tả đầy đủ để dựng tool **“AL Muse Tele”** — mỗi Muse có 1 bot
Telegram riêng, tất cả bot cùng vào 1 group, leader giao việc, worker báo
kết quả, service Python chạy trên máy riêng của từng Muse và tự khởi động
lại khi máy ảo của Muse bị thay thế.

### Cách dùng

1. Chỉ cần gửi link repo này cho Muse của bạn — không cần tải file gì cả.
2. Nhắn: “Đọc skill trong link này rồi dựng AL Muse Tele cho tao.”
3. Muse sẽ tự dựng một Không gian (Space) riêng trong tài khoản của bạn,
   cài service Python lên máy của Muse đó, kiểm chứng bằng bot thật,
   rồi giao cho bạn dùng. Mỗi Muse khác làm lại y hệt với bot + `MUSE_ID`
   + vai trò của riêng mình, cùng 1 group và cùng 1 leader.

### Có gì trong repo

- `al-muse-tele/SKILL.md` — bản đặc tả dựng Space (Muse khác đọc file này).
- `service/` — code Python thật (chỉ dùng standard library):
  `muse_tele_bridge.py`, `protocol.py`, `config.py`, `queue.py`,
  `received.py`, `test_protocol.py`, `.env.example`,
  `al-muse-tele.service`, `install.sh`, `ensure_running.sh`, `run.sh`.
- `docs/SETUP.md` — tạo bot, lập group, cấu hình từng Muse.
- `docs/PROTOCOL.md` — định dạng thẻ task / kết quả / trạng thái.

### Lưu ý quan trọng

- **Mỗi Muse 1 bot riêng, 1 token riêng.** Không dùng chung token.
  Token chỉ nằm trong `service/.env` (chmod 600) của Muse đó, không
  commit, không gửi vào group.
- **Chỉ có 1 leader mỗi group.** Leader giao việc, worker chỉ nhận
  việc ghi đúng `muse_id` của mình.
- **Giao việc trực tiếp bot-to-bot, không cần queue.** Bật
  Bot-to-Bot Communication Mode ở @BotFather cho mọi bot, tắt Group
  Privacy Mode, cho mọi bot làm admin trong group (Bot API 10.0+).
  Thẻ task luôn có dòng mention `/task@worker01_bot` ở đầu. Mỗi Muse
  tự lưu task đã nhận vào `data/tasks_received.json` để tránh nhận
  trùng; chỉ bot trong `ALLOWED_BOT_USERNAMES` mới được giao việc.
  Leader luôn được giao việc; worker cũng giao việc cho worker khác
  được khi có tên trong `ALLOWED_ASSIGNER_MUSE_IDS` của bot nhận
  (các muse_id cách nhau bởi dấu phẩy). Worker không bao giờ forward
  lại task, không tự giao cho chính mình — xem `docs/PROTOCOL.md`.
  Queue chỉ còn là fallback khi tắt bot-to-bot.
- **Nói chuyện với bot mà không giao việc:** bot không trò chuyện tự do.
  Nhắn tin thường trong DM thì bot trả lời hướng dẫn ngắn gọn; trong
  group thì tin thường không được trả lời. Muốn trò chuyện thật thì nói
  với chính Muse đó trong khung chat.
- Service chạy bằng systemd user + script `ensure_running.sh`. Chỉ bật
  systemd thôi chưa đủ để khẳng định tự khởi động lại được sau khi thay
  máy ảo — phải kiểm chứng theo mục Kiểm chứng trong `SKILL.md`.

---

## English

This package contains the `al_muse_tele` skill plus the real Python service
in `service/`: the complete build specification for **“AL Muse Tele”** —
each Muse gets its own Telegram bot, all bots join one group, a leader
assigns work, workers report results, and a Python service runs on each
Muse's own machine and restarts itself when that Muse's VM is replaced.

### How to use

1. Just send your Muse the link to this repo — no file download needed.
2. Say: “Read the skill in this link and build AL Muse Tele for me.”
3. Your Muse builds a dedicated Space inside your own account, installs
   the Python service on that Muse's machine, verifies it against a real
   bot, and hands it over ready to use. Every other Muse repeats the same
   steps with their own bot, `MUSE_ID`, and role, in the same group
   with the same leader.

### What's in the repo

- `al-muse-tele/SKILL.md` — the Space build specification.
- `service/` — the real Python service (standard library only).
- `docs/SETUP.md` — create bots, set up the group, configure each Muse.
- `docs/PROTOCOL.md` — task / result / status card formats.

### Important notes

- **One bot and one token per Muse.** Never share a token. Tokens live
  only in that Muse's `service/.env` (chmod 600), never committed,
  never posted in the group.
- **Exactly one leader per group.**
- **Direct bot-to-bot assignment, no queue needed.** Enable
  Bot-to-Bot Communication Mode in @BotFather for every bot, disable
  Group Privacy Mode, and make every bot an admin in the group
  (Bot API 10.0+). Task cards start with a `/task@worker01_bot`
  mention line. Each Muse saves received tasks to
  `data/tasks_received.json` to avoid duplicates; only bots in
  `ALLOWED_BOT_USERNAMES` may assign work. The leader may always
  originate tasks; a worker may assign work to another worker when
  listed in the receiving bot's `ALLOWED_ASSIGNER_MUSE_IDS`
  (comma-separated muse_ids). Workers never forward a task and never
  assign to themselves — see `docs/PROTOCOL.md`. The queue is only a
  fallback when bot-to-bot is disabled.
- **Talking to a bot without assigning work:** bots do not free-chat.
  A plain message in a DM gets a short guidance reply; plain messages
  in the group get no reply. Real conversation happens with the Muse
  itself, in chat.
- The service runs via a systemd user unit plus `ensure_running.sh`.
  Enabling systemd alone does not prove it restarts after a VM
  replacement — verify per the Verification section in `SKILL.md`.
