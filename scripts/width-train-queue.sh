#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
until grep -q '"complete": true' .local/feature-cache/halfkp-128m-v1/train/manifest.json; do
    if [[ $(date +%s) -ge $(date -d '2026-12-29 13:00:00 JST' +%s) ]]; then exit 1; fi
    sleep 20
done
exec .local/venv/bin/python -u scripts/width-train.py --epochs 40 p8 m16 p16 m32 p32 m4 m12 m24 m6 m10 m8 p4 p24
