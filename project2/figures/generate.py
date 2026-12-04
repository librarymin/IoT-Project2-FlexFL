"""Build a presentation figure from the checked-in group summaries."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
with (HERE.parent / "results/summary.csv").open(encoding="utf-8") as file:
    rows = list(csv.DictReader(file))
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained")
conditions = ["Original", "Compression", "Budget", "Combined"]
for ax, batch, title in zip(axes, dict.fromkeys(r["batch"] for r in rows), ["Batch 1", "Batch 2"]):
    group = [r for r in rows if r["batch"] == batch]
    assert [r["condition"] for r in group] == ["original", "compression", "budget", "combined"]
    up = [float(r["worker_to_server_bytes_mean"]) / 1e6 for r in group]
    down = [float(r["server_to_worker_bytes_mean"]) / 1e6 for r in group]
    tx = [float(r["bidirectional_saving_pct_mean"]) for r in group]
    ax.bar(conditions, up, label="Worker to server", color="#087e8b")
    ax.bar(conditions, down, bottom=up, label="Server to worker", color="#8dbcd2")
    for i, value in enumerate(tx):
        if i:
            ax.text(i, up[i]+down[i]+.32, f"-{value:.2f}%", ha="center", fontsize=9)
    ax.set(title=title, ylim=(0, 16.5), ylabel="Model-message MB (mean of five seeds)")
    ax.tick_params(axis="x", labelsize=9)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].legend(loc="lower left", fontsize=9)
svg = HERE / "model_traffic.svg"
fig.savefig(svg, metadata={"Date": None})
svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
fig.savefig(HERE / "model_traffic.png", dpi=150)
