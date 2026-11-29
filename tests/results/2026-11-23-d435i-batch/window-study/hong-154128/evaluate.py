"""Compare Hong and the initial profile to stereo-PnP on the same observed intervals."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import numpy as np


here = Path(__file__).resolve().parent
batch = here.parent.parent
stem = "d435i-20261123-154128-020646"
meta = json.loads((batch / "clocks" / (stem + "-alignment-step3.json")).read_text())
base_log = json.loads((batch / stem / "result.json").read_text())
origin = meta["time_reference_epoch_s"]
shift = base_log["clock"]["offset_ms"] / 1000
pairs = np.load(batch / "clocks" / (stem + "-rotations-step3.npz"))["pairs"]
start, end = (pairs[:, 2:4] - origin + shift).T
dt = end - start
pnp = np.linalg.norm(pairs[:, 7:10], axis=1) / dt
valid = (pairs[:, 10] >= 20) & (dt >= 0.04) & (dt <= 0.30) & np.isfinite(pnp)
assert np.all(start[1:] >= end[:-1] - 0.000001)


def read_positions(path, clock, names, scale):
    d = np.genfromtxt(path, delimiter=",", names=True, dtype=None, encoding="utf8")
    t = d[clock] * scale - origin
    p = np.column_stack([d[k] for k in names])
    assert np.all(np.diff(t) > 0) and np.isfinite(p).all()
    return d, t, p - p[0]


def compare(t, p):
    first = np.clip(np.searchsorted(t, start, side="right") - 1, 0, len(t) - 2)
    last = np.clip(np.searchsorted(t, end, side="left"), 1, len(t) - 1)
    gaps = np.r_[0, np.cumsum(np.diff(t) > 0.125)]
    ok = valid & (start >= t[0]) & (end <= t[-1]) & (gaps[first] == gaps[last])
    delta = np.array([np.interp(end, t, axis) - np.interp(start, t, axis) for axis in p.T])
    return ok, np.linalg.norm(delta, axis=0) / dt


def speed_summary(speed, mask):
    diff = abs(speed[mask] - pnp[mask])
    return dict(pairs=int(mask.sum()), seconds=float(dt[mask].sum()),
                pnp_median=float(np.median(pnp[mask])), vio_median=float(np.median(speed[mask])),
                med_abs_difference=float(np.median(diff)), p95_abs_difference=float(np.quantile(diff, .95)),
                share_within_0p5=float((diff <= .5).mean()))


d, t, p = read_positions(here / "state.csv", "stamp_s", ["x", "y", "z"], 1)
_, tb, pb = read_positions(batch / stem / "trajectory.csv", "stamp_ns", ["x_m", "y_m", "z_m"], 1e-9)
ok, speed = compare(t, p)
base_ok, base_speed = compare(tb, pb)
both = ok & base_ok
steps = np.linalg.norm(np.diff(p, axis=0), axis=1)
gaps = np.diff(t)
stats = {
    "time_reference_epoch_s": origin, "selected_epoch_s": 1795437715.4349999, "window_s": 0.75,
    "source_span_s": base_log["source_span_s"], "start_s": float(t[0]), "last_s": float(t[-1]),
    "selected_s": 1795437715.4349999 - origin, "poses": len(t), "span_s": float(t[-1] - t[0]),
    "end_xyz_m": p[-1].tolist(), "end_norm_m": float(np.linalg.norm(p[-1])),
    "max_abs_xyz_m": np.abs(p).max(axis=0).tolist(), "path_m": float(steps.sum()),
    "max_step_m": float(steps.max()), "output_gaps_gt125ms": int((gaps > .125).sum()),
    "max_output_gap_s": float(gaps.max()), "pnp_raw_steps": len(pnp), "pnp_quality_steps": int(valid.sum()),
    "pnp_camera_offset_s": shift, "hong_vs_pnp": speed_summary(speed, ok),
    "duration_covered_by_matched_pairs_fraction": float(dt[ok].sum() / (t[-1] - t[0])),
    "both_hong": speed_summary(speed, both), "both_baseline": speed_summary(base_speed, both),
    "bins": [],
}
for lo in range(0, int(t[-1]) + 1, 30):
    section = ok & (start >= lo) & (end < lo + 30)
    if section.any():
        stats["bins"].append(dict(range_s=[lo, min(lo + 30, float(t[-1]))], **speed_summary(speed, section)))
segments_file = batch / "stereo-reference" / (stem + "-segments.csv")
segments = np.genfromtxt(segments_file, delimiter=",", names=True)
sdk_time, order = np.unique(np.r_[pairs[:, 0], pairs[:, 1]], return_index=True)
corrected_time = np.r_[start, end][order]
stats["local_height_comparisons"] = []
for segment_id, lo, hi in ((6, 120, 125), (9, 265, 278)):
    selected = segments[segments["segment"] == segment_id]
    reference_time = np.interp(selected["seconds_since_first_gyro"] + origin, sdk_time, corrected_time)
    valid_rows = (reference_time >= lo) & (reference_time <= hi)
    a, b = reference_time[valid_rows][[0, -1]]
    hong_height = np.interp(b, t, p[:, 2]) - np.interp(a, t, p[:, 2])
    pnp_height = np.diff(selected["up_local_m"][valid_rows][[0, -1]])[0]
    stats["local_height_comparisons"].append(dict(
        segment=segment_id, start_s=float(a), end_s=float(b), points=int(valid_rows.sum()),
        hong_delta_z_m=float(hong_height), stereo_local_delta_z_m=float(pnp_height)))
(here / "metrics.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf8")
print(json.dumps({k: stats[k] for k in ("start_s","last_s","path_m","hong_vs_pnp","both_baseline","duration_covered_by_matched_pairs_fraction","max_output_gap_s")}), flush=True)
print([(b["range_s"][0], round(b["med_abs_difference"], 2), round(b["p95_abs_difference"], 2)) for b in stats["bins"]], flush=True)

fig = plt.figure(figsize=(11, 6.1), constrained_layout=True)
grid = fig.add_gridspec(2, 2, width_ratios=(.8, 1.65))
ax = fig.add_subplot(grid[:, 0])
xy = np.stack([p[:-1,:2], p[1:,:2]], axis=1)
ax.add_collection(LineCollection(xy[gaps <= .125], colors="#126f80", linewidths=1.4))
ax.scatter(*p[0,:2], c="#207741", s=52, marker="o", label="Начало", zorder=5)
ax.scatter(*p[-1,:2], c="#ad492d", s=65, marker="x", label="Конец", zorder=5)
ax.autoscale(); ax.set_aspect("equal"); ax.legend(loc="best", frameon=False)
ax.set(xlabel="X, м", ylabel="Y, м", title="Hong · траектория в плане")
az = fig.add_subplot(grid[0, 1])
z = p[:, 2].copy(); z[1:][gaps > .125] = np.nan
az.plot(t, z, color="#126f80", lw=1.1)
az.set(ylabel="Z от первой позы, м", title="Высота и интервалы сравнения скоростей")
av = fig.add_subplot(grid[1, 1], sharex=az)
mid = (start + end) / 2
av.scatter(mid[ok], speed[ok], s=5, color="#126f80", alpha=.55, label="Hong")
av.scatter(mid[ok], pnp[ok], s=3, color="#d7682d", alpha=.60, label="Стерео-PnP")
av.legend(ncols=2, frameon=False); av.set(xlabel="Время от первого отсчёта гироскопа, с", ylabel="Модуль скорости, м/с")
for a in (az, av):
    a.axvspan(0, t[0], color="#e5e7eb", alpha=.65)
    a.set_xlim(0, base_log["source_span_s"])
for a in (ax, az, av):
    a.grid(color="#dde4e5", lw=.6); a.set_axisbelow(True)
    a.spines[["right", "top"]].set_visible(False)
fig.savefig(here / "trajectory.png", dpi=145)
