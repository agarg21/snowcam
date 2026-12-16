#!/usr/bin/env bash
# publish-feed.sh FILE REPO BRANCH: commit FILE as conditions.json on BRANCH of REPO (fast-forward only;
# creates the branch when it does not exist). GH_TOKEN must be allowed to write there.
# GIT_BASE is for tests (a local directory of bare repos).
set -euo pipefail
file=$1 repo=$2 branch=$3
base=${GIT_BASE:-"https://x-access-token:${GH_TOKEN}@github.com"}
url="$base/$repo.git"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
# a refused or unreachable repo fails here, so it is never mistaken for a missing branch
found=$(git ls-remote "$url" "refs/heads/$branch")
if [ -n "$found" ]; then
  git clone -q --depth 1 --single-branch -b "$branch" "$url" "$d"
else
  git init -q -b "$branch" "$d"
  git -C "$d" remote add origin "$url"
fi
cp "$file" "$d/conditions.json"
cd "$d"
git config user.name "snowcam-bot"
git config user.email "snowcam-bot@users.noreply.github.com"
git add conditions.json
if git diff --cached --quiet; then echo "feed unchanged on $repo@$branch"; exit 0; fi
git commit -qm "conditions $(date -u +%FT%TZ)"
git push -q origin "HEAD:refs/heads/$branch"
echo "feed published to $repo@$branch"
