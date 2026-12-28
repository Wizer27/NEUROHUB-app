#!/bin/bash
# Готовит основной сервер к работе с российским. Запускать на Маке, VPN можно не выключать: bash setup-main.sh
# Сохраняет копию Caddyfile и возвращает её, если сайт перестал отвечать. Можно запускать повторно.
RU="${1:-194.87.86.217}"
IP="${2:-173.199.92.80}"
DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$HOME/veora-main.log"
echo "Основной сервер $IP. Спросит пароль root: вставь его (Cmd+V) и нажми Enter, символы не видны."
{ printf 'RU=%q\n' "$RU"; cat "$DIR/main-server.sh"; } |
  ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=10 "root@$IP" \
    'cat > /root/veora-main.sh && bash /root/veora-main.sh; r=$?; rm -f /root/veora-main.sh; exit $r' 2>&1 | tee "$LOG"
code=${PIPESTATUS[1]}
echo
if [ "$code" = 0 ]; then echo "ГОТОВО. Напиши Claude «готово»."; else echo "НЕ ПОЛУЧИЛОСЬ (код $code). Напиши Claude, отчёт: $LOG"; fi
exit "$code"
