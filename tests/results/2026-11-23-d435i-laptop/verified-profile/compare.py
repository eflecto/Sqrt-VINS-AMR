"""Compare ROS estimator poses with stereo keyframes at the same exposures."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial.transform import Rotation


root = Path(__file__).resolve().parent
data = root.parent
anchors = np.genfromtxt(data / "init-study/keyframe_positions.csv", delimiter=",", names=True)
clock = np.genfromtxt(next((data / "time-alignment").glob("*-stereo-vo-step1.csv")), delimiter=",", names=True)
baseline = np.genfromtxt(data / "trajectory.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
origin = baseline["stamp_ns"][0] * 1e-9


def heading_at_start(poses):
    quat = [poses[name][0] for name in ("qx", "qy", "qz", "qw")]
    forward = Rotation.from_quat(quat).apply([0.0, 0.0, 1.0])
    return np.arctan2(forward[1], forward[0])


def read_motion(folder):
    raw_clock = "raw50" in folder.name
    poses = np.genfromtxt(folder / "trajectory.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    stamp = poses["stamp_ns"] * 1e-9
    if not raw_clock:
        # Query the original Windows frame stamp for the same exposure.
        stamp = np.interp(stamp, clock["corrected_stamp_epoch_s"], clock["sdk_stamp_epoch_s"])
    p = np.column_stack([poses[k] - poses[k][0] for k in ("x_m", "y_m", "z_m")])
    # Only align initial heading. The up axis and metric scale come from each estimator.
    delta = heading_at_start(baseline) - heading_at_start(poses)
    return stamp - origin, Rotation.from_euler("z", delta).apply(p)


rows = []
motion = {}
for folder in sorted(root.glob("ros-*")):
    if not (folder / "axes.json").is_file():
        continue
    m = json.loads((folder / "axes.json").read_text())
    if "still" not in folder.name:
        t, p = read_motion(folder)
        motion[folder.name] = (t, p)
        early = (t >= 1) & (t <= 55)
        m["max_translation_early_m"] = float(np.linalg.norm(p[early], axis=1).max())
        m["max_abs_z_early_m"] = float(np.abs(p[early, 2]).max())
        key_t = anchors["seconds_from_first_vio"]
        # Different ROS deliveries can start or end a few frames apart.
        valid = (key_t >= max(t[0], 1)) & (key_t <= t[-1])
        truth = np.column_stack([anchors[n][valid] for n in ("world_x_m", "world_y_m", "world_z_m")])
        pred = np.column_stack([np.interp(key_t[valid], t, v) for v in p.T])
        diff = pred - truth
        m["stereo_keyframes_in_span"] = int(valid.sum())
        m["rms_3d_vs_stereo_keyframes_m"] = float(np.sqrt(np.mean(np.sum(diff**2, axis=1))))
        m["rms_z_vs_stereo_keyframes_m"] = float(np.sqrt(np.mean(diff[:, 2]**2)))
    rows.append(m)
(root / "comparison.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

fig, axes = plt.subplots(2, 2, figsize=(10.5, 6), constrained_layout=True)
axes = axes.ravel()
u = (baseline["stamp_ns"] - baseline["stamp_ns"][0]) / 1e9
axes[0].plot(u, baseline["z_m"] - baseline["z_m"][0], color="#8c4d3f")
axes[0].set_title("Исходный прогон · высота", loc="left", fontsize=11, weight="bold")
axes[0].set_ylabel("Z, м")
labels = ("X, м", "Y, м", "Z, м")
chosen = sorted(k for k in motion if "ros-sync" in k)
if not chosen:
    chosen = sorted(k for k in motion if "accepted" in k)
for axis_idx, ax in enumerate(axes[1:]):
    if axis_idx == 2:
        ax.axhspan(-0.5, 0.5, color="#b6d5bd", alpha=0.24)
        ax.set_ylim(-0.54, 0.54)
    for j, key in enumerate(chosen[:3]):
        t, pos = motion[key]
        ax.plot(t, pos[:, axis_idx], color=["#115769", "#dd7e35", "#5d54a1"][j], lw=1.45,
                label=f"ROS 2 · прогон {j + 1}")
    for chain in (0, 1):
        subset = anchors[anchors["chain"] == chain]
        ax.scatter(subset["seconds_from_first_vio"], subset[("world_x_m","world_y_m","world_z_m")[axis_idx]],
                   facecolors="none", edgecolors="#232323", marker=("o" if chain == 0 else "s"), s=24,
                   label=("Стерео-PnP" if chain == 0 else None), zorder=4)
    ax.set_ylabel(labels[axis_idx])
    ax.set_title(("Исправленный профиль · X", "Исправленный профиль · Y", "Исправленный профиль · высота")[axis_idx],
                 loc="left", fontsize=11, weight="bold")
for ax in axes:
    ax.grid(color="#e6e8ea", lw=.7)
    ax.set_xlabel("Время относительно первой исходной позы, с")
    ax.spines[["top", "right"]].set_visible(False)
axes[1].legend(loc="upper left", fontsize=8)
fig.savefig(root / "trajectory-verified.png", dpi=180)
