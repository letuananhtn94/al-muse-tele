---
name: al_muse_tele
description: Dựng một Không gian (Space) tên "AL Muse Tele" trong Muse của chính người dùng — mỗi Muse có 1 bot Telegram riêng, tất cả bot cùng vào 1 group Telegram, 1 Muse leader giao việc cho các Muse worker qua bot, service Python (chỉ dùng standard library) chạy trên máy riêng của từng Muse và tự khởi động lại khi máy ảo bị thay thế. Dùng khi người dùng yêu cầu cài / dựng lại AL Muse Tele từ gói này. / Build a Space named "AL Muse Tele" in the user's own Muse — each Muse has its own Telegram bot, all bots join one Telegram group, 1 leader Muse assigns work to worker Muses through the bots, and a Python service (standard library only) runs on each Muse's own machine and restarts itself when its VM is replaced. Use when the user asks to install or rebuild AL Muse Tele from this package. (Full English specification at the end of this file.)
---

# AL Muse Tele — Nhiều Muse, một group Telegram

## Mục đích

Một group Telegram nối nhiều Muse với nhau. Mỗi Muse có **1 bot Telegram
riêng** (1 token riêng). Tất cả bot cùng vào **1 group**. Có đúng
**1 Muse leader** giao việc cho các Muse worker qua bot. Worker làm xong
báo kết quả về group để con người và leader đều thấy.

Service Python trong `service/` chạy trên **máy riêng của từng Muse**:
poll bot của chính nó, nhận việc, ghi việc vào hộp thư nội bộ để Muse
đó lấy ra làm, và đăng trạng thái / kết quả lên group. Service phải
**tự khởi động lại khi máy ảo của Muse bị thay thế**.

Tool này sống dưới dạng **một Không gian (Space) dạng fullstack** trong
Muse của người dùng (có backend và cơ sở dữ liệu riêng của Space), cộng
với service Python cài trên máy của Muse đó. Mỗi Muse cài gói này sẽ có
một bản Space riêng + một service riêng, với `MUSE_ID`, vai trò và bot
token của riêng mình, nhưng cùng 1 group và cùng 1 leader.

## Việc Muse nhận gói này phải làm

Khi người dùng gửi link repo này và yêu cầu cài/dựng AL Muse Tele:

1. Đọc hết repo: `README.md`, `docs/SETUP.md`, `docs/PROTOCOL.md` và
   code trong `service/`. Hiểu giao thức trước khi dựng.
2. Tạo một web artifact dạng **fullstack** mới:
   - Tên hiển thị, chính xác từng chữ: `AL Muse Tele`
   - Slug gợi ý: `al-muse-tele`
   - Khai báo khả năng đọc web công khai (public web read), không cần
     connector nào khác. Space không được yêu cầu token Telegram qua
     connector — token chỉ nhập trong Space và lưu trong kho của Space.
3. Cài service Python lên máy của Muse này theo `docs/SETUP.md` và
   `service/install.sh` (xem mục Service Python bên dưới).
4. Dựng đúng giao diện, chức năng và các luật cứng ở dưới.
5. Kiểm chứng thật bằng bot Telegram thật (xem mục Kiểm chứng) rồi mới giao.

## Giao diện (đúng nguyên văn)

- Tiêu đề lớn: **AL Muse Tele** trên một dòng.
- Dòng giới thiệu dưới tiêu đề, nguyên văn:
  `Một group Telegram, nhiều Muse — leader giao việc, worker báo kết quả.`
- Mục 1, tiêu đề: `Muse của tôi`
  - Hiện: `MUSE_ID`, vai trò (`leader` hoặc `worker`), tên bot
    (bot username, vd `worker01_bot`), group chat id.
  - Hiện và cho chỉnh: `BOT_TO_BOT_ENABLED` (bật/tắt giao tiếp bot-to-bot),
    `ALLOWED_BOT_USERNAMES` (danh sách bot được phép giao việc cho bot này,
    nhập theo username, cách nhau bởi dấu phẩy),
    `ALLOWED_ASSIGNER_MUSE_IDS` (danh sách muse_id được giao việc cho bot
    này, cách nhau bởi dấu phẩy; leader luôn được giao, không cần ghi).
  - Token bot **không bao giờ hiện lại đầy đủ** — chỉ hiện dạng đã che
    (vd `1234...ABCD`). Ô nhập token là ô mật khẩu.
  - Nút: `Kiểm tra bridge` (chạy `service/ensure_running.sh`, hiện trạng
    thái thật từ `data/health.json`: online / lỗi / không rõ, kèm thời
    gian kiểm tra lần cuối).
