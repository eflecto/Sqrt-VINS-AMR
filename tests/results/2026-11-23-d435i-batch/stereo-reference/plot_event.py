from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


root=Path(__file__).resolve().parent
base=root/"d435i-20261123-153258-554030-two-stereo-estimates"
stats=json.loads(base.with_suffix(".json").read_text())
selection=next(c for c in stats["components"] if c["n_endpoint_matches"]>0 and c["start_s"]<243.9235 and c["end_s"]>251.1914)
tab=np.genfromtxt(base.with_suffix(".csv"),delimiter=",",names=True)
tab=tab[(tab["component"]==selection["id"])&(tab["seconds_since_first_gyro"]>=242)&(tab["seconds_since_first_gyro"]<=253)]
tt=tab["seconds_since_first_gyro"]
d=np.column_stack([tab[k] for k in ("forward_local_m","left_local_m","up_local_m")])
anchor=np.abs(tt-243.92346239).argmin();d-=d[anchor].copy()
cuts=np.r_[0,np.flatnonzero(tab["gap_before"][1:])+1,len(tab)]
fig,ax=plt.subplots(figsize=(9.5,4.1),layout="constrained")
for i,(u,v) in enumerate(zip(cuts,cuts[1:])):
    for k,(lab,color) in enumerate([("Вперёд","#166c99"),("Влево","#b87516"),("Вверх","#418279")]):
        ax.plot(tt[u:v],d[u:v,k],label=lab if not i else None,color=color,lw=1.8)
    if i:
        ax.axvspan(tt[u-1],tt[u],color="#c5c9cc",alpha=.4)
ax.axvline(tt[anchor],color="#555",lw=.8,ls=":")
ax.axvline(tt[np.abs(tt-251.19146).argmin()],color="#555",lw=.8,ls=":")
ax.set(xlabel="Время от первого гироскопа, с",ylabel="Смещение от опорной позы, м",
       title="Второе перекрытие · позы до и после связаны по неподвижному фону")
ax.legend(loc="upper left",ncols=3,frameon=False)
ax.grid(axis="y",alpha=.2);ax.spines[["right","top"]].set_visible(False)
fig.savefig(root/"event-trajectory.png",dpi=170,bbox_inches="tight")
