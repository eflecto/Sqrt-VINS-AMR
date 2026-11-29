"""Paired evaluation of initializers on the same D435i stereo/IMU walk."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

here = Path(__file__).resolve().parent
batch = here.parents[1]
stem = "d435i-20261123-154128-020646"
previous = json.loads((here / "metrics.json").read_text(encoding="utf8"))
origin = previous["time_reference_epoch_s"]
offset = previous["pnp_camera_offset_s"]
intervals = np.load(batch / "clocks" / (stem + "-rotations-step3.npz"))["pairs"]
a, b = (intervals[:, 2:4] - origin + offset).T
dt = b - a
pnp_speed = np.linalg.norm(intervals[:, 7:10], axis=1) / dt
usable = (intervals[:, 10] >= 20) & (dt >= .04) & (dt <= .30)
assert np.all(a[1:] >= b[:-1] - 1e-6)
# Translation from IMU origin to left IR camera, expressed in IMU coordinates.
lever = np.array([-.00552000012249, .00510000018403, .0117399999872])


def interpolate(t, p, query):
    return np.stack([np.interp(query, t, axis) for axis in p.T], axis=-1)


def read_run(dirname):
    rows = np.genfromtxt(here / dirname / "state.csv", delimiter=",", names=True)
    names = rows.dtype.names
    t = rows["stamp_s"] - origin
    axes = ("x", "y", "z") if "x" in names else ("x_m", "y_m", "z_m")
    p = np.column_stack([rows[k] for k in axes])
    p -= p[0].copy()
    if "r00" in names:
        mat = np.stack([rows[f"r{i}{j}"] for i in range(3) for j in range(3)], axis=1).reshape(-1, 3, 3)
        assert np.allclose(np.linalg.det(mat), 1, atol=2e-5)
        rot = Rotation.from_matrix(mat)
    else:
        quats = np.column_stack([rows[k] for k in ("qx", "qy", "qz", "qw")])
        assert np.max(np.abs(np.linalg.norm(quats, axis=1)-1)) < 1e-3
        rot = Rotation.from_quat(quats)
    assert np.isfinite(p).all() and np.all(np.diff(t) > 0) and abs(t[-1] - previous["last_s"]) < .05
    camera = p + rot.apply(lever)
    left = np.clip(np.searchsorted(t, a, side="right")-1, 0, len(t)-2)
    right = np.clip(np.searchsorted(t, b, side="left"), 1, len(t)-1)
    gaps = np.r_[0, np.cumsum(np.diff(t) > .125)]
    ok = (a >= t[0]) & (b <= t[-1]) & (gaps[left] == gaps[right])
    speed = np.linalg.norm(interpolate(t, camera, b)-interpolate(t, camera, a), axis=1)/dt
    return t, p, rot, ok, speed


def distances(p):
    delta = np.diff(p, axis=0)
    return dict(path_3d_m=float(np.linalg.norm(delta, axis=1).sum()),
                path_xy_m=float(np.linalg.norm(delta[:, :2], axis=1).sum()),
                displacement_m=float(np.linalg.norm(p[-1]-p[0])), dz_m=float(p[-1, 2]-p[0, 2]))


runs = {"static": read_run("static-4s"), "dynamic": read_run("saturation")}
gate_dynamic = json.loads((here/"saturation"/"gate-metrics.json").read_text(encoding="utf8"))
gate_static = json.loads((here/"static-4s"/"gate-metrics.json").read_text(encoding="utf8"))
assert gate_dynamic == gate_static, "The paired runs must have the same input samples"
common = usable & runs["static"][3] & runs["dynamic"][3]
first = max(run[0][0] for run in runs.values())
last = min(run[0][-1] for run in runs.values())
metrics = {"source_duration_s": previous["source_span_s"], "pair_count": int(common.sum()),
           "input_stereo_pairs": gate_static["pairs_fed"], "input_imu_samples": gate_static["imu"],
           "checked_s": float(dt[common].sum()), "common_from_s": float(first), "common_until_s": float(last),
           "checked_fraction_of_shared_time": float(dt[common].sum()/(last-first)),
           "pnp_m_on_checked_intervals": float((pnp_speed[common]*dt[common]).sum())}

fig = plt.figure(figsize=(11.4, 6.1), layout="constrained")
grid = fig.add_gridspec(2, 2, width_ratios=[1, 1.3])
top = fig.add_subplot(grid[:, 0])
alt = fig.add_subplot(grid[0, 1])
err_ax = fig.add_subplot(grid[1, 1], sharex=alt)
labels = {"static": ("Статическая", "#007c80"), "dynamic": ("Динамическая", "#bd642c")}
# Anchor the heading to the same physical IMU axis at the same timestamp; use its
# strongest horizontal projection in both runs. The paths are never scaled or fitted.
initial_rot = {k: Slerp(v[0], v[2])(first).as_matrix() for k, v in runs.items()}
projection = np.stack([np.linalg.norm(r[:2, :], axis=0) for r in initial_rot.values()])
axis = int(np.argmax(projection.min(axis=0)))
assert projection[:, axis].min() > .7
metrics["planar_alignment_imu_axis"] = axis
for key, (t, p, rot, ok, speed) in runs.items():
    label, color = labels[key]
    inside = (t > first) & (t < last)
    shared_positions = np.vstack([interpolate(t, p, first), p[inside], interpolate(t, p, last)])
    difference = np.abs(speed[common]-pnp_speed[common])
    stats = dict(first_s=float(t[0]), last_s=float(t[-1]), n=len(t), total=distances(p),
                 common=distances(shared_positions), pnp_abs_speed_diff_median_mps=float(np.median(difference)),
                 pnp_abs_speed_diff_p95_mps=float(np.percentile(difference,95)),
                 distance_on_checked_intervals_m=float((speed[common]*dt[common]).sum()))
    before_motion = t <= 25
    if before_motion.any():
        stats["maximum_displacement_to_25s_m"] = float(np.linalg.norm(p[before_motion], axis=1).max())
    stats["vertical_checks"] = [
        dict(start_s=case["start_s"], end_s=case["end_s"], stereo_dz_m=case["stereo_local_delta_z_m"],
             vio_dz_m=float(np.diff(np.interp([case["start_s"],case["end_s"]],t,p[:,2])).item()))
        for case in previous["local_height_comparisons"]]
    stats["speed_checks"] = []
    for lo, hi in [(120, 150), (480, last)]:
        use = common & (a >= lo) & (b <= hi)
        stats["speed_checks"].append(dict(start_s=lo, end_s=float(hi), pairs=int(use.sum()),
            coverage_s=float(dt[use].sum()), pnp_speed_median_mps=float(np.median(pnp_speed[use])),
            vio_speed_median_mps=float(np.median(speed[use])),
            absolute_difference_median_mps=float(np.median(np.abs(speed[use]-pnp_speed[use])))))
    metrics[key] = stats
    direction = initial_rot[key][:2, axis].copy()
    direction /= np.linalg.norm(direction)
    frame = np.array([direction, [-direction[1], direction[0]]])
    drawn = (p[:, :2]-interpolate(t, p, first)[:2]) @ frame.T
    style = "-" if key == "static" else "--"
    top.plot(*drawn.T, color=color, lw=1.7, linestyle=style, label=label)
    top.scatter(*drawn[-1], color=color, marker="x", s=55, zorder=4)
    alt.plot(t, p[:, 2], color=color, linestyle=style, lw=1.4, label=label)
    edges = np.arange(0, 501, 10)
    centers = .5*(edges[:-1]+edges[1:])
    median = []
    for low, high in zip(edges[:-1],edges[1:]):
        use = common & (a >= low) & (b < high)
        median.append(np.median(np.abs(speed[use]-pnp_speed[use])) if use.sum() >= 5 else np.nan)
    err_ax.plot(centers, median, color=color, linestyle=style, lw=1.5, label=label)
top.scatter(0, 0, marker="o", facecolor="white", edgecolor="#253b4a", s=50, zorder=5)
top.set(xlabel="X, м", ylabel="Y, м", title="Траектории в плане")
top.set_aspect("equal", adjustable="datalim")
top.legend(frameon=False)
alt.set(ylabel="Z от первой позы, м", title="Изменение высоты")
err_ax.set(ylabel="Расхождение, м/с", xlabel="Время от начала записи, с",
           title="Расхождение скорости со стерео-PnP\nмедиана за 10 с на общих интервалах")
for axis_obj in (top, alt, err_ax):
    axis_obj.grid(alpha=.23)
    axis_obj.spines[["right","top"]].set_visible(False)
for axis_obj in (alt, err_ax):
    axis_obj.set_xlim(0, previous["source_span_s"])
fig.suptitle("Второй поход  ·  Два способа инициализации стерео-√VINS", weight="bold", fontsize=14)
fig.savefig(here / "second-walk-comparison.png", dpi=160)
(here/"second-walk-comparison.json").write_text(json.dumps(metrics, indent=2), encoding="utf8")
print(json.dumps(metrics), flush=True)