- Mục 2, tiêu đề: `Nhiệm vụ của tôi`
  - Trạng thái trống, nguyên văn: `Chưa có nhiệm vụ nào cho bạn.`
  - Mỗi nhiệm vụ gồm: id, tiêu đề, người giao, độ ưu tiên, hạn, trạng thái,
    và các nút `Báo đang làm`, `Báo xong`, `Báo lỗi`.
- Mục 3, tiêu đề: `Giao việc`
  - Form: chọn peer (từ danh sách peer), tiêu đề, nội dung, độ ưu tiên,
    hạn — và nút `Giao việc`. Cả leader và worker đều giao việc được:
    leader giao cho worker, worker giao cho worker khác.
  - Được chọn chính Muse này làm người nhận (vd leader giao cho
    leader01) — vì người giao là Le, người vận hành; chỉ bot tự giao
    cho chính mình mới bị chặn. Nếu peer chưa có bot username thì báo
    rõ và không cho giao, vì thiếu mention thì bot nhận có thể không
    nhận được thẻ.
  - Việc bot nhận có chấp nhận hay không là do `ALLOWED_ASSIGNER_MUSE_IDS`
    của bot nhận quyết định; Space vẫn ghi thẻ và báo rõ kết quả gửi.
- Mục 4, tiêu đề: `Nhật ký group`
  - Hiện các thẻ task / kết quả / trạng thái gần nhất đã gửi lên group,
    mới nhất lên đầu. Trạng thái trống: `Chưa có gì gửi lên group.`
- Dòng chân trang, nguyên văn:
  `Mỗi Muse 1 bot riêng · chỉ 1 leader mỗi group · service tự khởi động lại khi thay máy ảo.`
- Ngôn ngữ giao diện: mặc định tiếng Việt, và có **mục chọn ngôn ngữ ở
  dưới cùng trang** gồm hai lựa chọn `Tiếng Việt` và `English` — chọn
  English thì TOÀN BỘ dòng chữ trên giao diện hiển thị bản tiếng Anh
  tương ứng, và thông báo lỗi từ server cũng trả về đúng ngôn ngữ đã chọn.
  Lựa chọn ngôn ngữ được lưu lại cho lần mở sau.
- Tối ưu cho mobile, không tràn ngang.

## Service Python — dùng code trong repo, không viết lại giao thức

Code trong `service/` là bản tham chiếu và là bản phải cài. Space
**không được tự viết lại** `protocol.py` hay đổi định dạng thẻ tin nhắn:

- `service/muse_tele_bridge.py` — poll bot của chính nó, nhận việc,
  ghi inbox, đăng kết quả lên group. Chỉ dùng Python standard library,
  không có dependency ngoài (xem `service/requirements.txt`).
- `service/protocol.py` — định dạng và parse thẻ `[MUSE-TASK]`,
  `[MUSE-RESULT]`, `[MUSE-STATUS]`. Xem `docs/PROTOCOL.md`.
- `service/config.py` — đọc `service/.env`, kiểm tra `MUSE_ID`,
  `ROLE`, `BOT_TOKEN`, `BOT_USERNAME`, `GROUP_CHAT_ID`,
  `LEADER_MUSE_ID`, `BOT_TO_BOT_ENABLED`, `ALLOWED_BOT_USERNAMES`,
  `ALLOWED_ASSIGNER_MUSE_IDS`, `PEER_BOT_USERNAMES`,
  `MAX_TASKS_PER_MINUTE`.
- `service/received.py` — lưu task đã nhận vào
  `data/tasks_received.json`, dedup theo task id + Telegram message id,
  rate limit theo bot gửi.
