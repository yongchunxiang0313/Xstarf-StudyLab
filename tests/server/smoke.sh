#!/usr/bin/env bash
# End-to-end API smoke test of a server-edition instance through its web entry point
# (development or staging only: creates the accounts alice@example.com and bob@example.com).
#   tests/server/smoke.sh          (instance from STUDYLAB_INSTANCE / STUDYLAB_SERVER_PORT)
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infrastructure/operations/common.sh"
B="${B:-http://127.0.0.1:${STUDYLAB_SERVER_PORT:-18520}}"
FIX="$ROOT/tests/server/fixtures"
DIR="$(mktemp -d)"
trap 'rm -rf "$DIR"' EXIT
cp "$FIX"/* "$DIR/"
COMPOSE=(compose)
PW="${SMOKE_PASSWORD:-smoke-test-password-2}"
fail() { echo "FAIL: $*" >&2; exit 1; }
check() { [ "$2" = "$3" ] && echo "ok   $1 ($2)" || fail "$1: expected $3, got $2"; }

for u in alice bob; do
  printf '%s\n' "$PW" | "${COMPOSE[@]}" exec -T api python -m api.cli create-user "$u@example.com" --name "$u" >/dev/null 2>&1 || true
done

check "public registration closed" "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
  -d "{\"email\":\"eve@example.com\",\"password\":\"$PW\"}" -H "Origin: $B" "$B/api/v1/auth/register")" 403
check "anonymous workspace" "$(curl -s -o /dev/null -w '%{http_code}' "$B/api/v1/workspace")" 401

login() {  # prints "cookie csrf"
  local hdr body
  hdr="$(mktemp)"
  body="$(curl -s -D "$hdr" -H 'Content-Type: application/json' -H "Origin: $B" \
    -d "{\"email\":\"$1@example.com\",\"password\":\"$PW\"}" "$B/api/v1/auth/login")"
  grep -i '^set-cookie:' "$hdr" | grep -qi 'httponly' || fail "cookie not HttpOnly"
  grep -i '^set-cookie:' "$hdr" | grep -qi 'secure' || fail "cookie not Secure"
  printf '%s %s\n' "$(grep -i '^set-cookie:' "$hdr" | head -1 | sed -E 's/^[^:]+: *([^;]+);.*/\1/' | tr -d '\r')" \
    "$(printf '%s' "$body" | python3 -c 'import json,sys;print(json.load(sys.stdin)["csrfToken"])')"
  rm -f "$hdr"
}
read -r A_COOKIE A_CSRF < <(login alice)
read -r B_COOKIE B_CSRF < <(login bob)
echo "ok   login (HttpOnly, Secure cookie)"

A=(-s -H "Cookie: $A_COOKIE" -H "Origin: $B")
Bob=(-s -H "Cookie: $B_COOKIE" -H "Origin: $B")
check "write without CSRF token" "$(curl "${A[@]}" -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
  -d '{"name":"x"}' "$B/api/v1/courses")" 403
check "write from foreign origin" "$(curl -s -H "Cookie: $A_COOKIE" -H 'Origin: https://evil.example' -H "X-CSRF-Token: $A_CSRF" \
  -H 'Content-Type: application/json' -o /dev/null -w '%{http_code}' -d '{"name":"x"}' "$B/api/v1/courses")" 403

COURSE="$(curl "${A[@]}" -H "X-CSRF-Token: $A_CSRF" -H 'Content-Type: application/json' \
  -d '{"name":"Smoke Algorithms","code":"SMK 101"}' "$B/api/v1/courses" | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')"
echo "ok   course created $COURSE"

declare -A MAT
for f in notes.pdf notes.docx slides.pptx; do
  MAT[$f]="$(curl "${A[@]}" -H "X-CSRF-Token: $A_CSRF" -H 'Content-Type: application/octet-stream' \
    --data-binary "@$DIR/$f" "$B/api/v1/courses/$COURSE/materials/upload?filename=$f&title=$f" \
    | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')"
done
echo "ok   uploaded pdf, docx, pptx"

up() { curl "${A[@]}" -o /dev/null -w '%{http_code}' -H "X-CSRF-Token: $A_CSRF" -H 'Content-Type: application/octet-stream' \
  --data-binary "@$1" "$B/api/v1/courses/$COURSE/materials/upload?filename=$2"; }
