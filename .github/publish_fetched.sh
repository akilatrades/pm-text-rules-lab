#!/usr/bin/env bash
# Append files in $2 to branch $1 (never overwrite history); retry on races.
set -euo pipefail
branch="$1"; src="$2"
[ -d "$src" ] && [ -n "$(ls -A "$src")" ] || { echo "nothing to publish"; exit 0; }
url="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
for attempt in 1 2 3 4 5; do
  rm -rf /tmp/pub && mkdir /tmp/pub
  if git ls-remote --exit-code --heads "$url" "$branch" >/dev/null; then
    git clone -q --depth 1 --branch "$branch" "$url" /tmp/pub
  else
    git -C /tmp/pub init -q -b "$branch" && git -C /tmp/pub remote add origin "$url"
  fi
  cp -r "$src"/. /tmp/pub/
  cd /tmp/pub
  git config user.name "fetch-public" && git config user.email "actions@users.noreply.github.com"
  git add -A && git commit -qm "fetch $(date -u +%FT%TZ)" || exit 0
  if git push -q origin "HEAD:$branch"; then exit 0; fi
  cd - >/dev/null; sleep $((attempt * 7))
done
exit 1
