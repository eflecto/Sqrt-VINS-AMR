"""Check the hand-held interval preceding the first Hong pose using existing stereo outputs."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


out=Path(__file__).resolve().parent
batch=out.parent.parent
ref=batch/"stereo-reference"
name="d435i-20261123-154128-020646"
meta=json.loads((batch/"clocks"/(name+"-alignment-step3.json")).read_text())
origin=meta["time_reference_epoch_s"]
first=float(next(csv.DictReader((out/"state.csv").open()))["stamp_s"])
stop=first-origin
traces={};summary={"first_hong_epoch_s":first,"first_hong_after_first_gyro_s":stop}
for label,path in [("frame_graph",ref/(name+"-two-stereo-estimates.csv")),
                   ("three_frames",ref/(name+"-segments.csv"))]:
    rows=np.genfromtxt(path,delimiter=",",names=True)
    t=rows["seconds_since_first_gyro"]
    within=t<=stop+1.e-6
    p=np.column_stack([rows[k][within] for k in ("forward_local_m","left_local_m","up_local_m")])
    t=t[within]
    p-=p[0].copy()
    centers=[];medians=[]
    for sec in range(26):
        select=(t>=sec)&(t<sec+1)
        if select.any():
            centers.append(t[select].mean())
            medians.append(np.median(p[select],axis=0))
    medians=np.array(medians)
    path_len=lambda a:float(np.linalg.norm(np.diff(a,axis=0),axis=1).sum())
    summary[label]={"n":len(t),"span_s":[t[0],t[-1]],"max_gap_s":float(np.diff(t).max()),
                    "final_distance_from_first_m":float(np.linalg.norm(p[-1])),"max_distance_from_first_m":float(np.linalg.norm(p,axis=1).max()),
                    "raw_sum_increment_lengths_m":path_len(p),"one_second_median_path_m":path_len(medians),
                    "one_second_median_endpoint_m":float(np.linalg.norm(medians[-1]-medians[0]))}
    traces[label]=(t,np.linalg.norm(p,axis=1),centers,np.linalg.norm(medians-medians[0],axis=1))
online=list(csv.DictReader((ref/(name+"-online.csv")).open()))
online=[r for r in online if float(r["stamp_s"])+.010<=first+1.e-6]
summary["stereo_pairs"]=len(online)
summary["inliers_median"]=float(np.median([int(r["inliers"]) for r in online if int(r["inliers"])>0]))
summary["tracking_failures"]=sum(r["status"] not in {"origin","tracked","reverse_pnp"} for r in online)
(out/"first-26s.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
fig,ax=plt.subplots(figsize=(8,3.6),layout="constrained")
for label,title,color in [("frame_graph","Покадровый граф","#266590"),("three_frames","Стерео-PnP · шаг 3 кадра","#a45031")]:
    t,d,_,_=traces[label]
    ax.plot(t,d*100,linewidth=1.2,color=color,label=title)
direct_path=out/"first-26s-direct.json"
if direct_path.exists():
    direct=json.loads(direct_path.read_text())
    ax.scatter([v["end_s"] for v in direct],[100*v["estimated_displacement_m"] for v in direct],
               marker="D",s=26,color="#168052",zorder=4,label="Прямой PnP относительно 0,995 с")
ax.axvline(stop,color="#222",ls="--",lw=1,label="Первая поза Hong")
ax.legend(loc="upper center",bbox_to_anchor=(0.5,-.19),ncol=2,frameon=False,fontsize=8)
ax.set(xlabel="Время от первого гироскопа, с",ylabel="Смещение от опорного кадра, см",
       title="15:41:28 · до первой оценки Hong")
ax.spines[["right","top"]].set_visible(False);ax.grid(axis="y",alpha=.25)
fig.savefig(out/"first-26s.png",dpi=170,bbox_inches="tight")
print(json.dumps(summary))
