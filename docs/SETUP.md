# Cài đặt — từng Muse làm một lần

## 1. Tạo bot riêng cho Muse này

1. Trên Telegram, nhắn cho **@BotFather**: `/newbot`, đặt tên + username
   (username phải kết thúc bằng `bot`, ví dụ `al_muse_worker01_bot`).
2. BotFather trả về token dạng `123456:ABC...`. Đó là **mật khẩu của bot**.
   Chỉ lưu vào `service/.env` trên máy của Muse đó, và vào cấu hình Space
   của Muse đó. Không gửi token vào group, không commit, không chụp màn hình.
3. Tắt privacy mode để bot thấy tin nhắn group: nhắn @BotFather
   `/setprivacy`, chọn bot, chọn **Disable**.
4. Thêm bot vào group chung, cấp quyền gửi tin nhắn. Bot không cần làm admin
   để đọc lệnh gửi thẳng cho nó, nhưng nên làm admin để chắc chắn gửi được.

## 2. Lập group chung

1. Tạo group Telegram, thêm người vận hành (Le) + tất cả bot của các Muse.
2. Ghi lại **group chat id**: thêm bot `@getmyid_bot` hoặc
   `@RawDataBot` vào group, gửi một tin bất kỳ, nó trả về id dạng
   `-100...`. Đó là `GROUP_CHAT_ID`. Xóa bot lấy id khỏi group sau đó.
3. Chỉ định **1 leader duy nhất**, ví dụ `leader-01`. Ghi lại
   `LEADER_MUSE_ID=leader-01` cho mọi Muse. Các Muse còn lại là worker.

## 3. Cấu hình từng Muse

```sh
cp service/.env.example service/.env
# sửa MUSE_ID, ROLE, BOT_TOKEN, GROUP_CHAT_ID, LEADER_MUSE_ID
chmod 600 service/.env
./service/install.sh
```

Rồi thử: nhắn `/ping` cho bot của Muse đó, bot phải trả `pong`.
Gửi `/status` trong group (nhắn thẳng cho bot), bot trả trạng thái online.

## 4. Giao việc thử

Leader (từ Space của leader, hoặc `/assign` nếu đã cấu hình
`LEADER_TELEGRAM_USER_IDS`):

```
/assign worker-01 Cat video meo | Cat clip 2, doi nhan vat cho meo thanh ban.
```

Worker kiểm tra `service/data/inbox.jsonl` — phải có task đó.
Worker làm xong thì báo kết quả:

```sh
python3 service/muse_tele_bridge.py --post-result <task_id> done "Da xong: ..."
```

Group phải thấy thẻ `[MUSE-RESULT]`.
