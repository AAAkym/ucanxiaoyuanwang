#!/usr/bin/env bash
# Build-time downloads only. Run from any directory. BUILD_KEY pins a daily build.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$here/bin" public/map/verification
download() {
  curl --fail --location --silent --show-error --retry 3 "$1" -o "$2"
  if [[ -n ${3:-} ]]; then
    printf '%s  %s\n' "$3" "$2" | sha256sum -c -
  fi
}
pm="$here/bin/pmtiles"
download https://github.com/protomaps/go-pmtiles/releases/download/v1.31.2/go-pmtiles_1.31.2_Linux_x86_64.tar.gz \
    "$tmp/pmtiles.tar.gz" 3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f
tar -xzf "$tmp/pmtiles.tar.gz" -C "$here/bin" pmtiles LICENSE
npm ci --prefix "$here" --ignore-scripts --no-audit --no-fund
if [[ ${1:-} == --verify-only ]]; then
  node "$here/verify_offline_map.mjs"
  exit
fi
if [[ -z ${BUILD_KEY:-} ]]; then
  download https://build-metadata.protomaps.dev/builds.json "$tmp/builds.json"
  BUILD_KEY=$(node -e 'console.log(require(process.argv[1]).map(x=>x.key).filter(k=>/^\d{8}\.pmtiles$/.test(k)).sort().at(-1))' "$tmp/builds.json")
fi
[[ $BUILD_KEY =~ ^[0-9]{8}\.pmtiles$ ]] || exit 2
echo "Extracting $BUILD_KEY"
"$pm" extract "https://build.protomaps.com/$BUILD_KEY" "$tmp/raw.pmtiles" \
  --bbox=112.70,34.25,114.25,35.00 --maxzoom=15
"$pm" verify "$tmp/raw.pmtiles"
# One extension-E Han character in an OSM village name needs Plangothic.
download https://github.com/Fitzgerald-Porthmouth-Koenigsegg/Plangothic_Project/releases/download/V2.9.5795/PlangothicP1-Regular.ttf \
    "$tmp/plan.ttf" 550b5d0775b15405946b18f4843df439a51e69508d7e6778d94c1f7a53dc5ad6
uv venv --python 3.12 "$tmp/venv"
py="$tmp/venv/bin/python"
uv pip install --python "$py" -r "$here/requirements.txt"
"$py" "$here/archive.py" "$tmp/raw.pmtiles" "$tmp/zhengzhou.pmtiles" "$BUILD_KEY" "$tmp/labels"
"$pm" verify "$tmp/zhengzhou.pmtiles"
"$pm" show "$tmp/zhengzhou.pmtiles"
"$py" "$here/glyphs.py" "$tmp/labels" "$tmp/plan.ttf"
"$py" "$here/sprites.py"
"$py" "$here/style.py"
mv "$tmp/zhengzhou.pmtiles" public/map/zhengzhou.pmtiles
node "$here/verify_offline_map.mjs"
