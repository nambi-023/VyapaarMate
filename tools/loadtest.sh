#!/usr/bin/env bash
# Small HTTP load check for the local API (M9). Uses ApacheBench (`ab`).
#
#   VM_URL=http://127.0.0.1:8601 VM_EMAIL=owner@local VM_PASSWORD=... tools/loadtest.sh
#
# It signs in once, then sends GET requests only. It does not write data.
set -u
URL="${VM_URL:-http://127.0.0.1:8600}"
EMAIL="${VM_EMAIL:?set VM_EMAIL}"
PASSWORD="${VM_PASSWORD:?set VM_PASSWORD}"
REQUESTS="${VM_REQUESTS:-200}"
CONCURRENCY="${VM_CONCURRENCY:-10}"
JAR="$(mktemp)"

status=$(curl -s -c "$JAR" -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" \
  -o /dev/null -w "%{http_code}" "$URL/api/v1/auth/login")
echo "login: $status"
if [ "$status" != "200" ]; then
  echo "login failed; set VM_EMAIL and VM_PASSWORD"
  rm -f "$JAR"
  exit 1
fi
# The session cookie is HttpOnly, so curl writes the line as
# "#HttpOnly_127.0.0.1	FALSE	/	...	vm_session	<token>". Strip that prefix,
# then skip the real comment lines.
COOKIE=$(awk -F'\t' '
  { if ($1 ~ /^#HttpOnly_/) $1 = substr($1, 11); if ($1 ~ /^#/) next }
  NF>=7 && $6!="" {print $6"="$7}
' "$JAR" | paste -sd'; ')
rm -f "$JAR"
if [ -z "$COOKIE" ]; then
  echo "no session cookie in the login response"
  exit 1
fi
echo "cookie: ${COOKIE%%=*}"

run() {
  echo "--- $1 ($REQUESTS requests, $CONCURRENCY concurrent)"
  shift
  local out
  out=$(ab -n "$REQUESTS" -c "$CONCURRENCY" "$@" 2>&1)
  echo "$out" | grep -E "Complete requests|Failed requests|Non-2xx|Requests per second|Time per request|^ +50%|^ +99%"
  # A 401 or 500 is not a load result; say so instead of reporting the timing.
  if echo "$out" | grep -qE "Non-2xx responses: +[1-9]"; then
    echo "FAIL: the test received non-2xx responses"
    return 1
  fi
}

run "GET /api/v1/products with a session" -H "Cookie: $COOKIE" "$URL/api/v1/products"
run "GET /api/v1/health (public)" "$URL/api/v1/health"
