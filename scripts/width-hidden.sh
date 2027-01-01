#!/usr/bin/env bash
# Run the additional m8 sweep. The long development searches use separate VMs.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
python=.local/venv/bin/python
root=.local/width/hidden
out=results/width-20261229
tags=(m8h4 m8h8 m8h16 m8h32)
mkdir -p "$root"
for tag in "${tags[@]}"; do
    if [[ -e "$out/$tag.json" || -e ".local/width/$tag.ext2" ]]; then
        echo "Existing measurement or image for $tag. Use a clean worktree for a new sweep." >&2
        exit 1
    fi
done
if [[ ${1:-} != --measure-only ]]; then
    "$python" -u scripts/width-train.py --output "$root" "${tags[@]}" > "$root/train.log" 2>&1 &
    trainer=$!
fi
searches=()
for tag in "${tags[@]}"; do
    manifest="$root/$tag/manifest.json"
    model="$root/$tag/model.bin"
    while [[ ! -f "$manifest" ]]; do
        if [[ -n ${trainer:-} ]] && ! kill -0 "$trainer"; then
            wait "$trainer"
            test -f "$manifest"
            break
        fi
        sleep 15
    done
    "$python" -c 'import hashlib,json,sys,pathlib
m=json.load(open(sys.argv[1]))
assert m["epochs"]==len(m["history"])==40 and m["sha256"]==hashlib.sha256(pathlib.Path(sys.argv[2]).read_bytes()).hexdigest()' "$manifest" "$model"
    cp "$manifest" "$out/$tag-train.json"
    "$python" scripts/width-image.py "$tag" "$model"
    "$python" scripts/width-diagnostics.py "$tag" "$model"
    "$python" scripts/width-measure.py "$tag" --feature-difference "m8に幅${tag#m8h}の全結合層を追加" > "$root/$tag-measure.log" 2>&1 &
    searches+=("$!")
    "$python" scripts/width-opening.py "$tag"
done
if [[ -n ${trainer:-} ]]; then wait "$trainer"; fi
for pid in "${searches[@]}"; do wait "$pid"; done
"$python" scripts/width-report.py
