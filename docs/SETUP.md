# Cài đặt — từng Muse làm một lần

## 1. Tạo bot riêng cho Muse này

1. Trên Telegram, nhắn cho **@BotFather**: `/newbot`, đặt tên + username
   (username phải kết thúc bằng `bot`, ví dụ `al_muse_worker01_bot`).
2. BotFather trả về token dạng `123456:ABC...`. Đó là **mật khẩu của bot**.
   Chỉ lưu vào `service/.env` trên máy của Muse đó, và vào cấu hình Space
   của Muse đó. Không gửi token vào group, không commit, không chụp màn hình.
3. **Bật Bot-to-Bot Communication Mode cho bot này** (bắt buộc để giao
   việc trực tiếp bot-to-bot): nhắn @BotFather, chọn bot, bật
   **Bot-to-Bot Communication Mode**. Làm cho MỌI bot trong group.
4. Tắt privacy mode để bot thấy tin nhắn group: nhắn @BotFather
   `/setprivacy`, chọn bot, chọn **Disable**.
5. Thêm bot vào group chung, **cho bot làm admin**, cấp quyền gửi tin nhắn.

Nếu thiếu bước 3–5, bot worker sẽ không nhận được thẻ task do bot
leader đăng — đó là giới hạn của Telegram, không phải lỗi code.
Kiểm tra lại bằng cách: leader đăng 1 thẻ task có mention
`/task@worker01_bot`, worker phải trả lời "Da nhan viec...".

## 2. Lập group chung

1. Tạo group Telegram, thêm người vận hành (Le) + tất cả bot của các Muse.
2. Ghi lại **group chat id**: thêm bot `@getmyid_bot` hoặc
   `@RawDataBot` vào group, gửi một tin bất kỳ, nó trả về id dạng
   `-100...`. Đó là `GROUP_CHAT_ID`. Xóa bot lấy id khỏi group sau đó.
3. Chỉ định **1 leader duy nhất**, ví dụ `leader-01`. Ghi lại
   `LEADER_MUSE_ID=leader-01` cho mọi Muse. Các Muse còn lại là worker.
4. Ghi lại username của từng bot, vd `leader01_bot`, `worker01_bot`,
   để điền `ALLOWED_BOT_USERNAMES` và `PEER_BOT_USERNAMES`.

## 3. Cấu hình từng Muse

```sh
cp service/.env.example service/.env
# sửa MUSE_ID, ROLE, BOT_TOKEN, BOT_USERNAME, GROUP_CHAT_ID,
# LEADER_MUSE_ID, ALLOWED_BOT_USERNAMES, PEER_BOT_USERNAMES
chmod 600 service/.env
./service/install.sh
```

Rồi thử: nhắn `/ping` cho bot của Muse đó, bot phải trả `pong`.

## 4. Giao việc thử (không queue)

Leader (từ Space của leader, hoặc `/assign` nếu đã cấu hình
`LEADER_TELEGRAM_USER_IDS`):

```
/assign worker-01 Cat video meo | Cat clip 2, doi nhan vat cho meo thanh ban.
```

Bridge của leader đăng thẻ task lên group, dòng đầu là
`/task@worker01_bot`. Worker kiểm tra
`service/data/tasks_received.json` — phải có task đó, đúng 1 lần.
Gửi lại cùng thẻ lần nữa thì worker phải bỏ qua (trùng).

Worker làm xong thì báo kết quả:

```sh
python3 service/muse_tele_bridge.py --post-result <task_id> done "Da xong: ..."
```

Group phải thấy thẻ `[MUSE-RESULT]`.
