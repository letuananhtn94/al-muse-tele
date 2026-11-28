# Giao thức — giao việc trực tiếp bot-to-bot (v2, không cần queue)

## Nguyên tắc

- Tin nhắn là **text thuần**, người đọc được, máy parse được.
- Mỗi task có `id` ngắn 8 ký tự hex (vd `9f2c1a7b`). Mọi kết quả phải
  nhắc lại đúng `id` đó.
- Chỉ leader giao việc. Worker chỉ nhận việc ghi `to:` đúng `muse_id`
  của mình. Việc không phải của mình thì bỏ qua, không trả lời.
- Mỗi Muse **tự lưu task đã nhận** vào `data/tasks_received.json`
  ngay khi nhận — trùng `id` hoặc trùng Telegram `message_id` thì bỏ,
  không chạy lại, không trả lời lại.

## Bot-to-bot hoạt động như thế nào (Telegram Bot API 10.0+)

Mặc định bot không thấy tin nhắn của bot khác. Từ Bot API 10.0, bật
**Bot-to-Bot Communication Mode** ở @BotFather cho MỌI bot thì bot
mới thấy tin nhắn của bot khác trong group, với điều kiện:

- Tin nhắn có lệnh mention gọi đúng bot đó, vd `/task@worker01_bot`,
  hoặc là reply trực tiếp vào tin nhắn của bot đó; và
- Ít nhất 1 trong 2 bot đã bật mode này.
- Bot đã bật mode, là admin trong group, và đã tắt Group Privacy Mode
  thì còn nhận được cả tin nhắn của bot khác không cần mention hay reply.

Ngoài các trường hợp đó, bot vẫn không thấy tin nhắn của bot khác.
DM riêng bot-to-bot qua Bot API thì KHÔNG hỗ trợ — giao việc trực
tiếp chỉ làm trong **group, kèm mention**. Nguồn:
https://core.telegram.org/api/bots/bot-to-bot

## Thẻ task (luôn có dòng mention đầu tiên)

```
 /task@worker01_bot
[MUSE-TASK] id: 9f2c1a7b to: worker-01 from: leader-01 priority: normal hop: 0
Tieu de: Cat video meo
Noi dung: Cat clip 2, doi nhan vat cho meo thanh ban.
Han: 2026-11-28
```

`priority`: `low | normal | high | urgent`. `hop` luôn là `0`.

## Các đường giao việc trực tiếp (không queue)

1. **Bạn giao trực tiếp cho từng bot:** DM cho bot đó, hoặc đăng thẻ
   task trong group với tư cách con người. Bot nhận được vì người gửi
   là người, không phải bot.
2. **Bạn giao trong group:** đăng thẻ task trong group (kèm mention
   `/task@worker01_bot`). Bot worker nhận được, bot khác bỏ qua.
3. **Bot leader giao trực tiếp:** bot leader đăng thẻ task trong group,
   dòng đầu mention đúng bot worker. Bot worker nhận, lưu task, làm.
   Leader cũng có thể giao từ Space của leader — Space ghi thẻ vào
   outbox, bridge của leader đăng lên group kèm mention.

## Thẻ kết quả

```
[MUSE-RESULT] id: 9f2c1a7b from: worker-01 status: done
Ket qua: Da cat xong, file o ...
```

`status`: `pending | claimed | progress | done | failed`.
Worker nên gửi `progress` khi bắt đầu làm, `done`/`failed` khi xong,
kèm lý do thật khi failed.

## Thẻ trạng thái

```
[MUSE-STATUS] from: worker-01 status: online
Dang lam: 9f2c1a7b (60%)
```

## Lệnh bot (nhắn thẳng cho bot, hoặc trong group kèm @bot)

- `/ping` → `pong`
- `/status` → trạng thái bridge
- `/whoami` → `muse_id (role)`
- `/assign <muse_id> <tieu de> | <noi dung>` — người vận hành (id
  Telegram trong `LEADER_TELEGRAM_USER_IDS`) nhắn cho bot nào thì bot
  đó giao việc cho Muse kia. Bot nhận có chấp nhận hay không là do
  `ALLOWED_ASSIGNER_MUSE_IDS` của bot nhận quyết định, không phải do
  bot giao.

Cả 3 cách viết đều được chấp nhận, trong group hay DM đều được:
`/status`, `/status@alleader01_bot`, `@alleader01_bot /status`.
Lệnh ghi `@bot` khác thì bot bỏ qua. Bridge chỉ ghi log tên lệnh
(vd `lenh /status tu 6718517124`), không ghi nội dung, để sau này
kiểm tra được bot có nhận tin hay không.

Đường truyền từ máy tới Telegram hay bị rớt ("Remote end closed
connection") — thường là rớt PHẢN HỒI sau khi Telegram đã nhận tin.
Vì `sendMessage` không có idempotency key nên bridge chỉ gửi trả lời
ĐÚNG 1 LẦN, không thử lại: thử lại sẽ gửi trùng (đã xảy ra với
/status và /ping ngày 2026-11-29). Lỡ mất 1 câu trả lời thì người
dùng gửi lại lệnh là xong. Mỗi dòng log trong `bridge.log` chỉ ghi
1 lần (trước đây ghi trùng 2 lần do vừa print vừa ghi file).

## Nói chuyện với bot mà không giao việc

Bot không phải AI trò chuyện — nó chỉ hiểu lệnh và thẻ task. Muốn hỏi
thăm hay kiểm tra mà không giao việc:

- Nhắn riêng (DM) cho bot một tin thường, vd "bot oi, may dang lam gi
  vay" — bot trả lời ngắn gọn hướng dẫn các lệnh (`/ping`, `/status`,
  `/whoami`, `/assign`) và nhắc rằng muốn giao việc thì dùng lệnh.
