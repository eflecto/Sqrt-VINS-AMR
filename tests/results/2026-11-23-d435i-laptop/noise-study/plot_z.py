from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator

root = Path(__file__).resolve().parent
runs = [
    (root.parent / "trajectory.csv", "Исходный профиль · первый прогон", "#566173", "--"),
    (root / "ros-base-a5Yf/trajectory.csv", "Исходный профиль · повтор", "#305da8", "-"),
    (root / "ros-a025-Llfs/trajectory.csv", "Плотность белого шума × 0,25", "#ad492d", "-"),
]
fig, axes = plt.subplots(1, 2, figsize=(10, 4.1), constrained_layout=True)
for path, label, color, style in runs:
    values = np.genfromtxt(path, names=True, delimiter=",", dtype=None, encoding="utf-8")
    t = (values["stamp_ns"] - values["stamp_ns"][0]) / 1e9
    z = values["z_m"] - values["z_m"][0]
    for ax in axes:
        ax.plot(t, z, label=label, color=color, linestyle=style, linewidth=1.6)

for ax in axes:
    ax.axhspan(-0.5, 0.5, color="#a7d2af", alpha=0.26, zorder=0)
    ax.axhline(0, color="#88938f", linewidth=0.65, zorder=0)
    ax.set_xlabel("Время от первой позы, с")
    ax.set_ylabel("Изменение высоты, м")
    ax.grid(axis="y", color="#e1e3e6", linewidth=0.7)
    ax.spines[["right", "top"]].set_visible(False)
axes[0].set(xlim=(0, 20), ylim=(-1.6, 1), title="Выход за допуск ±0,5 м")
axes[0].set_xticks(range(0, 21, 5))
axes[0].axhline(-0.5, color="#608a67", linewidth=0.8, linestyle=":")
axes[1].set(xlim=(0, 68), title="Полная запись · ROS 2, скорость 1×")
axes[1].yaxis.set_major_locator(MaxNLocator(6))
axes[1].legend(loc="lower left", fontsize=8, framealpha=0.93)
fig.savefig(root / "z-ros-replay.png", dpi=165, bbox_inches="tight")
