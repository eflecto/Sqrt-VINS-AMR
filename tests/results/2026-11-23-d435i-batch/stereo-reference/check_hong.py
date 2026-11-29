"""Compare Hong translation and directly observed stereo translations on identical intervals."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


root=Path(__file__).resolve().parent; dataset=root.parent;name="d435i-20261123-153258-554030"
a=np.load(dataset/"clocks"/(name+"-rotations-step3.npz"))["pairs"]
ref=json.loads((dataset/"clocks"/(name+"-alignment-step3.json")).read_text())["time_reference_epoch_s"]
offset=json.loads((dataset/name/"clock.json").read_text())["offset_ms"]*.001
h=np.genfromtxt(dataset/"window-study/hong/nav30/full.csv",delimiter=",",names=True)
ht=h["stamp_s"];start=a[:,2]+offset;end=a[:,3]+offset
keep=(start>=ht[0])&(end<=ht[-1])&(a[:,10]>=12)&(a[:,10]>=.40*a[:,11])
start=start[keep];end=end[keep];a=a[keep];dt=end-start
diff=np.array([np.interp(end,ht,h[k])-np.interp(start,ht,h[k]) for k in ("x","y","z")]).T
visual=np.linalg.norm(a[:,7:10],axis=1)/dt
hong=np.linalg.norm(diff,axis=1)/dt
sec=.5*(start+end)-ref
np.savetxt(root/"hong-intervals.csv",np.column_stack([start,end,sec,visual,hong,a[:,10],a[:,11]]),
           fmt="%.8f",delimiter=",",comments="",header="start_epoch_s,end_epoch_s,elapsed_s,stereo_m_s,hong_m_s,inliers,candidates")
stats=[]
for x,y in [(2,30),(30,38),(38,39),(39,40),(40,42),(42,50),(50,60),(60,100),(100,200),(200,357)]:
    k=(sec>=x)&(sec<y)
    if k.any():
        stats.append(dict(start_s=x,end_s=y,n=int(k.sum()),median_stereo_m_s=np.median(visual[k]),
                          median_hong_m_s=np.median(hong[k]),median_absolute_difference_m_s=np.median(abs(visual[k]-hong[k]))))
(root/"hong-intervals.json").write_text(json.dumps(stats,indent=2),encoding="utf8")
fig,axs=plt.subplots(2,1,figsize=(8.6,6.2),layout="constrained")
for ax,max_t in zip(axs,[60,360]):
    k=sec<=max_t
    for values,label,color in [(hong,"√VINS · Hong nav30","#a84833"),(visual,"Измерения стерео-PnP","#23788e")]:
        ax.scatter(sec[k],values[k],s=6,color=color,label=label,alpha=.72,edgecolors="none")
    ax.set(xlim=(0,max_t),ylabel="Скорость, м/с");ax.grid(axis="y",alpha=.22)
    ax.spines[["top","right"]].set_visible(False)
axs[0].set_title("Первые 60 с · расхождение после 42-й секунды",loc="left")
axs[0].legend(loc="upper left",frameon=False)
axs[1].set(yscale="symlog",ylim=(-.01,5000),xlabel="Время от первого гироскопа, с")
axs[1].set_title("Полная запись · логарифмическая шкала выше 2 м/с",loc="left")
fig.savefig(root/"hong-speed.png",dpi=160,bbox_inches="tight")