printf '<script>alert(1)</script>' > "$DIR/page.html"
check "upload of .html rejected" "$(up "$DIR/page.html" page.html)" 415
check "HTML disguised as .pdf rejected" "$(up "$DIR/page.html" fake.pdf)" 422
head -c $((20 * 1024 * 1024 + 1)) /dev/zero | tr '\0' a > "$DIR/big.txt"
check "upload over 20 MB rejected" "$(up "$DIR/big.txt" big.txt)" 413

for _ in $(seq 1 30); do
  states="$(curl "${A[@]}" "$B/api/v1/workspace" | python3 -c '
import json,sys
ms = [m for m in json.load(sys.stdin)["materials"] if m.get("kind") == "file"]
print(" ".join("%s=%s:%s" % (m["fileName"], m["status"], m.get("extractedChars")) for m in ms))')"
  case "$states" in *pending*|*processing*) sleep 1 ;; *) break ;; esac
done
echo "     extraction: $states"
case "$states" in *failed*|*pending*|*processing*) fail "extraction incomplete" ;; esac

curl "${A[@]}" "$B/api/v1/materials/${MAT[notes.pdf]}" | python3 -c '
import json,sys
d=json.load(sys.stdin); locs=[c["locator"] for c in d["chunks"]]
assert "Dijkstra" in " ".join(c["text"] for c in d["chunks"]), d
print("ok   pdf chunks", locs)'
curl "${A[@]}" "$B/api/v1/materials/${MAT[slides.pptx]}" | python3 -c '
import json,sys
d=json.load(sys.stdin); print("ok   pptx chunks", [c["locator"] for c in d["chunks"]])'
curl "${A[@]}" -H "X-CSRF-Token: $A_CSRF" -H 'Content-Type: application/json' -d '{"topic":"Sorting"}' \
  "$B/api/v1/materials/${MAT[notes.docx]}/candidates" | python3 -c '
import json,sys
c=json.load(sys.stdin); assert isinstance(c,list) and len(c)>=2, c
print("ok   candidates from docx:", len(c), [x["sourceLocator"] for x in c])'

hdr="$(mktemp)"
curl "${A[@]}" -D "$hdr" -o "$DIR/download.pdf" "$B/api/v1/materials/${MAT[notes.pdf]}/file"
cmp -s "$DIR/download.pdf" "$DIR/notes.pdf" || fail "downloaded file differs"
grep -qi '^content-disposition: attachment' "$hdr" || fail "download not attachment"
grep -qi '^content-type: application/octet-stream' "$hdr" || fail "download content type"
grep -qi "^content-security-policy: default-src 'none'; sandbox" "$hdr" || fail "download not sandboxed"
rm -f "$hdr"
echo "ok   original file download is byte-identical, attachment, sandboxed"

check "bob reads alice material" "$(curl "${Bob[@]}" -o /dev/null -w '%{http_code}' "$B/api/v1/materials/${MAT[notes.pdf]}")" 404
check "bob downloads alice file" "$(curl "${Bob[@]}" -o /dev/null -w '%{http_code}' "$B/api/v1/materials/${MAT[notes.pdf]}/file")" 404
check "bob deletes alice course" "$(curl "${Bob[@]}" -H "X-CSRF-Token: $B_CSRF" -X DELETE -o /dev/null -w '%{http_code}' "$B/api/v1/courses/$COURSE")" 404
check "bob workspace empty" "$(curl "${Bob[@]}" "$B/api/v1/workspace" | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["courses"]))')" 0

curl "${A[@]}" -o "$DIR/export.json" "$B/api/v1/backup/export"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));assert d["version"]==1 and len(d["materials"])>=3;print("ok   export: %d courses, %d materials"%(len(d["courses"]),len(d["materials"])))' "$DIR/export.json"

check "api docs hidden in production" "$(curl -s -o /dev/null -w '%{http_code}' "$B/api/docs")" 404
check "readiness" "$(curl -s -o /dev/null -w '%{http_code}' "$B/api/health/ready")" 200
echo "SMOKE PASSED"
