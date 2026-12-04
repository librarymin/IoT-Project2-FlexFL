#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
store=${FLEXFL_PROJECT2_HOME:-$HOME/.local/share/flexfl-project2}
[[ "$store" = /* ]] || { echo "FLEXFL_PROJECT2_HOME must be absolute" >&2; exit 2; }
mkdir -p "$store"
if ! command -v uv >/dev/null; then
    echo "Install uv first (see README.md)." >&2
    exit 1
fi
envdir="$store/env"
uv venv --allow-existing --python 3.12.16 "$envdir"
uv pip install --python "$envdir/bin/python" -r "$here/../requirements.txt" "$repo"
uv pip check --python "$envdir/bin/python"
source "$envdir/bin/activate"
dataset="$store/dataset"
raw="$dataset/data/UNSW/_data/NF-UNSW-NB15-v2.csv"
hash=05019e3ac8d55b3f074f9f042623bbbb1af2527b8b78558c69353ccb2ccefa3f
mkdir -p "$(dirname "$raw")"
if [[ ! -f "$raw" ]]; then
    if [[ $# -eq 1 ]]; then
        cp -- "$1" "$raw.partial"
    else
        curl -fLsS --retry 2 -o "$dataset/kaggle.zip" https://www.kaggle.com/api/v1/datasets/download/sankurisrinath/nf-unsw-nb15-v2csv
        python - "$dataset/kaggle.zip" "$raw.partial" <<'PY'
import shutil, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive, archive.open("NF-UNSW-NB15-v2.csv") as src, open(sys.argv[2], "wb") as dest:
    shutil.copyfileobj(src, dest)
PY
    fi
    echo "$hash  $raw.partial" | sha256sum -c -
    mv -- "$raw.partial" "$raw"
fi
echo "$hash  $raw" | sha256sum -c -
if [[ ! -f "$dataset/.ready" ]]; then
    (cd "$dataset" && flexfl-preprocess -d UNSW && flexfl-division -d UNSW -n 10)
    touch "$dataset/.ready"
fi
echo "Dataset ready: $dataset/data"
