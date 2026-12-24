#!/usr/bin/env bash
# Build a deployment commit without changing the checkout or GitHub README.
# Arguments: GitHub source commit, current Hugging Face main commit.
set -euo pipefail
cd "$(dirname "$0")/.."
source_sha=$(git rev-parse --verify "${1:?source commit required}^{commit}")
space_parent=$(git rev-parse --verify "${2:?Space parent required}^{commit}")

temp_dir=$(mktemp -d)
trap 'rm -rf "$temp_dir"' EXIT
readme="$temp_dir/README.md"
{
  printf '%s\n' '---'
  git show "$source_sha:space-config.yml"
  printf '%s\n\n' '---'
  git show "$source_sha:README.md"
} > "$readme"

# Use an isolated index to assemble only committed source files.
export GIT_INDEX_FILE="$temp_dir/index"
git read-tree "$source_sha"
blob=$(git hash-object -w "$readme")
git update-index --cacheinfo "100644,$blob,README.md"
tree=$(git write-tree)

if [[ "$tree" == "$(git rev-parse "$space_parent^{tree}")" ]]; then
  printf '%s\n' "$space_parent"
else
  printf 'Deploy GitHub main %s\n' "$source_sha" | git commit-tree "$tree" -p "$space_parent"
fi
