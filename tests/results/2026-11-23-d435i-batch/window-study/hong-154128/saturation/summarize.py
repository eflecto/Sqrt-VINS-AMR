"""Summarise the second Sirius walk from the ARM64 Hong-Sat replay and SDK frame clock."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import numpy as np
from scipy.spatial.transform import Rotation

out = Path(__file__).resolve().parent
base = out.parents[2]
stem = "d435i-20261123-154128-020646"
baseline = json.loads((out.parent/"metrics.json").read_text(encoding="utf-8"))
camera = json.loads((out/"camera-rate.json").read_text(encoding="utf-8"))["Infrared_1"]
assert camera["data_msgs"] == 13224
start = baseline["time_reference_epoch_s"]
rows = np.genfromtxt(out/"state.csv", delimiter=",", names=True)
assert len(rows) > 1 and all(np.isfinite(rows[k]).all() for k in rows.dtype.names)
t = rows["stamp_s"] - start
dt = np.diff(t)
assert np.all(dt > 0) and abs(t[-1]-baseline["last_s"]) < .04
p = np.stack([rows[k] for k in "xyz"], axis=1)
p -= p[0].copy()
rot = np.stack([rows[f"r{i}{j}"] for i in range(3) for j in range(3)], axis=1).reshape(-1, 3, 3)
assert np.allclose(np.linalg.det(rot), 1, atol=2e-5)
quat = Rotation.from_matrix(rot).as_quat()
for i in range(1, len(quat)):
    if quat[i] @ quat[i-1] < 0:
        quat[i] *= -1
with (out/"second-walk-trajectory.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["stamp_s","elapsed_s","x_m","y_m","z_m","qx","qy","qz","qw"])
    writer.writerows(zip(rows["stamp_s"], t, *p.T, *quat.T))

def distances(positions):
    step = np.diff(positions, axis=0)
    return dict(path_m=float(np.linalg.norm(step,axis=1).sum()),
                xy_m=float(np.linalg.norm(step[:,:2],axis=1).sum()),
                displacement_m=float(np.linalg.norm(positions[-1])),
                end_xyz_m=positions[-1].tolist())

pairs = np.load(base/"clocks"/(stem+"-rotations-step3.npz"))["pairs"]
shift = json.loads((base/stem/"clock.json").read_text())["offset_ms"]/1000
a, b = (pairs[:,2:4] - start + shift).T
span = b-a
reference_distance = np.linalg.norm(pairs[:,7:10],axis=1)
ix = np.clip(np.searchsorted(t,a,side="right")-1,0,len(t)-2)
iy = np.clip(np.searchsorted(t,b,side="left"),1,len(t)-1)
holes = np.r_[0, np.cumsum(dt>.125)]
mask = ((pairs[:,10]>=20)&(span>=.04)&(span<=.30)&(a>=t[0])&(b<=t[-1])&(holes[ix]==holes[iy]))
observed = np.stack([np.interp(b,t,k)-np.interp(a,t,k) for k in p.T],axis=1)
dist = np.linalg.norm(observed,axis=1)
err = abs(dist[mask]-reference_distance[mask])/span[mask]
height=[]
for case in baseline["local_height_comparisons"]:
    ts=[case["start_s"],case["end_s"]]
    height.append(dict(start_s=ts[0],end_s=ts[1],hong_delta_m=float(np.diff(np.interp(ts,t,p[:,2])).item()),stereo_delta_m=case["stereo_local_delta_z_m"]))
old=np.genfromtxt(out.parent/"state.csv",names=True,delimiter=",")
control=np.stack([old[k] for k in "xyz"],axis=1)
control-=control[0].copy()
stats=dict(**distances(p),pose_count=len(t),first_s=float(t[0]),last_s=float(t[-1]),source_span_s=baseline["source_span_s"],
           checked_stereo_intervals=int(mask.sum()),checked_seconds=float(span[mask].sum()),
           matched_hong_m=float(dist[mask].sum()),matched_pnp_m=float(reference_distance[mask].sum()),
           median_abs_speed_difference_mps=float(np.median(err)),p95_abs_speed_difference_mps=float(np.percentile(err,95)),
           local_height=height,first_walk_profile="Hong v1, gap 0.1 / 1, gyro saturation 0.06",
           previous_profile=distances(control),z_range_m=[float(p[:,2].min()),float(p[:,2].max())],
           accepted_window_s=baseline["window_s"],camera=camera)
(out/"second-walk-metrics.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
print(json.dumps({k:v for k,v in stats.items() if k!="camera"},ensure_ascii=False),flush=True)

fig,(xy,alt)=plt.subplots(1,2,figsize=(11,5.3),layout="constrained",gridspec_kw={"width_ratios":[1,1.15]})
line=LineCollection(np.stack([p[:-1,:2],p[1:,:2]],axis=1),array=t[:-1],cmap="viridis",linewidths=1.9)
xy.add_collection(line);xy.autoscale();xy.set_aspect("equal",adjustable="datalim")
xy.scatter(*p[0,:2],s=48,color="#1a7733",edgecolors="white",label="Первая поза",zorder=4)
xy.scatter(*p[-1,:2],s=62,color="#af4a20",marker="x",label="Финиш",zorder=4)
xy.set(xlabel="X, м",ylabel="Y, м",title="Вид сверху");xy.legend(frameon=False,fontsize=8)
fig.colorbar(line,ax=xy,location="bottom",shrink=.85,aspect=30,label="Время от начала записи, с")
alt.plot(t,p[:,2],color="#176d70",lw=1.25);alt.axhline(0,color="#8c9698",lw=.6)
alt.axvspan(0,t[0],alpha=.15,color="#8a8a8a",label="Ожидание инициализации")
alt.axvspan(120,125,alpha=.16,color="#bf6025",label="Проверка высоты по стерео")
alt.set(xlabel="Время от начала записи, с",ylabel="Z от первой позы, м",title="Оценка высоты");alt.legend(frameon=False,fontsize=8)
for ax in (xy,alt):
    ax.grid(alpha=.22,lw=.7);ax.spines[["top","right"]].set_visible(False)
fig.suptitle("Второй поход  ·  15:41:28  ·  стерео-√VINS на Raspberry Pi 5",fontsize=13,weight="bold")
fig.savefig(out/"second-walk.png",dpi=160)
