"""Reintegrate every continuous stereo-PnP component in its own local frame."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import numpy as np
from scipy.spatial.transform import Rotation


root=Path(__file__).resolve().parent
for name in ("d435i-20261123-153258-554030","d435i-20261123-154128-020646"):
    input_dir=root.parent/"clocks"
    a=np.load(input_dir/(name+"-rotations-step3.npz"))["pairs"]
    meta=json.loads((input_dir/(name+"-alignment-step3.json")).read_text())
    origin=meta["time_reference_epoch_s"]
    accel_file=root/(name+"-accel.csv")
    imu=np.genfromtxt(accel_file,delimiter=",",names=True) if accel_file.exists() else None
    acc=np.column_stack([imu[j] for j in ("ax","ay","az")]) if imu is not None else None
    split=np.r_[0,np.where(a[1:,0]-a[:-1,1]>1.e-4)[0]+1,len(a)]
    segments=[]
    traces={}
    output=[]
    for si,(b,e) in enumerate(zip(split,split[1:])):
        v=a[b:e]
        # Local tilt is for plotting only; no IMU is used in the metric translations.
        sample=np.array([[0.,-1.,0.]]) if acc is None else acc[np.abs(imu["epoch_s"]-v[0,0])<.45]
        if not len(sample):
            sample=acc[[abs(imu["epoch_s"]-v[0,0]).argmin()]]
        up=np.median(sample,axis=0);up/=np.linalg.norm(up)
        forward=np.array([0.,0.,1.])-up*up[2]
        if np.linalg.norm(forward)<.1:
            forward=np.array([0.,-1.,0.])+up*up[1]
        forward/=np.linalg.norm(forward)
        C=np.stack([forward,np.cross(up,forward),up])
        R=np.eye(3);p=np.zeros(3)
        times=[v[0,0]-origin]
        xyz=[[0.,0.,0.]]
        output.append([si,times[0],*xyz[0],0,0])
        for r in v:
            R=R@Rotation.from_rotvec(r[4:7]).as_matrix()
            p-=R@r[7:10]
            pt=(C@p)
            xyz.append(pt);times.append(r[1]-origin)
            output.append([si,times[-1],*pt,int(r[10]),int(r[11])])
        xyz=np.array(xyz);times=np.array(times)
        distance=np.linalg.norm(np.diff(xyz,axis=0),axis=1).sum()
        traces[si]=(times,xyz)
        segments.append(dict(id=si,start_s=times[0],end_s=times[-1],duration_s=times[-1]-times[0],
                             steps=len(v),estimated_path_m=distance,displacement_m=np.linalg.norm(p),
                             end_flu_m=xyz[-1].tolist(),local_z_range_m=np.ptp(xyz[:,2]),
                             median_inliers=float(np.median(v[:,10]))))
    gaps=[(x["end_s"],y["start_s"]) for x,y in zip(segments,segments[1:])]
    summary=dict(recording=name,method="independent contiguous stereo-PnP step 3",
                 level_source="measured acceleration" if imu is not None else "local camera axes",
                 span_s=segments[-1]["end_s"]-segments[0]["start_s"],segments=len(segments),
                 total_connected_time_s=sum(s["duration_s"] for s in segments),
                 missing_time_s=sum(y-x for x,y in gaps),largest_gap_s=max(y-x for x,y in gaps),
                 gap_intervals_s=gaps,continuous_sections=segments)
    (root/(name+"-segments.json")).write_text(json.dumps(summary,indent=2),encoding="utf8")
    np.savetxt(root/(name+"-segments.csv"),output,delimiter=",",comments="",
               header="segment,seconds_since_first_gyro,forward_local_m,left_local_m,up_local_m,pnp_inliers,candidate_pts")
    fig=plt.figure(figsize=(10.3,6.6),layout="constrained")
    gs=fig.add_gridspec(3,3,height_ratios=[1,1,.55])
    best=sorted(segments,key=lambda s:-s["duration_s"])[:6]
    order=sorted(best,key=lambda s:s["start_s"])
    cs=plt.get_cmap("tab10")
    tids={s["id"]:k for k,s in enumerate(order)}
    for k,s in enumerate(order):
        ax=fig.add_subplot(gs[k//3,k%3]);t,xyz=traces[s["id"]]
        ax.plot(xyz[:,0],xyz[:,1],color=cs(k),lw=1.8)
        ax.plot(0,0,"o",color="#222222",ms=4)
        ax.plot(*xyz[-1,:2],"x",color=cs(k),ms=7)
        ax.grid(alpha=.23);ax.set_aspect("equal",adjustable="datalim")
        ax.set_xlabel("Вперёд, м");ax.set_ylabel("Влево, м")
        ax.set_title(f'{s["start_s"]:.1f}–{s["end_s"]:.1f} с · участок {s["id"]+1}',fontsize=10)
        ax.margins(.15)
    ax=fig.add_subplot(gs[2,:])
    for s in segments:
        color=cs(tids[s["id"]]) if s["id"] in tids else "#b2bec1"
        ax.barh(0,s["duration_s"],left=s["start_s"],height=.4,color=color)
    ax.set(xlim=(0,segments[-1]["end_s"]+1),ylim=(-.55,.5),xlabel="Время от первого гироскопа, с",yticks=[])
    ax.set_title(f'{len(segments)} участков · интервалы без геометрической связи оставлены белыми',fontsize=10)
    fig.suptitle(name[15:17]+":"+name[17:19]+":"+name[19:21]+
                 "   Стерео-PnP · шесть наиболее длинных непрерывных участков",fontsize=14)
    fig.savefig(root/(name+"-segments.png"),dpi=155,bbox_inches="tight",pad_inches=.15);plt.close(fig)
    print(name,len(segments),round(summary["missing_time_s"],1),[(s["id"],round(s["duration_s"],1),round(s["estimated_path_m"],1)) for s in best[:3]])
