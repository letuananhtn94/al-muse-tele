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
- `/assign <muse_id> <tieu de> | <noi dung>` — chỉ leader, chỉ khi
  người gửi có id Telegram nằm trong `LEADER_TELEGRAM_USER_IDS`.

## Cấu hình bot nào được phép giao tiếp bot-to-bot

Trong `service/.env` của từng Muse:

```
BOT_USERNAME=worker01_bot
BOT_TO_BOT_ENABLED=true
ALLOWED_BOT_USERNAMES=leader01_bot
PEER_BOT_USERNAMES=worker-01:worker01_bot,worker-02:worker02_bot
MAX_TASKS_PER_MINUTE=5
```

- `BOT_TO_BOT_ENABLED=false` thì bot bỏ qua toàn bộ tin nhắn từ bot khác.
- `ALLOWED_BOT_USERNAMES` trống thì không bot nào được giao việc cho
  bot này; con người vẫn giao được.
- Chỉ bot trong allowlist mới được gửi task. Bot ngoài allowlist, bot
  lạ, hay chính bot của mình đều bị bỏ qua.

## Chống vòng lặp giao nhận task

Theo đúng khuyến nghị chống vòng lặp của Telegram:

1. **Dedup:** lưu task id + Telegram message id trước khi làm. Trùng
   thì bỏ im lặng, không chạy lại, không trả lời lại.
2. **Chỉ leader được giao:** task có `from` khác leader thì worker bỏ.
   Worker không bao giờ giao việc cho worker khác.
3. **Không forward task:** `hop` luôn 0, bot không bao giờ đăng lại
   thẻ task đã nhận. Worker chỉ trả `[MUSE-RESULT]` / `[MUSE-STATUS]`,
   không bao giờ trả `[MUSE-TASK]`.
4. **Rate limit:** tối đa `MAX_TASKS_PER_MINUTE` task mới mỗi bot gửi
   mỗi phút (mặc định 5). Quá thì bỏ và ghi log.
5. **Bỏ tin của chính mình:** bot không xử lý tin do chính nó gửi.

## Queue chỉ còn là fallback

`service/queue.py` vẫn còn, nhưng chỉ dùng khi
`BOT_TO_BOT_ENABLED=false` (vd test trên cùng 1 máy, hoặc bot chưa
bật Bot-to-Bot Mode). Giao việc bình thường không đi qua queue nữa,
nên không cần `QUEUE_URL` khi dùng đường trực tiếp.
