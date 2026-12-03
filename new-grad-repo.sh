#!/usr/bin/env bash
# Make a grad's repo: the starter files from grad-repo/, and main protected so
# changes only go in through a pull request that passes the grader.
#
#     bash new-grad-repo.sh REPO "First name"
#     bash new-grad-repo.sh grad-demo "Demo"
#
# Needs: gh, signed in as an owner of the gradsfoundry org.
set -euo pipefail

ORG=gradsfoundry
REPO="${1:?Usage: bash new-grad-repo.sh REPO \"First name\"}"
NAME="${2:?Give the first name of the grad}"
HERE="$(cd "$(dirname "$0")" && pwd)"

gh repo create "$ORG/$REPO" --public --description "$NAME's work at Grads Foundry"

WORK=$(mktemp -d)
cp -R "$HERE/grad-repo/." "$WORK/"
sed -i.bak "s/{{name}}/$NAME/" "$WORK/README.md" && rm "$WORK/README.md.bak"
cd "$WORK"
git init -q -b main
git add .
git -c user.name="Grads Foundry" -c user.email="admin@gradsfoundry.invalid" commit -qm "Welcome"
git remote add origin "https://github.com/$ORG/$REPO.git"
git -c credential.helper= -c credential.helper='!gh auth git-credential' push -q -u origin main

# main: only through a pull request, and only once "grade / checks" passes.
gh api --method PUT "repos/$ORG/$REPO/branches/main/protection" --input - >/dev/null <<'JSON'
{
  "required_status_checks": { "strict": false, "contexts": ["grade / checks"] },
  "required_pull_request_reviews": { "required_approving_review_count": 0 },
  "enforce_admins": true,
  "restrictions": null
}
JSON
echo "Done: https://github.com/$ORG/$REPO (main protected: pull request + the grader)"
