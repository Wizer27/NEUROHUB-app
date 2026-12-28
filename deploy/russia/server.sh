# Runs on the Russian server (sent there by setup.sh, which adds R2 and CONF above).
set -u
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
fail() { echo "ERROR: $*"; exit 1; }
APT="apt-get -y -qq -o DPkg::Lock::Timeout=180 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20"

echo "== server"
. /etc/os-release
echo "$PRETTY_NAME, $(nproc) cpu, $(free -m | awk '/Mem/{print $2}') MB, free disk $(df -h / | awk 'NR==2{print $4}')"
busy="$(ss -ltnpH '( sport = :80 or sport = :443 )' | grep -v caddy)"
[ -z "$busy" ] || fail "ports 80/443 are taken by another program: $busy"

echo "== link to the main server"
for n in 1 2 3 4 5 6; do
  curl -s -m 20 -o /dev/null -w "site %{http_code} %{size_download} bytes %{time_total}s\n" --resolve web.nexi.center:443:173.199.92.80 https://web.nexi.center/vendor/highlight.min.js
done
for n in 1 2 3; do
  curl -s -m 20 -o /dev/null -w "cloudflare %{http_code} %{size_download} bytes %{time_total}s\n" https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js
done
[ -z "$R2" ] || curl -s -m 20 -o /dev/null -w "storage %{http_code} %{time_total}s\n" "https://$R2.r2.cloudflarestorage.com/"

echo "== caddy"
if ! command -v caddy >/dev/null; then
  $APT update >/dev/null || echo "apt update had warnings"
  $APT install curl gnupg ca-certificates >/dev/null || fail "apt install"
  if curl -fsSL -m 20 https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg &&
     curl -fsSL -m 20 https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt -o /etc/apt/sources.list.d/caddy-stable.list; then
    chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
  else
    echo "official Caddy repository is unreachable, using the Ubuntu package"
    rm -f /etc/apt/sources.list.d/caddy-stable.list
  fi
  $APT update >/dev/null || echo "apt update had warnings"
  $APT install caddy >/dev/null
  if ! command -v caddy >/dev/null; then
    rm -f /etc/apt/sources.list.d/caddy-stable.list
    $APT update >/dev/null; $APT install caddy >/dev/null || fail "caddy was not installed"
  fi
fi
caddy version

echo "== config"
# Once the main server answers to origin.nexi.center, use that name: its certificate keeps renewing after the switch.
name=web.nexi.center
if curl -fs -m 15 -o /dev/null --resolve origin.nexi.center:443:173.199.92.80 https://origin.nexi.center/; then name=origin.nexi.center; fi
echo "main server name: $name"
new="$(mktemp)"
printf '%s' "$CONF" | base64 -d | sed -e "s/ORIGIN_NAME/$name/g" > "$new"
if [ -n "$R2" ]; then sed -i "s/R2_ACCOUNT_ID/$R2/g" "$new"
else
  # Keep the storage id from an earlier run.
  old="$(grep -oE '[0-9a-f]{32}\.r2' /etc/caddy/Caddyfile 2>/dev/null | head -1 | cut -d. -f1)"
  if [ -n "$old" ]; then sed -i "s/R2_ACCOUNT_ID/$old/g" "$new"; else echo "NOTE: no R2_ACCOUNT_ID, /media is not working yet"; fi
fi
caddy validate --adapter caddyfile --config "$new" >/tmp/veora-validate.log 2>&1 || { tail -5 /tmp/veora-validate.log; fail "bad config"; }
[ ! -f /etc/caddy/Caddyfile ] || cp -p /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.before-$(date +%Y%m%d-%H%M%S)"
install -m 644 "$new" /etc/caddy/Caddyfile; rm -f "$new"
if command -v ufw >/dev/null && ufw status | grep -q '^Status: active'; then ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; echo "firewall: opened 80 and 443"; fi
systemctl enable caddy >/dev/null 2>&1
systemctl restart caddy || { journalctl -u caddy -n 15 --no-pager; fail "caddy did not start"; }
sleep 2
systemctl is-active --quiet caddy || { journalctl -u caddy -n 15 --no-pager; fail "caddy stopped"; }
echo "caddy is running"

echo "== check"
echo "certificate rule: ours $(curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:5555/?domain=ru.nexi.center'), foreign $(curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:5555/?domain=example.com')"
dns="$(getent ahostsv4 ru.nexi.center | awk 'NR==1{print $1}')"
echo "ru.nexi.center points to: ${dns:-nowhere yet}"
if [ -n "$dns" ]; then
  for p in / /js/app.js /api/packs; do
    curl -s -m 60 -o /dev/null -w "https://ru.nexi.center$p %{http_code} %{size_download} bytes %{time_total}s\n" "https://ru.nexi.center$p"
  done
fi
echo "== done"
