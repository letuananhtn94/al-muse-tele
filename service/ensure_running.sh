#!/bin/sh
# Kiem tra bridge co song khong, chet thi khoi dong lai. Space goi file nay
# moi khi mo dashboard, va lich kiem tra dinh ky (cron) goi file nay.
# Tra ve 0 neu bridge dang chay, 1 neu vua khoi dong lai, 2 neu khong khoi dong duoc.
set -u
DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
# Thu muc data/ co the chua co (vd sau khi thay may ao, hoac sau khi
# don dep test) — phai tao truoc khi ghi bridge.log, neu khong lenh
# nohup ... >> data/bridge.log se chet ngay voi loi
# "cannot create .../bridge.log: Directory nonexistent" va bridge
# khong bao gio khoi dong duoc.
mkdir -p "$DIR/data"
HEALTH="$DIR/data/health.json"
NOW=$(date +%s)

is_fresh() {
  [ -f "$HEALTH" ] || return 1
  TS=$(python3 -c "import json,sys; print(json.load(open('$HEALTH')).get('checked_at',0))" 2>/dev/null || echo 0)
  [ $((NOW - TS)) -lt 120 ]
}

# Chi tin health khi co tien trinh bridge that su song: health moi van
# co the la file cu de lai sau khi bridge vua chet (vd vua kill xong) —
# chi nhin health thi se bao "dang chay" trong khi khong con tien trinh nao.
is_running() {
  pgrep -f "muse_tele_bridge.py" >/dev/null 2>&1
}

if is_fresh && is_running; then
  echo "bridge dang chay (health moi $((NOW - $(python3 -c "import json; print(json.load(open('$HEALTH')).get('checked_at',0))"))) giay truoc)"
  exit 0
fi

echo "bridge khong tuoi / khong co health — khoi dong lai..."
if command -v systemctl >/dev/null && systemctl --user restart al-muse-tele.service 2>/dev/null; then
  sleep 5
  is_fresh && is_running && { echo "da khoi dong lai bang systemd"; exit 1; }
fi
# Fallback: chay nen truc tiep (se mat khi VM doi, nhung cuu duoc phien nay).
nohup python3 "$DIR/muse_tele_bridge.py" >> "$DIR/data/bridge.log" 2>&1 &
sleep 5
is_fresh && is_running && { echo "da khoi dong lai bang nohup (PID $!)"; exit 1; }
echo "KHONG khoi dong duoc bridge — xem $DIR/data/bridge.log"
exit 2
