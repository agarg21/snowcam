#!/usr/bin/env bash
# cold-days.sh DB REPO BRANCH: move days older than 21 days out of the live database (S8, snowcam/cold.py).
# Order matters: write the day file, push it, read it back from the pushed commit, and only then delete its rows.
# Any failure before the delete leaves the database as it was; a day already on the branch is deleted from that copy.
# Ordinary fast-forward pushes only. GH_TOKEN must be allowed to write there; GIT_BASE is for tests.
set -euo pipefail
db=$1 repo=$2 branch=$3
due=$(python -m snowcam.cold due "$db")
[ -n "$due" ] || { echo "cold: nothing due"; exit 0; }
base=${GIT_BASE:-"https://x-access-token:${GH_TOKEN}@github.com"}
url="$base/$repo.git"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
# a refused or unreachable repo fails here, so it is never mistaken for a missing branch
found=$(git ls-remote "$url" "refs/heads/$branch")
if [ -n "$found" ]; then
  # names only: old day files are fetched when one is needed
  git clone -q --depth 1 --filter=blob:none --no-checkout --single-branch -b "$branch" "$url" "$d/repo"
  git -C "$d/repo" read-tree HEAD
else
  git init -q -b "$branch" "$d/repo"
  git -C "$d/repo" remote add origin "$url"
fi
g() { git -C "$d/repo" -c user.name=snowcam-bot -c user.email=snowcam-bot@users.noreply.github.com "$@"; }
mkdir -p "$d/repo/days" "$d/back"
new=
for day in $due; do
  f="days/$day.db.gz"
  [ -z "$(g ls-files -- "$f")" ] || continue
  python -m snowcam.cold write "$db" "$day" "$d/repo/$f"
  g add -- "$f"
  new=1
done
if [ -n "$new" ]; then
  g commit -qm "cold days $(echo $due)"
  g push -q origin "HEAD:refs/heads/$branch"
fi
[ "$(git ls-remote "$url" "refs/heads/$branch" | cut -f1)" = "$(g rev-parse HEAD)" ] \
  || { echo "cold: $repo@$branch is not at our commit; nothing deleted" >&2; exit 1; }
back=()
for day in $due; do
  g show "HEAD:days/$day.db.gz" > "$d/back/$day.db.gz"
  back+=("$d/back/$day.db.gz")
done
# on a copy: a delete or vacuum cut short (step timeout) must not leave a half-written live database
cp "$db" "$db.cold"
python -m snowcam.cold prune "$db.cold" "${back[@]}"
mv "$db.cold" "$db"