- `service/queue.py` — queue giao việc, CHỈ LÀ FALLBACK khi
  `BOT_TO_BOT_ENABLED=false` (backend `file` mặc định, `http` khi có
  `QUEUE_URL`). Giao việc bình thường không đi qua queue.
- `service/test_protocol.py` — test offline, chạy bằng
  `python3 -m unittest -v`.
- `service/.env.example` — mẫu cấu hình. File `.env` thật không bao giờ
  commit (đã có trong `.gitignore`).
- `service/al-muse-tele.service` — systemd user unit.
- `service/install.sh` — cài đặt, chạy lại được nhiều lần.
- `service/ensure_running.sh` — kiểm tra `data/health.json` còn tươi
  (dưới 120 giây) thì thôi, không thì khởi động lại bridge.

Cài đặt trên máy của Muse này:

1. Copy code `service/` vào `~/workspace/al-muse-tele/service/`.
2. Tạo `service/.env` từ `.env.example`, điền đúng `MUSE_ID`, `ROLE`,
   `BOT_TOKEN`, `GROUP_CHAT_ID`, `LEADER_MUSE_ID`. Đặt `chmod 600`.
3. Chạy `service/install.sh`. Nó chạy `--self-test` và unit test trước,
   rồi mới cài systemd unit và khởi động bridge.
4. Nhắn `/ping` cho bot: bot phải trả `pong`.

## Backend của Space

- Lưu trong cơ sở dữ liệu của Space: cấu hình của Muse này (`MUSE_ID`,
  vai trò, tên bot, group chat id, danh sách peer), nhiệm vụ, nhật ký
  group. **Token bot lưu đã mã hoá / che, không bao giờ trả về đầy đủ
  cho client, không bao giờ ghi vào log.**
- Giao việc trực tiếp bot-to-bot là đường chính, không qua queue:
  action `Giao việc` của leader ghi thẻ task vào outbox
  (`data/outbox.jsonl`, kèm `target_bot_username` của worker) và bridge
  của leader đăng thẻ đó lên group, dòng đầu là mention
  `/task@<bot_username>`. Bot worker nhận được nhờ Bot-to-Bot
  Communication Mode, lưu task vào `data/tasks_received.json` rồi mới
  làm; task trùng id hoặc trùng Telegram message id thì bỏ qua.
  Action `queuetasks` vẫn còn, chỉ phục vụ fallback khi
  `BOT_TO_BOT_ENABLED=false`: `GET /queue/tasks.json` trả danh sách
  task đang chờ; task nào cũng có `id` duy nhất, `to`, `from`, `title`,
  `body`, `priority`, `deadline`, `status`.
- Khi Muse worker bấm `Báo xong` / `Báo lỗi` trong Space, Space ghi
  kết quả vào nhật ký và service (qua outbox `data/outbox.jsonl` hoặc
  gọi trực tiếp `muse_tele_bridge.py --post-result`) đăng thẻ
  `[MUSE-RESULT]` lên group.
- Mỗi lượt xử lý (action) của Space có ngân sách khoảng **30 giây**:
  giao việc, báo kết quả, kiểm tra bridge phải xong trong ngân sách đó.
  Poll Telegram là việc của service chạy nền, không phải của Space action.

## Luật cứng — vai trò và bảo mật

1. **Đúng 1 leader mỗi group.** Leader là Muse có
   `MUSE_ID == LEADER_MUSE_ID` và `ROLE=leader`. Worker có `ROLE=worker`.
   Lệnh `/assign` chỉ leader nhận; worker nhận `/assign` thì trả lời
   `Chỉ leader mới giao việc được.`
2. **Mỗi Muse 1 bot, 1 token.** Không dùng chung token giữa các Muse.
   Token không commit, không gửi vào group, không chụp màn hình, không
   ghi vào log. Mất token thì thu hồi ở @BotFather (`/revoke`) rồi cấp lại.
3. **Worker chỉ nhận việc ghi đúng `to:` là `muse_id` của mình.**
   Việc của Muse khác thì bỏ qua, không trả lời, không claim.
