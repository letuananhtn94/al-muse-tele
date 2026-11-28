#!/bin/sh
# Cai dat AL Muse Tele bridge tren may cua Muse. Chay lai duoc nhieu lan.
# Lam gi:
#  1. Kiem tra python3, .env, cau hinh (chay --self-test, khong can mang).
#  2. Tao thu muc data/, dat quyen .env 600.
#  3. Cai systemd user unit, daemon-reload, enable + start.
#  4. Neu khong co systemd user, chay nen bang nohup (fallback, se mat khi VM doi).
# Sau khi VM bi thay the: mo Space "AL Muse Tele" len (Space se goi
# ensure_running.sh), hoac chay lai file nay. Chi enable systemd thoi thi
# CHUA du de khang dinh la tu khoi dong lai duoc — phai kiem chung sau khi
# thay VM (xem SKILL.md muc Kiem chung).
set -eu
DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$DIR"

command -v python3 >/dev/null || { echo "Thieu python3"; exit 1; }
[ -f "$DIR/.env" ] || { echo "Chua co $DIR/.env — copy tu .env.example roi dien token."; exit 1; }
chmod 600 "$DIR/.env"
mkdir -p "$DIR/data"

python3 "$DIR/muse_tele_bridge.py" --self-test
python3 -m py_compile "$DIR/muse_tele_bridge.py" "$DIR/protocol.py" "$DIR/config.py" "$DIR/queue.py" "$DIR/received.py"
python3 -m unittest -v 2>&1 | tail -5

UNIT_DIR="$HOME/.config/systemd/user"
mkdir -p "$UNIT_DIR"
cp "$DIR/al-muse-tele.service" "$UNIT_DIR/al-muse-tele.service"

if command -v systemctl >/dev/null && systemctl --user daemon-reload 2>/dev/null; then
  systemctl --user enable al-muse-tele.service
  systemctl --user restart al-muse-tele.service
  sleep 2
  systemctl --user status al-muse-tele.service --no-pager || true
  echo "Da cai systemd user service. Kiem tra health:"
  sleep 3
  cat "$DIR/data/health.json" 2>/dev/null || echo "(chua co health.json — doi bridge poll xong)"
else
  echo "Khong co systemd user — chay fallback bang nohup."
  nohup python3 "$DIR/muse_tele_bridge.py" >> "$DIR/data/bridge.log" 2>&1 &
  echo "Bridge PID: $!"
fi
echo "Xong. Gui /ping cho bot cua ban de thu."
