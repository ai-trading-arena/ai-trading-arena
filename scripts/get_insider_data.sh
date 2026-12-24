#!/usr/bin/env bash
# Download the whale bot's data (insider-data release) into data/insiders/. Used by workflows.
# Never fails the job: the nightly replaces release files with `gh release upload --clobber`, which deletes a file
# and uploads it again, so a tick that downloads in that moment can find prices.tar.gz missing or cut short
# (architecture review, Dec 24). So it tries up to 3 times, checks the tarball before using it, unpacks into a
# fresh folder and only then swaps it in. If every try fails, whatever was already in data/insiders stays as it
# was (nothing, on a fresh checkout), and Whale Watcher waits for a later update instead of trading blind.
set -uo pipefail
dest=data/insiders
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tries=${INSIDER_TRIES:-3}
ok=0
for i in $(seq 1 "$tries"); do
  rm -rf "$tmp/dl" "$tmp/x"
  mkdir -p "$tmp/dl" "$tmp/x"
  if ! gh release download insider-data -R "$GITHUB_REPOSITORY" -D "$tmp/dl" --clobber 2>"$tmp/err"; then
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
# Swap in the new copy: the files first, then the unpacked price folder in one move.
cp -f "$tmp/dl"/* "$dest"/
for extra in "$tmp/x"/*; do
  name=$(basename "$extra")
  [ "$name" = prices ] && continue
  rm -rf "${dest:?}/$name" && mv "$extra" "$dest/$name"
done
rm -rf "$dest/prices.old"
[ -d "$dest/prices" ] && mv "$dest/prices" "$dest/prices.old"
mv "$tmp/x/prices" "$dest/prices"
rm -rf "$dest/prices.old"
echo "insider data ready: $(ls "$dest/prices" | wc -l) price files"
