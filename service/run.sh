#!/bin/sh
# Chay bridge o foreground (systemd goi file nay). Khong can venv.
set -eu
DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$DIR"
exec python3 "$DIR/muse_tele_bridge.py" "$@"