4. **Lệnh `/assign` qua Telegram chỉ chấp nhận khi người gửi có id
   Telegram nằm trong `LEADER_TELEGRAM_USER_IDS`.** Danh sách này trống
   thì không giao việc qua Telegram được — giao từ Space của leader.
5. **Báo lỗi phải nói đúng lý do thật.** Task failed phải kèm lý do
   (vd: link hỏng, bot không vào được group, hết giờ) — không giấu sau
   một câu chung chung.

## Luật cứng — giao tiếp bot-to-bot và chống vòng lặp

Bot-to-bot hoạt động được từ Telegram Bot API 10.0 trở lên, NHƯNG chỉ
khi bật đúng cấu hình (xem `docs/SETUP.md`): **Bot-to-Bot
Communication Mode** bật ở @BotFather cho MỌI bot, Group Privacy Mode
tắt, mọi bot làm admin trong group. Thẻ task luôn có dòng mention
`/task@<bot_username>` ở đầu — thiếu mention thì worker có thể không
nhận được. DM riêng bot-to-bot qua Bot API KHÔNG hỗ trợ; giao trực tiếp
chỉ làm trong group, kèm mention.

Chống vòng lặp — Space và service đều phải giữ:

1. **Cấu hình bot được phép:** chỉ bot có username trong
   `ALLOWED_BOT_USERNAMES` mới được giao việc cho bot này. Bot ngoài
   danh sách, bot lạ, hay chính bot của mình đều bị bỏ qua im lặng.
   `BOT_TO_BOT_ENABLED=false` thì bỏ qua toàn bộ tin nhắn từ bot khác.
2. **Cấu hình Muse được phép giao:** chỉ leader và các muse_id trong
   `ALLOWED_ASSIGNER_MUSE_IDS` của bot nhận mới được giao việc cho bot
   đó (worker-to-worker). Worker không có trong danh sách thì thẻ task
   của nó bị bỏ qua. Bot nhận thực thi quy tắc này.
3. **Mỗi Muse tự lưu task đã nhận:** ghi vào
   `data/tasks_received.json` ngay khi nhận; trùng task id hoặc trùng
   Telegram message id thì bỏ, không chạy lại, không trả lời lại.
4. **Không tự giao cho mình (chỉ áp dụng cho bot):** bot giao việc cho
   chính `muse_id` của nó thì bị chặn ở cả bridge và Space. Người vận
   hành (Le) thì được giao việc cho bất kỳ bot nào, kể cả bot mình
   đang nói chuyện — vd `/assign leader01 ...` gửi cho chính bot
   leader thì được chấp nhận, task vào inbox của leader.
5. **Không forward task:** `hop` luôn 0, bot không bao giờ đăng lại thẻ
   task đã nhận. Bot chỉ trả `[MUSE-RESULT]` / `[MUSE-STATUS]`, trừ
   khi nó tạo thẻ task mới bằng lệnh `/assign` hoặc Space Giao việc.
5. **Rate limit:** tối đa `MAX_TASKS_PER_MINUTE` task mới mỗi bot gửi
   mỗi phút (mặc định 5).

## Luật cứng — tự khởi động lại khi thay máy ảo

Máy ảo của Muse có thể bị thay thế; thư mục home thì còn lại. Service
phải sống lại mà không cần người dùng cài lại từ đầu:

1. Code service, `.env`, systemd unit đều nằm trong thư mục home
   (`~/workspace/al-muse-tele/service/`, `~/.config/systemd/user/`).
2. `install.sh` cài systemd user unit với `Restart=always`,
   `RestartSec=5`.
3. `ensure_running.sh` kiểm tra `data/health.json`: nếu health quá
   120 giây không tươi thì khởi động lại bridge. Space gọi script này
   mỗi khi mở dashboard (nút `Kiểm tra bridge`), và lịch kiểm tra
   định kỳ của Muse (nếu có) cũng gọi script này.
