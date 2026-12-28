# Runs on the main server (sent there by setup-main.sh, which adds RU above).
set -u
CF=/etc/caddy/Caddyfile
fail() { echo "ERROR: $*"; exit 1; }
[ -f "$CF" ] || fail "no $CF"
echo "== caddy $(caddy version)"
caddy version | grep -Eq '^v?2\.([7-9]|[1-9][0-9])' || fail "Caddy 2.7 or newer is needed"
command -v python3 >/dev/null || fail "no python3"

new="$(mktemp)"
python3 - "$CF" "$RU" > "$new" <<'PY' || fail "the config looks different from what was expected, nothing changed"
import re, sys
s, ru = open(sys.argv[1]).read(), sys.argv[2]
def once(pattern, repl, text):
    text, n = re.subn(pattern, repl, text, flags=re.M)
    if n != 1: sys.exit(f"expected one match for {pattern!r}, found {n}")
    return text
if "origin.nexi.center" not in s:
    s = once(r"^[ \t]*web\.nexi\.center[ \t]*\{", "web.nexi.center, origin.nexi.center {", s)
if "{client_ip}" not in s:
    # Limits count the visitor, not the Russian server.
    s = once(r"^([ \t]*)header_up Host api\.nexi\.center[ \t]*$", r"\1header_up Host api.nexi.center\n\1header_up X-Forwarded-For {client_ip}", s)
if "{path}/index.html" not in s:
    # The pages for search engines (/claude-v-rossii/ ...) showed the home page.
    s = once(r"^([ \t]*)try_files \{path\} /index\.html[ \t]*$", r"\1try_files {path} {path}/index.html /index.html", s)
if "trusted_proxies" not in s:
    first = next((l.strip() for l in s.splitlines() if l.strip() and not l.strip().startswith("#")), "")
    if first == "{": sys.exit("a global options block already exists")
    s = "{\n\tservers {\n\t\ttrusted_proxies static " + ru + "\n\t}\n}\n\n" + s
sys.stdout.write(s)
PY
caddy validate --adapter caddyfile --config "$new" >/tmp/veora-validate.log 2>&1 || { rm -f "$new"; fail "the new config is not valid, nothing changed"; }

if cmp -s "$new" "$CF"; then echo "already set up"; rm -f "$new"; else
  bak="$CF.before-$(date +%Y%m%d-%H%M%S)"
  cp -p "$CF" "$bak"; echo "backup: $bak"
  cat "$new" > "$CF"; rm -f "$new"
  if ! systemctl reload caddy; then cat "$bak" > "$CF"; systemctl reload caddy; fail "reload failed, the old config is back"; fi
  sleep 2
  code="$(curl -s -m 20 -o /dev/null -w '%{http_code}' --resolve web.nexi.center:443:127.0.0.1 https://web.nexi.center/api/packs)"
  if [ "$code" != 200 ]; then cat "$bak" > "$CF"; systemctl reload caddy; fail "the site answered $code, the old config is back"; fi
  echo "config changed"
fi

echo "== check"
for n in $(seq 1 12); do
  code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' --resolve origin.nexi.center:443:127.0.0.1 https://origin.nexi.center/)"
  [ "$code" = 200 ] && break; sleep 5
done
echo "origin.nexi.center $code"
for p in / /js/app.js /api/packs /claude-v-rossii/; do
  curl -s -m 20 -o /dev/null -w "web.nexi.center$p %{http_code}\n" --resolve web.nexi.center:443:127.0.0.1 "https://web.nexi.center$p"
done
id="$( { grep -rhsE 'R2_ACCOUNT_ID' --include='*.env*' --include='*.service' /root /home /opt /srv /var/www /etc/systemd/system; cat /proc/[0-9]*/environ 2>/dev/null | tr '\0' '\n' | grep -a '^R2_ACCOUNT_ID='; } | grep -aoE '\b[0-9a-f]{32}\b' | sort -u | head -1)"
echo "storage account: ${id:-not found}"
[ "$code" = 200 ] || fail "origin.nexi.center does not answer yet"
echo "== done"