- Trong group thì tin thường không được trả lời, để khỏi spam group và
  khỏi tạo vòng lặp trả lời qua lại.
- Muốn trò chuyện thật, hỏi việc, ra quyết định — nói với chính Muse
  đó trong khung chat (vd nói với Muse leader ở đây), đừng nói với bot.
  Bot chỉ là hộp thư + chuông cửa của Muse đó.

## Cấu hình bot nào được phép giao tiếp bot-to-bot

Trong `service/.env` của từng Muse:

```
BOT_USERNAME=worker01_bot
BOT_TO_BOT_ENABLED=true
ALLOWED_BOT_USERNAMES=leader01_bot,worker02_bot
ALLOWED_ASSIGNER_MUSE_IDS=worker-02
PEER_BOT_USERNAMES=worker-01:worker01_bot,worker-02:worker02_bot
MAX_TASKS_PER_MINUTE=5
```

- `BOT_TO_BOT_ENABLED=false` thì bot bỏ qua toàn bộ tin nhắn từ bot khác.
- `ALLOWED_BOT_USERNAMES` trống thì không bot nào được giao việc cho
  bot này; con người vẫn giao được.
- Chỉ bot trong allowlist mới được gửi task. Bot ngoài allowlist, bot
  lạ, hay chính bot của mình đều bị bỏ qua.
- `ALLOWED_ASSIGNER_MUSE_IDS` (muse_id, cách nhau bởi dấu phẩy) là danh
  sách Muse được giao việc CHO bot này. Leader luôn được giao, không
  cần ghi. Worker ghi ở đây mới được giao việc cho bot này
  (worker-to-worker). Để trống = chỉ leader được giao. Quy tắc này do
  bot NHẬN thực thi — bên giao không tự quyết được.

## Worker giao việc cho worker khác

Worker cũng giao việc được, giống leader, với 2 điều kiện:

1. Bot nhận phải có `muse_id` của worker giao trong
   `ALLOWED_ASSIGNER_MUSE_IDS` của nó (và bot username của worker giao
   phải có trong `ALLOWED_BOT_USERNAMES` của nó).
2. Worker giao dùng Space của nó (mục Giao việc) hoặc lệnh `/assign`
   nhắn cho bot của chính nó. Bridge của worker giao đăng thẻ task lên
   group kèm mention `/task@<bot_username>` của worker nhận.

Ví dụ: `worker-02` muốn giao cho `worker-01` thì trong `.env` của
`worker-01` phải có `ALLOWED_ASSIGNER_MUSE_IDS=worker-02` và
`ALLOWED_BOT_USERNAMES` phải chứa `worker02_bot`. Thiếu 1 trong 2 thì
thẻ task bị bỏ qua im lặng. Worker không bao giờ được tự giao việc cho
chính mình — bridge và Space đều chặn.

## Chống vòng lặp giao nhận task

Theo đúng khuyến nghị chống vòng lặp của Telegram:

1. **Dedup:** lưu task id + Telegram message id trước khi làm. Trùng
   thì bỏ im lặng, không chạy lại, không trả lời lại.
2. **Chỉ người được phép mới được giao:** task có `from` không phải
   leader và không nằm trong `ALLOWED_ASSIGNER_MUSE_IDS` của bot nhận
   thì bị bỏ. Worker giao cho worker chỉ được khi bot nhận cho phép.
   Người vận hành (Le) thì được giao việc cho BẤT KỲ bot nào, kể cả
   bot mình đang nói chuyện — vd `/assign leader01 ...` gửi cho chính
   bot leader thì được chấp nhận, task vào inbox của leader. Chỉ BOT
   mới bị cấm tự giao việc cho chính mình; luật đó chống vòng lặp,
   không áp dụng cho người.
3. **Không forward task:** `hop` luôn 0, bot không bao giờ đăng lại
   thẻ task đã nhận. Bot chỉ trả `[MUSE-RESULT]` / `[MUSE-STATUS]`,
   không bao giờ trả `[MUSE-TASK]` — trừ khi nó là người giao việc
   (lệnh `/assign` hoặc Space Giao việc tạo thẻ mới, `hop` vẫn là 0).
   Đặc biệt: worker A giao cho worker B, B KHÔNG được giao lại cùng
   task đó cho A hay cho worker khác — B chỉ làm và báo kết quả.
4. **Rate limit:** tối đa `MAX_TASKS_PER_MINUTE` task mới mỗi bot gửi
   mỗi phút (mặc định 5). Quá thì bỏ và ghi log.
5. **Bỏ tin của chính mình:** bot không xử lý tin do chính nó gửi.

## Queue chỉ còn là fallback

`service/queue.py` vẫn còn, nhưng chỉ dùng khi
`BOT_TO_BOT_ENABLED=false` (vd test trên cùng 1 máy, hoặc bot chưa
bật Bot-to-Bot Mode). Giao việc bình thường không đi qua queue nữa,
nên không cần `QUEUE_URL` khi dùng đường trực tiếp.
