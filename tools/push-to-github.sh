#!/bin/bash
# Create (if needed) and push this project to GitHub.
#
# Authentication comes from the machine's global git credential helper, which reads the
# token from its own file. This script never reads, echoes, or passes the token, and the
# token is never written into .git/config.
#
# Prerequisite, once per machine (already configured):
#   git config --global credential.https://github.com.helper \
#     '!f() { T="${GITHUB_TOKEN_FILE:-$HOME/.dsh/.github-token}"; [ -f "$T" ] || exit 0;
#             P=$(tr -d "[:space:]" < "$T"); [ -n "$P" ] || exit 0;
#             echo "username=x-access-token"; echo "password=$P"; }; f'
#
# Usage:
#   ./tools/push-to-github.sh <github-username> [repo-name] [--public|--private]

set -euo pipefail

USER_NAME="${1:-}"
REPO="${2:-ayaneo-pocket-evo-xreal-fix}"
VISIBILITY="${3:---public}"

if [ -z "$USER_NAME" ]; then
    echo "usage: $0 <github-username> [repo-name] [--public|--private]" >&2
    exit 2
fi

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

API="https://api.github.com"

# Repository creation needs an API call; the github-api wrapper reads the token itself.
if [ -x "$HOME/.dsh/bin/github-api" ]; then
    if "$HOME/.dsh/bin/github-api" GET "/repos/$USER_NAME/$REPO" >/dev/null 2>&1; then
        echo "repository exists: $USER_NAME/$REPO"
    else
        priv=false
        [ "$VISIBILITY" = "--private" ] && priv=true
        echo "creating repository $USER_NAME/$REPO ..."
        "$HOME/.dsh/bin/github-api" POST /user/repos \
            "{\"name\":\"$REPO\",\"private\":$priv,\"description\":\"Display fixes for XREAL One Pro+ glasses on an AYANEO Pocket EVO handheld\"}" \
            >/dev/null
    fi
else
    echo "warning: ~/.dsh/bin/github-api not found; assuming the repository already exists" >&2
fi

REMOTE="https://github.com/$USER_NAME/$REPO.git"

if git remote get-url origin >/dev/null 2>&1; then
    git remote set-url origin "$REMOTE"
else
    git remote add origin "$REMOTE"
fi

echo "pushing main to $REMOTE ..."
git push -u origin main

echo
echo "done: https://github.com/$USER_NAME/$REPO"
