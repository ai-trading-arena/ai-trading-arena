#!/usr/bin/env bash
# Download the whale bot's data (insider-data release) into data/insiders/. Used by workflows.
# Never fails the job: the nightly replaces release files with `gh release upload --clobber`, which deletes a file
# and uploads it again, so a tick that downloads in that moment can find prices.tar.gz missing or cut short
# (architecture review, Dec 24). So it tries up to 3 times, checks the tarball before using it, unpacks into a
# fresh folder and only then swaps it in. If every try fails, whatever was already in data/insiders stays as it
# was (nothing, on a fresh checkout), and Whale Watcher waits for a later update instead of trading blind.
#
# The 83 MB price tarball is fetched only when it changed (efficiency scan E3, Dec 24). Its release asset's id and
# upload time make a version key; after unpacking, the key is written to data/insiders/prices.asset. When the
# workflow's cache step has already put back price files for the current key (actions/cache, key
# insider-prices-<key>), only the small .csv.gz files are downloaded. The key comes from INSIDER_ASSET_KEY (the
# workflow's own lookup) or, without it, from one read of the release here; if it can't be read, the full download
# runs as before.
#
#   scripts/get_insider_data.sh              (env: GH_TOKEN and GITHUB_REPOSITORY for gh; INSIDER_ASSET_KEY optional)
#   scripts/get_insider_data.sh --asset-key  print the current key (nothing if it can't be read); always exits 0
#
# The token goes to gh only, never to tar or anything else this script runs (security scan L3).
set -uo pipefail
token="${GH_TOKEN:-}"
unset GH_TOKEN GITHUB_TOKEN
ghr() {
  if [ -n "$token" ]; then GH_TOKEN="$token" gh "$@"; else gh "$@"; fi
}
# "<asset id>-<updated_at>" of prices.tar.gz, made safe for a cache key; empty when it can't be read.
asset_key() {
  local k
  k=$(ghr api "repos/$GITHUB_REPOSITORY/releases/tags/insider-data" \
        --jq '.assets[] | select(.name == "prices.tar.gz") | "\(.id)-\(.updated_at)"' 2>/dev/null | head -n 1) || k=""
  k=$(printf '%s' "$k" | tr ':' '-')
  case "$k" in ''|*[!A-Za-z0-9._-]*) k="";; esac
  printf '%s' "$k"
}
if [ "${1:-}" = --asset-key ]; then
  asset_key; echo; exit 0
fi

dest=data/insiders
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tries=${INSIDER_TRIES:-3}
key="${INSIDER_ASSET_KEY-$(asset_key)}"
case "$key" in *[!A-Za-z0-9._-]*) key="";; esac

# Price files already here for this exact release asset (put back by the cache step): fetch the small files only.
if [ -n "$key" ] && [ "$(cat "$dest/prices.asset" 2>/dev/null)" = "$key" ] \
   && [ -n "$(ls -A "$dest/prices" 2>/dev/null)" ]; then
  for i in $(seq 1 "$tries"); do
    rm -rf "$tmp/dl"; mkdir -p "$tmp/dl"
    if ghr release download insider-data -R "$GITHUB_REPOSITORY" -D "$tmp/dl" --clobber -p '*.csv.gz' 2>"$tmp/err"; then
      cp -f "$tmp/dl"/* "$dest"/ 2>/dev/null || true
      echo "insider data ready: $(ls "$dest/prices" | wc -l) price files (unchanged release asset, from the cache; no tarball download)"
      exit 0
    fi
    echo "insider filings try $i of $tries: download failed: $(head -n 1 "$tmp/err" | cut -c 1-160)"
    [ "$i" = "$tries" ] || sleep $((i * ${INSIDER_RETRY_SLEEP:-10}))
  done
  echo "::warning::insider filings didn't download: keeping what was already here (price files from the cache)"
  exit 0
fi

ok=0
for i in $(seq 1 "$tries"); do
  rm -rf "$tmp/dl" "$tmp/x"
  mkdir -p "$tmp/dl" "$tmp/x"
  if ! ghr release download insider-data -R "$GITHUB_REPOSITORY" -D "$tmp/dl" --clobber 2>"$tmp/err"; then
    if grep -qi "release not found" "$tmp/err"; then
      echo "no insider-data release yet: Whale Watcher will hold SPY"
      exit 0
    fi
    why="download failed: $(head -n 1 "$tmp/err" | cut -c 1-160)"
  elif [ ! -s "$tmp/dl/prices.tar.gz" ]; then
    why="prices.tar.gz missing (being replaced?)"
  elif ! tar xzf "$tmp/dl/prices.tar.gz" -C "$tmp/x" || [ ! -d "$tmp/x/prices" ]; then
    why="prices.tar.gz did not unpack"
  else
    ok=1
    break
  fi
  echo "insider data try $i of $tries: $why"
  [ "$i" = "$tries" ] || sleep $((i * ${INSIDER_RETRY_SLEEP:-10}))
done
if [ "$ok" != 1 ]; then
  echo "::warning::insider data didn't download ($why): keeping what was already here; Whale Watcher waits if it has nothing"
  exit 0
fi
# Swap in the new copy: the files first (not the tarball itself: it is unpacked), then the price folder in one move.
rm -f "$tmp/dl/prices.tar.gz" "$dest/prices.tar.gz" "$dest/prices.asset"
cp -f "$tmp/dl"/* "$dest"/ 2>/dev/null || true
for extra in "$tmp/x"/*; do
  name=$(basename "$extra")
  [ "$name" = prices ] && continue
  rm -rf "${dest:?}/$name" && mv "$extra" "$dest/$name"
done
rm -rf "$dest/prices.old"
[ -d "$dest/prices" ] && mv "$dest/prices" "$dest/prices.old"
mv "$tmp/x/prices" "$dest/prices"
rm -rf "$dest/prices.old"
# The version these price files came from, for the cache (only when it was read before the download).
if [ -n "$key" ]; then printf '%s\n' "$key" > "$dest/prices.asset"; fi
echo "insider data ready: $(ls "$dest/prices" | wc -l) price files"
