#!/usr/bin/env bash
# End-to-end smoke test: spins up the backend, resolves a media URL,
# streams the media, verifies the file is real, then tears down.
#
# Usage:
#   scripts/smoke-test.sh                       # uses built-in default URL
#   scripts/smoke-test.sh <url>                 # arbitrary Instagram / TikTok URL
#   npm run smoke:backend -- <url>              # via npm (note the `--`)
set -euo pipefail

DEFAULT_URL="https://www.instagram.com/share/K_rUZ5yP6"
TEST_URL="${1:-$DEFAULT_URL}"

PORT=8999
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="$ROOT/backend"
SERVER_PID=""
OUTFILE=""

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

pass() { echo -e "${GREEN}  PASS${NC} $1"; }
fail() { echo -e "${RED}  FAIL${NC} $1"; exit 1; }
warn() { echo -e "${YELLOW}  WARN${NC} $1"; }
step() { echo -e "${CYAN}==> $1${NC}"; }

cleanup() {
    [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "  URL: $TEST_URL"

# ── 1. start server ──────────────────────────────────────────────────────────
step "Starting backend (port $PORT)..."
cd "$BACKEND"
uv run fastapi dev src/api/main.py --port "$PORT" > /tmp/edsmoke.log 2>&1 &
SERVER_PID=$!

for i in $(seq 20); do
    sleep 1
    curl -sf "http://127.0.0.1:$PORT/api/v1/health" > /dev/null 2>&1 && break
    [ "$i" -eq 20 ] && { echo "Server did not start in time:"; cat /tmp/edsmoke.log; exit 1; }
done
pass "server healthy"

# ── 2. resolve ───────────────────────────────────────────────────────────────
step "Resolving media URL..."
RESOLVE_FILE=$(mktemp)
RESOLVE_CODE=$(curl -s -o "$RESOLVE_FILE" -w "%{http_code}" \
    -X POST "http://127.0.0.1:$PORT/api/v1/downloads/resolve" \
    -H "Content-Type: application/json" \
    -d "{\"url\":\"$TEST_URL\"}")

if [ "$RESOLVE_CODE" != "200" ]; then
    echo "  response:"
    cat "$RESOLVE_FILE"; echo
    rm -f "$RESOLVE_FILE"
    fail "resolve returned HTTP $RESOLVE_CODE"
fi

RESOLVE_JSON=$(cat "$RESOLVE_FILE")
rm -f "$RESOLVE_FILE"

PLATFORM=$(echo "$RESOLVE_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['platform'])")
STRATEGY=$(echo "$RESOLVE_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['strategy'])")
N_ITEMS=$(echo "$RESOLVE_JSON"  | python3 -c "import sys,json; print(len(json.load(sys.stdin)['items']))")
KIND=$(echo "$RESOLVE_JSON"     | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['kind'])")
EXT=$(echo "$RESOLVE_JSON"      | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['formats'][0]['ext'])")
CDN_URL=$(echo "$RESOLVE_JSON"  | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['formats'][0]['url'])")

echo "  platform : $PLATFORM"
echo "  strategy : $STRATEGY"
echo "  items    : $N_ITEMS"
echo "  kind     : $KIND"
echo "  ext      : $EXT"
echo "  cdn_url  : ${CDN_URL:0:90}..."
[ -n "$CDN_URL" ] || fail "empty CDN URL in response"
pass "resolve"

# ── 3. stream ────────────────────────────────────────────────────────────────
step "Streaming media..."
OUTFILE="$ROOT/smoke_test_output.$EXT"
rm -f "$OUTFILE"

ENCODED=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=''))" "$CDN_URL")
HTTP_CODE=$(curl -s -o "$OUTFILE" -w "%{http_code}" \
    "http://127.0.0.1:$PORT/api/v1/downloads/stream?url=${ENCODED}&filename=smoke_test_output.$EXT")
SIZE=$(stat -c%s "$OUTFILE")

echo "  http_code : $HTTP_CODE"
echo "  file_size : $SIZE bytes"
echo "  saved_to  : $OUTFILE"

if [ "$HTTP_CODE" != "200" ] && [ "$HTTP_CODE" != "206" ]; then
    echo "  response body:"
    cat "$OUTFILE"; echo
    fail "stream returned HTTP $HTTP_CODE"
fi
[ "$SIZE" -gt 1024 ] || fail "file suspiciously small ($SIZE bytes) — likely an error body"
pass "stream ($SIZE bytes)"

# ── 4. verify file matches declared kind ─────────────────────────────────────
step "Verifying file..."
FILE_TYPE=$(file "$OUTFILE")
echo "  $FILE_TYPE"

case "$KIND" in
    image)
        echo "$FILE_TYPE" | grep -qiE "image|JPEG|PNG|HEIC|HEIF|WebP|GIF" \
            || fail "declared kind=image but file does not look like one"
        ;;
    video)
        echo "$FILE_TYPE" | grep -qiE "ISO Media|MP4|WebM|Matroska|QuickTime|MPEG" \
            || fail "declared kind=video but file does not look like one"
        ;;
    audio)
        echo "$FILE_TYPE" | grep -qiE "Audio|MP3|AAC|Ogg|FLAC" \
            || fail "declared kind=audio but file does not look like one"
        ;;
    *)
        warn "unknown kind '$KIND' — skipping type verification"
        ;;
esac
pass "file is a valid $KIND"

echo ""
echo -e "${GREEN}All checks passed.${NC}"
echo "Output kept at: $OUTFILE"