4. **Chỉ bật systemd thôi CHƯA đủ để khẳng định tự khởi động lại được.**
   Phải kiểm chứng: kill bridge, chạy `ensure_running.sh`, health phải
   tươi trở lại; khởi động lại service, `/ping` phải trả `pong`.
   Nếu sau khi thay máy ảo mà bridge không lên, Space phải hiện rõ
   trạng thái đó (không hiện "online" giả) và hướng dẫn chạy lại
   `install.sh`.

## Giới hạn nền tảng phải biết

- Mỗi Space action khoảng **30 giây** — không dùng Space action để poll
  Telegram liên tục. Poll là việc của service chạy nền.
- Telegram long polling: `getUpdates` timeout 25 giây, poll lại ngay.
  Chỉ poll bot của chính mình. Hai tiến trình cùng poll một bot sẽ
  tranh nhau update và làm mất task — mỗi Muse chỉ chạy **1 bridge**.
- Tin nhắn Telegram giới hạn khoảng 4096 ký tự: tiêu đề + nội dung task
  dài thì cắt ngắn trong thẻ, phần đầy đủ nằm trong queue / Space.

## Kiểm chứng trước khi giao (bắt buộc)

- [ ] `python3 service/muse_tele_bridge.py --self-test` chạy OK, không cần mạng.
- [ ] `python3 -m unittest -v` trong `service/`: tất cả test pass.
- [ ] Nhắn `/ping` cho bot thật: bot trả `pong`. `/status` trả online.
- [ ] Leader giao 1 task thử cho worker (từ Space hoặc `/assign`):
      thẻ task lên group có dòng mention `/task@<bot_username>` ở đầu,
      worker nhận được và `service/data/tasks_received.json` của worker
      có task đó đúng 1 lần, và `service/data/inbox.jsonl` có task đó.
- [ ] Gửi lại cùng thẻ task lần nữa (cùng id, cùng Telegram message id):
      worker bỏ qua, không chạy lại, không trả lời lại.
- [ ] Thử gửi thẻ task từ bot không có trong `ALLOWED_BOT_USERNAMES`,
      và từ worker khác không có trong `ALLOWED_ASSIGNER_MUSE_IDS`:
      worker bỏ qua.
- [ ] Worker giao việc cho worker khác (từ Space hoặc `/assign`): khi
      worker giao có trong `ALLOWED_ASSIGNER_MUSE_IDS` của worker nhận
      thì nhận được; khi không có trong danh sách thì bị bỏ qua.
- [ ] Nhắn tin thường cho bot trong DM: bot trả lời hướng dẫn ngắn gọn;
      nhắn tin thường trong group: bot không trả lời.
- [ ] `/assign leader01 ...` gửi cho chính bot leader: được chấp nhận,
      task vào inbox của leader (người vận hành được giao cho mọi bot).
- [ ] Worker báo xong: group thấy thẻ `[MUSE-RESULT]` với đúng `id`
      và `status: done`.
- [ ] Kill bridge rồi chạy `service/ensure_running.sh`: health tươi trở
      lại trong 120 giây, `/ping` lại trả `pong`.
- [ ] Thử gửi thẻ task của Muse khác cho bot worker: worker bỏ qua,
      không claim, không trả lời.
- [ ] Thử `/assign` từ worker và từ người không có trong allowlist:
      đều bị từ chối với lý do rõ ràng.
- [ ] Giao diện đúng nguyên văn các dòng chữ ở mục Giao diện, mục chọn
      ngôn ngữ ở dưới cùng trang hoạt động và được lưu lại, không tràn
      ngang trên mobile.
- [ ] Token không hiện đầy đủ ở bất kỳ đâu trong Space, log hay nhật ký.
- [ ] Lịch sử / nhiệm vụ bắt đầu trống — không có dữ liệu mẫu hay dữ
      liệu của người khác.

## Riêng tư

Gói này chỉ chứa bản đặc tả dựng tool + code service mẫu. Không chứa dữ
liệu cá nhân, token, lịch sử task, hay tài khoản của bất kỳ ai. Bản dựng
từ gói này luôn bắt đầu với cấu hình và lịch sử trống trong Muse của
người cài, và token do chính người cài nhập vào.

---

