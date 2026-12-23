#!/usr/bin/env bash
# Build mip-level assets used only by the campus overview. Requires libvips.
set -euo pipefail
cd "$(dirname "$0")/../public/assets/textures"
mkdir -p overview
for name in *_albedo.webp *_normal.webp *_orm.webp; do
  [[ "$name" == foliage_* ]] && continue
  vips thumbnail "$name" "overview/$name[Q=91]" 512 --size down
done
