#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
    uv venv --python 3.13 .venv
fi
uv pip install --python .venv/bin/python shapely==2.1.2 numpy==2.3.4
for site in demo_isolated henau_longzihu; do
    time flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python "$PWD/build_${site}.py"
done
.venv/bin/python inspect_glbs.py
