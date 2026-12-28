#!/bin/bash
# Настраивает российский сервер Veora. Запускать на Маке: bash setup.sh
# Можно запускать повторно. Живой сайт (web.nexi.center) скрипт не трогает.
IP="${1:-194.87.86.217}"
DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$HOME/veora-setup.log"

echo "Настройка сервера $IP"
# Необязательно: bash setup.sh IP R2_ACCOUNT_ID — включает картинки и видео через этот сервер.
R2="${2:-}"
# setup-main.sh находит номер на основном сервере и пишет его в свой отчёт.
[ -n "$R2" ] || R2="$(sed -n 's/^storage account: \([0-9a-f]\{32\}\)$/\1/p' "$HOME/veora-main.log" 2>/dev/null | tail -1)"
R2="$(printf '%s' "$R2" | tr -d '[:space:]"' | sed 's/^R2_ACCOUNT_ID=//')"
if [ -n "$R2" ] && ! printf '%s' "$R2" | grep -Eq '^[0-9a-f]{32}$'; then
  echo "Не похоже на R2_ACCOUNT_ID (должно быть 32 символа 0-9 и a-f). Пропускаю, добавим потом."
  R2=""
fi

echo
echo ">>> ВЫКЛЮЧИ VPN. Жду, пока сервер станет доступен (до 15 минут)..."
ok=""
for _ in $(seq 1 180); do
  if nc -z -G 4 "$IP" 22 >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ -z "$ok" ]; then echo "Сервер так и не ответил. Проверь, что VPN выключен, и запусти ещё раз."; exit 1; fi
echo "Сервер виден. Сейчас спросит пароль root: вставь его и нажми Enter (символы не видны)."

# Everything the server has to do goes over one connection: one password prompt.
{
  printf 'R2=%q\n' "$R2"
  printf 'CONF=%q\n' "$(base64 < "$DIR/Caddyfile" | tr -d '\n')"
  cat "$DIR/server.sh"
} | ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15 -o ServerAliveInterval=10 \
      -o PubkeyAuthentication=no "root@$IP" 'cat > /root/veora-setup.sh && bash /root/veora-setup.sh; r=$?; rm -f /root/veora-setup.sh; exit $r' 2>&1 | tee "$LOG"
code=${PIPESTATUS[1]}

echo
if [ "$code" = 0 ]; then echo "ГОТОВО."; else echo "НЕ ПОЛУЧИЛОСЬ (код $code)."; fi
echo ">>> ВКЛЮЧАЙ VPN и напиши Claude «готово». Отчёт: $LOG"
printf '\a'
exit "$code"