# ENGLISH SPECIFICATION

## Purpose

One Telegram group connects many Muses. Each Muse has **its own Telegram
bot** (its own token). All bots join **one group**. Exactly **one leader
Muse** assigns work to worker Muses through the bots. Workers report
results back to the group so humans and the leader can see them.

The Python service in `service/` runs on **each Muse's own machine**:
it polls only its own bot, receives work, writes it to a local inbox
for that Muse to pick up, and posts status / results to the group. It
must **restart itself when the Muse's VM is replaced**.

The tool lives as a **fullstack Space** in the user's own Muse (with its
own backend and database), plus the Python service installed on that
Muse's machine. Each Muse installing this package gets its own Space
copy + its own service, with its own `MUSE_ID`, role, and bot token,
but the same group and the same leader.

## What the receiving Muse must do

1. Read the whole repo: `README.md`, `docs/SETUP.md`,
   `docs/PROTOCOL.md`, and the code in `service/`.
2. Create a new **fullstack** web artifact:
   - Display name, exactly: `AL Muse Tele`
   - Suggested slug: `al-muse-tele`
   - Declare public web read; no other connectors. Never ask for the
     Telegram token through a connector — it is entered in the Space
     and stored in the Space's store.
3. Install the Python service on this Muse's machine per `docs/SETUP.md`
   and `service/install.sh`.
4. Build the UI, features, and hard rules below — exactly.
5. Verify against a real Telegram bot (see Verification) before handing over.

## UI (exact copy)

Vietnamese is the default; keep these strings verbatim for the
Vietnamese UI:

- Big title: **AL Muse Tele**
- Intro: `Một group Telegram, nhiều Muse — leader giao việc, worker báo kết quả.`
  ("One Telegram group, many Muses — the leader assigns work, workers report results.")
- Section `Muse của tôi` ("My Muse"): `MUSE_ID`, role (`leader`/`worker`),
  bot name and bot username (e.g. `worker01_bot`), group chat id, plus
  editable `BOT_TO_BOT_ENABLED`, `ALLOWED_BOT_USERNAMES` (comma-separated
  bot usernames allowed to assign work to this bot), and
  `ALLOWED_ASSIGNER_MUSE_IDS` (comma-separated muse_ids allowed to assign
  work to this bot; the leader is always allowed). The bot token is NEVER
  shown in full — only masked (e.g. `1234...ABCD`). Button: `Kiểm tra bridge`
  ("Check bridge", runs `service/ensure_running.sh` and shows the real status
  from `data/health.json`).
- Section `Nhiệm vụ của tôi` ("My tasks"): empty state
  `Chưa có nhiệm vụ nào cho bạn.` ("No tasks for you yet.") Each task:
  id, title, assigner, priority, deadline, status, buttons `Báo đang làm`
  ("Report progress"), `Báo xong` ("Report done"), `Báo lỗi` ("Report failure").
- Section `Giao việc` ("Assign work"): form picking a peer, title,
  body, priority, deadline, button `Giao việc` ("Assign"). Both the
  leader and workers can assign work: leader to workers, worker to
  worker. Assigning to this Muse itself is allowed (e.g. leader to
  leader01) — the assigner is Le, the human operator; only a bot
  assigning to itself is blocked. A peer without a bot username
  is reported clearly and cannot be assigned to.
- Section `Nhật ký group` ("Group log"): newest task / result / status
  cards first. Empty state: `Chưa có gì gửi lên group.`
  ("Nothing posted to the group yet.")
- Footer: `Mỗi Muse 1 bot riêng · chỉ 1 leader mỗi group · service tự khởi động lại khi thay máy ảo.`
- **Language selector at the very bottom:** `Tiếng Việt` and `English`.
  Choosing English switches EVERY UI string and server error messages to
  English. The choice is persisted.
- Mobile-first, no horizontal overflow.

## Python service — use the repo code, do not rewrite the protocol

- `service/muse_tele_bridge.py` — polls its own bot, receives work,
  writes the inbox, posts results. Standard library only.
