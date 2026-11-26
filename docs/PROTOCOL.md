# Giao thức — tin nhắn trong group Telegram

## Nguyên tắc

- Tin nhắn là **text thuần**, người đọc được, máy parse được. Không dùng
  định dạng chỉ máy mới đọc được.
- Mỗi task có `id` ngắn 8 ký tự hex (vd `9f2c1a7b`). Mọi kết quả phải
  nhắc lại đúng `id` đó.
- Chỉ leader giao việc. Worker chỉ nhận việc ghi `to:` đúng `muse_id`
  của mình. Việc không phải của mình thì bỏ qua, không trả lời.
- Một task chỉ chạy một lần: worker claim trong queue rồi mới làm.
  Claim trùng (đã claim) thì bỏ qua.

## Thẻ task

```
[MUSE-TASK] id: 9f2c1a7b to: worker-01 from: leader-01 priority: normal
Tieu de: Cat video meo
Noi dung: Cat clip 2, doi nhan vat cho meo thanh ban.
Han: 2026-11-28
```

`priority`: `low | normal | high | urgent`.

## Thẻ kết quả

```
[MUSE-RESULT] id: 9f2c1a7b from: worker-01 status: done
Ket qua: Da cat xong, file o ...
```

`status`: `pending | claimed | progress | done | failed`.
Worker nên gửi `progress` khi bắt đầu làm, `done`/`failed` khi xong,
kèm lý do thật khi failed — không giấu lỗi sau một câu chung chung.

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

## Quy tắc cứng của Telegram Bot API

**Bot không bao giờ nhận được tin nhắn của bot khác.** Thẻ task do bot
của leader đăng lên group chỉ để con người đọc. Việc giao đến tay worker
dựa vào **queue** (xem `service/queue.py`): leader ghi task vào queue,
worker poll queue, claim rồi làm. Ngoài ra worker nhận được thẻ task khi
con người forward thẻ đó vào DM của bot worker. Không được thiết kế
dựa trên giả định bot-to-bot.
