#!/usr/bin/env bash
# Download a single fanqienovel book via the Tomato-Novel-Downloader Web API.
# Everything (start server -> login -> create job -> poll -> stop) runs in ONE
# command, because the sandbox recycles long-lived background processes between
# agent turns. Prints the path to the downloaded .epub on success.
#
# Usage:
#   bash download_book.sh <book_id> [out_dir]
#
# Env overrides:
#   TND_BINARY   path to the TomatoNovelDownloader binary (skips download)
#   TND_VERSION  release tag to fetch when binary is missing (default: latest)
#   TND_PASSWORD Web UI password (default: tomato123)
set -u

BOOKID="${1:?book_id required}"
OUTDIR="${2:-$PWD/tnd_work}"
PW="${TND_PASSWORD:-tomato123}"
ADDR="127.0.0.1:18423"
BASE="http://$ADDR"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="${TND_BINARY:-}"

mkdir -p "$OUTDIR"
DATADIR="$OUTDIR/data"
LOG="$OUTDIR/server.log"
JAR="$(mktemp -t tnd_cookies.XXXXXX)"

# ---- resolve / fetch binary ----
if [ -z "$BIN" ]; then
  for cand in "$SCRIPT_DIR/bin/tnd" "$SCRIPT_DIR/bin/TomatoNovelDownloader" "$HOME/.workbuddy-ai/skills/tomato-novel-renamer/bin/tnd"; do
    [ -x "$cand" ] && BIN="$cand" && break
  done
fi
if [ -z "$BIN" ]; then
  echo "[download] no local binary; fetching from GitHub releases..." >&2
  OS=$(uname -s); ARCH=$(uname -m)
  case "$OS" in
    Darwin) POS="macOS" ;; Linux) POS="Linux" ;; MINGW*|CYGWIN*|MSYS*) POS="Windows" ;;
    *) echo "unsupported OS: $OS" >&2; exit 1 ;;
  esac
  case "$ARCH" in
    arm64|aarch64) PA="arm64" ;; x86_64|amd64) PA="amd64" ;;
    *) echo "unsupported arch: $ARCH" >&2; exit 1 ;;
  esac
  VER="${TND_VERSION:-latest}"
  if [ "$VER" = "latest" ]; then
    VER=$(curl -sL -m 25 -o /dev/null -w '%{url_effective}' "https://github.com/zhongbai2333/Tomato-Novel-Downloader/releases/latest" 2>/dev/null | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+$' | head -1)
    [ -z "$VER" ] && VER="v2.4.13"
  fi
  ASSET="TomatoNovelDownloader-${POS}_${PA}-${VER}"
  URL="https://github.com/zhongbai2333/Tomato-Novel-Downloader/releases/download/${VER}/${ASSET}"
  mkdir -p "$SCRIPT_DIR/bin"
  if curl -sL -m 120 "$URL" -o "$SCRIPT_DIR/bin/tnd"; then
    chmod +x "$SCRIPT_DIR/bin/tnd"
    BIN="$SCRIPT_DIR/bin/tnd"
  else
    echo "ERROR: failed to download $URL (offline?). Set TND_BINARY to a local binary." >&2
    rm -f "$SCRIPT_DIR/bin/tnd"
    exit 1
  fi
fi
echo "[using binary] $BIN" >&2

# ---- start server ----
"$BIN" --server --data-dir "$DATADIR" --password "$PW" > "$LOG" 2>&1 &
SRV=$!
for i in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w "%{http_code}" -m 2 "$BASE/" || true)
  [ "$code" = "200" ] && break
  sleep 0.5
done

# ---- login ----
curl -s -c "$JAR" -X POST "$BASE/api/login" -H 'Content-Type: application/json' \
  -d "{\"password\":\"$PW\"}" >/dev/null

# ---- create job ----
RESP=$(curl -s -b "$JAR" -X POST "$BASE/api/jobs" -H 'Content-Type: application/json' \
  -d "{\"book_id\":\"$BOOKID\",\"range_start\":null,\"range_end\":null}")
JOBID=$(printf '%s' "$RESP" | python3 -c "import sys,json;print(json.load(sys.stdin).get('id'))" 2>/dev/null)
echo "[job] $JOBID" >&2

# ---- poll ----
for i in $(seq 1 290); do
  J=$(curl -s -b "$JAR" "$BASE/api/jobs?id=$JOBID")
  read ST HASBN HASFMT <<< "$(printf '%s' "$J" | python3 -c "
import sys,json
d=json.load(sys.stdin); it=d['items'][0] if d.get('items') else {}
print(it.get('state','?'), 1 if it.get('book_name_options') else 0, 1 if it.get('format_options') else 0)
")"
  [ "$HASBN" = "1" ] && curl -s -b "$JAR" -X POST "$BASE/api/jobs/$JOBID/book_name" -H 'Content-Type: application/json' -d '{"value":null}' >/dev/null
  [ "$HASFMT" = "1" ] && curl -s -b "$JAR" -X POST "$BASE/api/jobs/$JOBID/format" -H 'Content-Type: application/json' -d '{"value":null}' >/dev/null
  if [ "$ST" = "done" ] || [ "$ST" = "failed" ] || [ "$ST" = "canceled" ]; then
    break
  fi
  sleep 2
done

# ---- find epub ----
EPUB=$(find "$OUTDIR" "$HOME" -iname '*.epub' -newermt '-30 minutes' -print 2>/dev/null | head -1)
kill $SRV 2>/dev/null
rm -f "$JAR"
if [ -n "$EPUB" ]; then
  echo "$EPUB"
else
  echo "ERROR: download finished (state=$ST) but no .epub found" >&2
  exit 1
fi