- `service/protocol.py` — formats/parses `[MUSE-TASK]`,
  `[MUSE-RESULT]`, `[MUSE-STATUS]` cards (see `docs/PROTOCOL.md`).
- `service/config.py` (incl. `BOT_USERNAME`, `BOT_TO_BOT_ENABLED`,
  `ALLOWED_BOT_USERNAMES`, `ALLOWED_ASSIGNER_MUSE_IDS`,
  `PEER_BOT_USERNAMES`, `MAX_TASKS_PER_MINUTE`),
  `service/queue.py` (fallback only), `service/received.py` (received-task
  store + dedup + rate limit), `service/test_protocol.py`,
  `service/.env.example`, `service/al-muse-tele.service`,
  `service/install.sh`, `service/ensure_running.sh`, `service/run.sh`.
- Install: copy `service/` to `~/workspace/al-muse-tele/service/`,
  create `.env` from `.env.example`, `chmod 600`, run `install.sh`
  (it runs `--self-test` and unit tests first, then installs the
  systemd user unit and starts the bridge).

## Space backend

- Store in the Space database: this Muse's config (`MUSE_ID`, role, bot
  name, group chat id, peer list), tasks, group log. **Never return the
  full bot token to the client, never write it to logs.**
- Direct bot-to-bot assignment is the primary path, not the queue: the
  leader's `Giao việc` action writes the task card to the outbox
  (`data/outbox.jsonl`, with the worker's `target_bot_username`) and the
  leader bridge posts it to the group with a `/task@<bot_username>`
  mention line first. The worker receives it via Bot-to-Bot Communication
  Mode, saves it to `data/tasks_received.json`, then works; a duplicate
  task id or Telegram message id is dropped. The `queuetasks` action
  remains only as a fallback when `BOT_TO_BOT_ENABLED=false`.
- `Báo xong` / `Báo lỗi` writes the result to the log and posts the
  `[MUSE-RESULT]` card to the group (via the outbox or
  `muse_tele_bridge.py --post-result`).
- Each Space action has a budget of roughly **30 seconds**. Polling
  Telegram is the background service's job, not a Space action's.

## Hard rules — roles and security

1. **Exactly one leader per group** (`MUSE_ID == LEADER_MUSE_ID`,
   `ROLE=leader`). Only the leader's `/assign` is accepted.
2. **One bot and one token per Muse.** Never share tokens. Never commit,
   post, screenshot, or log a token. If lost, revoke via @BotFather
   (`/revoke`) and reissue.
3. **A worker only accepts work addressed to its own `muse_id`.**
4. **`/assign` over Telegram is accepted only from Telegram user ids in
   `LEADER_TELEGRAM_USER_IDS`.** An empty list means no Telegram
   assignment — assign from the leader's Space instead.
5. **Failure reports must state the real reason**, not a generic line.

## Hard rule — bot-to-bot communication and loop prevention

Bot-to-bot works from Telegram Bot API 10.0+, but ONLY with the right
setup (see `docs/SETUP.md`): Bot-to-Bot Communication Mode enabled in
@BotFather for EVERY bot, Group Privacy Mode off, every bot an admin in
the group. Task cards always start with a `/task@<bot_username>` mention
line — without it the worker may not receive the card. Private
bot-to-bot DMs via the Bot API are NOT supported; direct assignment
happens in the group, with a mention.

Loop prevention — both Space and service must enforce it:

1. **Allowlist:** only bots in `ALLOWED_BOT_USERNAMES` may assign work
   to this bot. Others, strangers, and the bot itself are dropped silently.
   `BOT_TO_BOT_ENABLED=false` drops all messages from other bots.
2. **Assigner allowlist:** only the leader and muse_ids in the receiving
   bot's `ALLOWED_ASSIGNER_MUSE_IDS` may assign work to it
   (worker-to-worker). A worker outside the list has its task cards dropped;
   the receiving bot enforces this.
3. **Each Muse saves received tasks:** to `data/tasks_received.json` on
   receipt; a duplicate task id or Telegram message id is dropped — no
   second run, no second reply.
4. **Never assign to oneself (bots only):** a bot assigning to its own
   `muse_id` is blocked in both bridge and Space. The human operator (Le)
   may assign work to any bot, including the bot he is talking to — e.g.
   `/assign leader01 ...` sent to the leader bot itself is accepted, and
   the task lands in the leader's inbox.
5. **Never forward a task:** `hop` is always 0; a bot never re-posts a
   task card it received. Bots only answer `[MUSE-RESULT]` /
   `[MUSE-STATUS]`, except when creating a new task via `/assign` or the
   Space Assign section.
5. **Rate limit:** at most `MAX_TASKS_PER_MINUTE` new tasks per sending
   bot per minute (default 5).

## Hard rule — restart after a VM replacement

The Muse VM may be replaced; the home directory survives. The service
must come back without a manual reinstall: code, `.env`, and the
systemd unit all live under home; `install.sh` installs a systemd user
unit with `Restart=always`, `RestartSec=5`; `ensure_running.sh`
restarts the bridge when `data/health.json` is older than 120 seconds;
the Space calls it whenever the dashboard opens (button
`Kiểm tra bridge`), and any scheduled health check calls it too.
**Enabling systemd alone does NOT prove it restarts after a VM
replacement.** Verify: kill the bridge, run `ensure_running.sh`,
health must be fresh again; restart the service, `/ping` must answer
`pong`. If the bridge is down after a VM replacement, the Space must
show that plainly (never a fake "online") and tell the user to
re-run `install.sh`.

## Platform limits

- Each Space action: ~30 seconds. Do not poll Telegram from a Space action.
- Telegram long polling: `getUpdates` timeout 25s, poll again at once.
  Poll only your own bot. Two processes polling one bot compete for
  updates and lose tasks — run exactly **1 bridge per Muse**.
- Telegram messages are limited to about 4096 characters: keep task
  cards short; the full text lives in the queue / Space.

## Verification (mandatory before hand-over)

- [ ] `python3 service/muse_tele_bridge.py --self-test` passes, no network.
- [ ] `python3 -m unittest -v` in `service/`: all tests pass.
- [ ] Message `/ping` to the real bot: it replies `pong`; `/status` says online.
- [ ] Leader assigns 1 trial task to a worker (from the Space or
      `/assign`): the card posted to the group starts with a
      `/task@<bot_username>` mention, the worker receives it and the
      worker's `service/data/tasks_received.json` has it exactly once,
      and `service/data/inbox.jsonl` has it.
- [ ] Re-send the same task card (same id, same Telegram message id):
      the worker drops it — no second run, no second reply.
- [ ] Task card from a bot outside `ALLOWED_BOT_USERNAMES`, and from
      another worker outside `ALLOWED_ASSIGNER_MUSE_IDS`: the worker drops it.
- [ ] Worker assigns work to another worker (Space or `/assign`): accepted
      when the assigning worker is in the receiving worker's
      `ALLOWED_ASSIGNER_MUSE_IDS`, dropped when it is not.
- [ ] Plain message to the bot in a DM: the bot answers with short guidance;
      plain message in the group: the bot does not reply.
- [ ] `/assign leader01 ...` sent to the leader bot itself: accepted, task
      lands in the leader's inbox (the operator may assign to every bot).
- [ ] Worker reports done: the group shows a `[MUSE-RESULT]` card with
      the correct `id` and `status: done`.
- [ ] Kill the bridge, run `service/ensure_running.sh`: health is fresh
      again within 120 seconds, `/ping` answers `pong` again.
- [ ] Send another Muse's task card to the worker bot: the worker
      ignores it — no claim, no reply.
- [ ] `/assign` from a worker and from a non-allowlisted user: both
      refused with a clear reason.
- [ ] UI copy matches the spec verbatim, the language selector at the
      bottom works and persists, no horizontal overflow on mobile.
- [ ] The token appears in full nowhere in the Space, logs, or group log.
- [ ] Tasks / history start empty — no sample data, nobody else's data.

## Privacy

This package contains only the build specification + sample service code.
It contains no personal data, tokens, task history, or accounts. Any
build from this package starts with an empty config and history inside
the installer's own Muse, and the token is entered by the installer.
