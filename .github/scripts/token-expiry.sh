#!/usr/bin/env bash
# Print when a GitHub token expires, from the response header GitHub sends for expiring tokens.
# Reads the token from GH_TOKEN; prints only the name, the date and the days left. Never fails the pass.
# usage: GH_TOKEN=... token-expiry.sh NAME owner/repo
name=$1 repo=$2
if [ -z "$GH_TOKEN" ]; then echo "$name: not set"; exit 0; fi
if ! out=$(gh api -i "repos/$repo" 2>/dev/null); then
  echo "::warning::$name refused by $repo (expired or no access): playbook 8"; exit 0
fi
exp=$(printf '%s\n' "$out" | tr -d '\r' | sed -n 's/^github-authentication-token-expiration: *//Ip' | head -1)
if [ -z "$exp" ]; then echo "$name: works on $repo, no expiry date sent"; exit 0; fi
end=$(date -u -d "$exp" +%s 2>/dev/null) || { echo "$name: expires $exp"; exit 0; }
days=$(( (end - $(date -u +%s)) / 86400 ))
echo "$name: expires $exp ($days days left)"
[ "$days" -ge 7 ] || echo "::warning::$name expires $exp: the owner needs to renew it (playbook 8)"
exit 0
