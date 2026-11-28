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

## 5. Bridge tự khởi động lại khi chết máy / thay máy ảo

Bridge ghi `service/data/health.json` mới mỗi lần poll (~25s).
Health cũ hơn 120s nghĩa là bridge đã chết. Không ai ngồi canh bridge
được — nhất là khi máy ảo bị thay: người vận hành không thể tác động
lên máy của Muse. Vì vậy mỗi Muse phải có 1 cơ chế tự khởi động lại,
chọn 1 trong 2 tùy máy:

**Máy Linux thường (có systemd user):** `install.sh` đã cài unit
`al-muse-tele.service` vào `~/.config/systemd/user`. Bật lên:

```sh
systemctl --user enable --now al-muse-tele.service
loginctl enable-linger $(whoami)   # de service song qua logout / reboot
```

Unit có `Restart=always`, `RestartSec=5` — bridge chết thì systemd
khởi động lại trong vài giây, reboot máy thì tự chạy lại.

**Máy Muse (runtime này — không có user bus, không có cron):**
`systemctl --user` không chạy được ở đây, `nohup` thì KHÔNG sống qua
lần thay máy ảo. Cơ chế dùng ở đây là watchdog của Muse: một hook
kiểm tra `health.json` mỗi 60s, health cũ hơn 180s thì đánh thức agent
chạy `sh service/ensure_running.sh` để khởi động lại bridge. Hook này
do runtime quản lý nên tự nó sống qua lần thay máy ảo. Xem script ở
`~/hooks/scripts/al-muse-tele-bridge-watch.sh` (máy leader).

**Giới hạn thật:** khởi động lại không tức thì — sau khi máy ảo bị thay
hoặc bridge chết, bridge trở lại trong vòng vài phút (hook phát hiện
sau tối đa ~3 phút + thời gian agent chạy `ensure_running.sh`), không
phải vài giây như systemd. Trong khoảng đó task gửi tới sẽ bị trễ, không
bị mất: thẻ task vẫn nằm trong group/outbox, bridge lên lại sẽ xử lý.

Kiểm tra bằng tay bất cứ lúc nào:

```sh
sh service/ensure_running.sh   # exit 0 = bridge dang chay, 1 = vua khoi dong lai, 2 = khong khoi dong duoc
```

Hoặc bấm **Kiểm tra bridge** trong Space của Muse đó.
