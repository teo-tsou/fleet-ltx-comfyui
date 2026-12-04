#!/usr/bin/env bash
# Builds the image from the repository root and pushes it; prints the digest to put in chart/fleet.yaml.
#   tools/build-image.sh <registry>/<path>/ltx-comfyui <tag>
# The image is about 8-10 GiB (PyTorch with its CUDA 13 libraries). Push it to a registry the site pulls from (the
# IntEdge hub registry, or a registry the site mirrors); the chart deploys it by digest only.
set -euo pipefail
repo="${1:?usage: $0 <registry/path/ltx-comfyui> <tag>}"
tag="${2:?usage: $0 <registry/path/ltx-comfyui> <tag>}"
cd "$(dirname "$0")/.."
python3 -I tools/validate.py
docker build --pull=false -f image/Dockerfile -t "$repo:$tag" .
docker push "$repo:$tag"
digest="$(docker inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$repo:$tag" | grep -F "$repo@" | head -1 | cut -d@ -f2)"
echo
echo "Pushed $repo:$tag"
echo "Set in chart/fleet.yaml:  image.repository: $repo   image.digest: $digest"
