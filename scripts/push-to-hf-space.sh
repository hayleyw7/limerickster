#!/usr/bin/env bash
# Deploy the latest merged GitHub main to the Bunhouse Labs Space.
# Usage: HF_TOKEN=hf_xxxx ./scripts/push-to-hf-space.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${HF_TOKEN:-}" ]]; then
  echo "Missing HF_TOKEN."
  echo "Create a write token: https://huggingface.co/settings/tokens"
  exit 1
fi

SPACE_URL="https://huggingface.co/spaces/bunhouselabs/limerickster"
# Keep credentials out of command arguments and the remote URL.
auth=$(printf 'bunhouselabs:%s' "$HF_TOKEN" | base64 | tr -d '\r\n')
hf_git() {
  GIT_CONFIG_COUNT=1 \
    GIT_CONFIG_KEY_0=http.https://huggingface.co/.extraHeader \
    GIT_CONFIG_VALUE_0="Authorization: Basic $auth" \
    git -c protocol.version=0 "$@"
}

git fetch origin main
source_sha=$(git rev-parse FETCH_HEAD)
hf_git fetch "$SPACE_URL" refs/heads/main
space_parent=$(git rev-parse FETCH_HEAD)
deployment_sha=$(bash scripts/prepare-space-commit.sh "$source_sha" "$space_parent")
if [[ "$deployment_sha" == "$space_parent" ]]; then
  echo "Space is already up to date."
else
  # Normal fast-forward push: a concurrent Space change fails safely.
  hf_git push "$SPACE_URL" "$deployment_sha:refs/heads/main"
fi
echo "Live app: https://bunhouselabs-limerickster.hf.space/"
echo "Space admin: https://huggingface.co/spaces/bunhouselabs/limerickster"
