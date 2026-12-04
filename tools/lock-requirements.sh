#!/usr/bin/env bash
# Regenerates image/requirements.lock.txt from image/requirements.in: every package pinned to one version with the
# sha256 of every wheel, for CPython 3.12 on linux x86_64 (the image's base). The Dockerfile installs it with
# pip --require-hashes --no-deps, so a wheel that differs from the one locked here is refused at build time.
# Needs uv (https://docs.astral.sh/uv/). torch and torchvision are exact wheel URLs with their sha256 (requirements.in);
# everything else resolves from PyPI only.
set -euo pipefail
cd "$(dirname "$0")/.."
UV_EXCLUDE_NEWER="${UV_EXCLUDE_NEWER:-2026-12-04T00:00:00Z}"   # reproducible: nothing published after this instant
uv pip compile image/requirements.in \
  --python-version 3.12 \
  --python-platform x86_64-manylinux_2_28 \
  --index-url https://pypi.org/simple \
  --only-binary :all: \
  --generate-hashes \
  --emit-index-url \
  --exclude-newer "$UV_EXCLUDE_NEWER" \
  --no-header \
  --output-file image/requirements.lock.txt
echo "image/requirements.lock.txt regenerated ($(grep -c '==' image/requirements.lock.txt) packages)"
