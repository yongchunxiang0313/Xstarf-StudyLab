#!/usr/bin/env bash
# Live security checks against a running server-edition instance (development or staging only:
# it creates failed sign-in attempts and short-lived helper containers, and removes the attempts
# it created afterwards). Never run against production.
#
#   tests/server/security-checks.sh            (instance from STUDYLAB_INSTANCE, default primary)
#
# Simulates the Project 01 gateway by connecting to the loopback port the way a host-level
# reverse proxy does, and untrusted peers by attaching throwaway containers to the instance's
# networks.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infrastructure/operations/common.sh"
B="http://${STUDYLAB_BIND_ADDRESS:-127.0.0.1}:${STUDYLAB_SERVER_PORT:-18520}"
API_IMAGE="$(compose config --images | grep '/api:' | head -1)"
WEB_IMAGE="$(compose config --images | grep '/web:' | head -1)"
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok   $*"; }
last_ip() { psql_q "SELECT ip_address FROM login_attempts WHERE email = '$1' ORDER BY created_at DESC LIMIT 1"; }
login_json() { printf '{"email":"%s","password":"wrong-password-123"}' "$1"; }
cleanup() { psql_q "DELETE FROM login_attempts WHERE email LIKE '%@secchk.example.com'" >/dev/null || true; }
trap cleanup EXIT
cleanup

# 1. The gateway's X-Forwarded-For is honoured; only its last (gateway-appended) entry counts.
curl -s -o /dev/null -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.7' \
  -d "$(login_json gw1@secchk.example.com)" "$B/api/v1/auth/login"
[ "$(last_ip gw1@secchk.example.com)" = 203.0.113.7 ] || fail "gateway client address not recorded: $(last_ip gw1@secchk.example.com)"
ok "gateway-reported client address recorded (203.0.113.7)"
curl -s -o /dev/null -H 'Content-Type: application/json' -H 'X-Forwarded-For: 6.6.6.6, 203.0.113.8' \
  -d "$(login_json gw2@secchk.example.com)" "$B/api/v1/auth/login"
[ "$(last_ip gw2@secchk.example.com)" = 203.0.113.8 ] || fail "client-supplied chain entry used: $(last_ip gw2@secchk.example.com)"
ok "client-supplied X-Forwarded-For entries ignored (recorded 203.0.113.8, not 6.6.6.6)"

# 2. An untrusted peer that reaches the web container directly cannot choose its address.
WEB_ID="$(compose ps -q web)"
WEB_PUBLIC_IP="$(docker inspect -f "{{(index .NetworkSettings.Networks \"$INSTANCE-public\").IPAddress}}" "$WEB_ID")"
peer_ip="$(docker run --rm --network "$INSTANCE-public" --entrypoint sh "$WEB_IMAGE" -c \
  "wget -q -O /dev/null --header 'Content-Type: application/json' --header 'X-Forwarded-For: 198.51.100.66' \
   --post-data '$(login_json peer@secchk.example.com)' http://$WEB_PUBLIC_IP:8080/api/v1/auth/login 2>/dev/null; \
   ip -4 -o addr show eth0 | awk '{print \$4}' | cut -d/ -f1")"
recorded="$(last_ip peer@secchk.example.com)"
[ -n "$recorded" ] && [ "$recorded" != 198.51.100.66 ] && [ "$recorded" = "$peer_ip" ] \
  || fail "untrusted peer spoofed its address: recorded '$recorded', peer '$peer_ip'"
ok "untrusted peer on the web network recorded as itself ($recorded), spoofed header ignored"

# 3. A container on the internal backend network cannot spoof forwarded headers to the API.
docker run --rm --network "$INSTANCE-backend" --entrypoint python "$API_IMAGE" -c "
import urllib.request
req = urllib.request.Request('http://api:8000/api/v1/auth/login', data=b'$(login_json backend@secchk.example.com)',
    headers={'Content-Type': 'application/json', 'X-Forwarded-For': '198.51.100.99'})
try: urllib.request.urlopen(req, timeout=10)
except Exception: pass" >/dev/null
recorded="$(last_ip backend@secchk.example.com)"
[ -n "$recorded" ] && [ "$recorded" != 198.51.100.99 ] || fail "API accepted forwarded header from backend peer: '$recorded'"
ok "API ignores X-Forwarded-For from peers other than the web container (recorded $recorded)"

# 4. Per-IP throttling works behind the gateway and does not lump all clients together.
limit=50
for i in $(seq 1 "$limit"); do
  code="$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.50' \
    -d "$(login_json "t$((i % 5))@secchk.example.com")" "$B/api/v1/auth/login")"
  [ "$code" = 401 ] || fail "attempt $i from 203.0.113.50 returned $code before the limit"
done
code="$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.50' \
  -d "$(login_json fresh@secchk.example.com)" "$B/api/v1/auth/login")"
[ "$code" = 429 ] || fail "client 203.0.113.50 not throttled after $limit failures (got $code)"
code="$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.51' \
  -d "$(login_json other@secchk.example.com)" "$B/api/v1/auth/login")"
[ "$code" = 401 ] || fail "a different client was affected by another client's throttle (got $code)"
ok "per-IP throttle: 203.0.113.50 gets 429 after $limit failures; 203.0.113.51 is unaffected (401)"

# 5. Only the web container publishes a port, and only on the configured bind address.
for svc in postgres api worker; do
  ports="$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$(compose ps -q "$svc")")"
  [ "$ports" = "{}" ] || [ "$ports" = "null" ] || fail "$svc publishes ports: $ports"
done
web_ports="$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$WEB_ID")"
echo "$web_ports" | grep -q "\"HostIp\":\"${STUDYLAB_BIND_ADDRESS:-127.0.0.1}\"" || fail "web binding: $web_ports"
for net in backend edge; do
  [ "$(docker network inspect -f '{{.Internal}}' "$INSTANCE-$net")" = true ] || fail "$INSTANCE-$net is not internal"
done
ok "postgres/api/worker publish no ports; web bound to ${STUDYLAB_BIND_ADDRESS:-127.0.0.1}; backend and edge networks internal"

# 6. Cookie and request protections (unauthenticated checks).
[ "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H "Origin: $B" \
  -d '{"email":"new@secchk.example.com","password":"long-enough-password"}' "$B/api/v1/auth/register")" = 403 ] \
  || fail "registration is open"
ok "registration closed"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$B/api/docs")" = 404 ] || fail "API docs exposed"
ok "API documentation not exposed in production"
echo "SECURITY CHECKS PASSED"
