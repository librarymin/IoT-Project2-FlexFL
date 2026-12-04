#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
store=${FLEXFL_PROJECT2_HOME:-$HOME/.local/share/flexfl-project2}
source "$store/env/bin/activate"
test -f "$store/dataset/.ready"
export CUDA_VISIBLE_DEVICES=-1 KERAS_BACKEND=tensorflow TF_NUM_INTEROP_THREADS=1 TF_NUM_INTRAOP_THREADS=2 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 PYTHONUNBUFFERED=1
unset PYTHONPATH DATA_FOLDER OMPI_COMM_WORLD_SIZE
exec python "$here/run_one.py" "$store" "$@"
