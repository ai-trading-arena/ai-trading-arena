#!/usr/bin/env bash
# Replace one release asset with almost no window where it is missing (backlog: insider asset upload without a gap).
#   scripts/swap_release_asset.sh <release tag> <file>
# `gh release upload --clobber` deletes the old asset first and then uploads, so a tick that downloads during the
# upload finds the file missing. Here the new file goes up under a temporary name first; only then is the old asset
# deleted and the new one renamed, two quick API calls back to back. Needs GH_TOKEN and GITHUB_REPOSITORY.
set -euo pipefail
tag="$1"; file="$2"; name="$(basename "$file")"; tmpname="${name}.next-${GITHUB_RUN_ID:-local}"
repo="${GITHUB_REPOSITORY:?}"
case "$tag$name" in *[!A-Za-z0-9._-]*) echo "unsafe tag or file name" >&2; exit 2;; esac
tmpdir="$(mktemp -d)"; trap 'rm -rf "$tmpdir"' EXIT
cp "$file" "$tmpdir/$tmpname"
asset_id() {   # id of the asset called $1 on the release, empty if none
  gh api "repos/$repo/releases/tags/$tag" --jq ".assets[] | select(.name == \"$1\") | .id" | head -n 1
}
stale="$(asset_id "$tmpname")"; [ -n "$stale" ] && gh api -X DELETE "repos/$repo/releases/assets/$stale" >/dev/null
gh release upload "$tag" "$tmpdir/$tmpname" -R "$repo"
new="$(asset_id "$tmpname")"
[ -n "$new" ] || { echo "upload of $tmpname not found on $tag" >&2; exit 1; }
old="$(asset_id "$name")"
[ -n "$old" ] && gh api -X DELETE "repos/$repo/releases/assets/$old" >/dev/null
gh api -X PATCH "repos/$repo/releases/assets/$new" -f name="$name" >/dev/null
echo "replaced $name on $tag"
