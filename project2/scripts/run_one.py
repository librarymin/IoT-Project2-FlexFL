"""Run one non-fault condition using the archived commands and event logger."""
import argparse
import json
import os
import shutil
from pathlib import Path
from tempfile import mkdtemp

import engine
import traffic

CONDITIONS = {
    "original": (False, False),
    "compression": (True, False),
    "budget": (False, True),
    "combined": (True, True),
}
HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("condition", choices=CONDITIONS)
    parser.add_argument("seed", type=int, choices=range(42, 47))
    arg = parser.parse_args()
    compress, budget = CONDITIONS[arg.condition]
    store = arg.store.resolve()
    data = store / "dataset/data"
    for role in range(11):
        split = "val" if role == 0 else "train"
        for array in ("x", "y"):
            file = data / "UNSW" / f"node_{role}" / f"{array}_{split}.npy"
            if not file.is_file():
                parser.error(f"Missing partition: {file}")
    destination = store / "runs"
    destination.mkdir(exist_ok=True, parents=True)
    run = Path(mkdtemp(prefix=f"{arg.condition}-{arg.seed}-", dir=destination))
    print(f"Results: {run}", flush=True)
    source = run / "src"
    shutil.copytree(HERE.parents[1] / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    if not budget:
        algorithm = source / "flexfl/fl_algos/DecentralizedAsync.py"
        shutil.copyfile(HERE / "variants/DecentralizedAsync.py", algorithm)
    commands = json.loads((HERE / "baseline-commands.json").read_text())
    cores = sorted(os.sched_getaffinity(0))
    for role, command in enumerate(commands):
        command[2] = ",".join(map(str, sorted({cores[(2*role+j) % len(cores)] for j in range(2)})))
    os.chdir(run)
    result, _ = engine.trial("trial", 0, arg.seed, source, data, commands, server_z=compress,
                             worker_z=tuple(range(1, 11)) if compress else ())
    sends, _ = traffic.audit("trial", 70)
    events = engine.read_events(next(Path("trial").glob("results/*/part-0/log_0.jsonl")))
    result.update(condition=arg.condition, worker_sent=len(sends), server_applied=70,
                  worker_to_server_bytes=sum(r["app"] for r in sends),
                  server_to_worker_bytes=sum(r["app"] for r in events if r["event"] == "model_sent"))
    Path("result.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
