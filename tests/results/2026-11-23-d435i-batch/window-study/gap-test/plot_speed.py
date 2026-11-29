"""Publish two observed failure episodes at the same physical speed scale."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from metrics import here, pairs, start, end, usable, stereo, origin


def sensor_medians(t,s):
    centres,values=[],[]
    for left in np.arange(np.floor(t.min()),np.ceil(t.max()),0.75):
        selected=(t>=left)&(t<left+0.75)
        if selected.sum()>=2:
            centres.append(float(np.median(t[selected])))
            values.append(float(np.median(s[selected])))
    return centres,values


fig, axes=plt.subplots(1,2,figsize=(10,4.2),constrained_layout=True)
for ax,lo,hi,original in [(axes[0],38,65,"baseline"),(axes[1],238,290,"g01-full")]:
    for file,label,col in [(original,"Без поправки для этого события","#b75237"),
                           ("sat-full","С учётом пропусков и насыщения","#146e76")]:
        x=np.genfromtxt(here/(file+".csv"),delimiter=",",names=True)
        t=x["stamp_s"]-origin
        s=np.sqrt(sum(x[n]**2 for n in ["vx","vy","vz"]))
        s[np.r_[False,np.diff(t)>.125]]=np.nan
        ok=(t>=lo)&(t<=hi)
        ax.plot(t[ok],s[ok],color=col,linewidth=1.2,label=label,zorder=2)
    m=(start-origin>lo)&(end-origin<hi)&usable
    t,v=sensor_medians((start[m]+end[m])/2-origin,stereo[m])
    ax.scatter(t,v,s=11,facecolors="white",edgecolors="#242e39",linewidth=.8,label="Стерео-PnP",zorder=3)
    ax.set(xlim=(lo,hi),ylim=(-0.08,32),yscale="symlog",xlabel="Время от начала записи, с")
    ax.set_yticks([0,0.5,1,2,4,8,16,32],["0","0,5","1","2","4","8","16","32"])
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y",linewidth=.6,alpha=.28)
axes[0].set(ylabel="Скорость, м/с",title="Потери измерений IMU")
axes[1].set(title="Быстрый поворот и потеря видимости")
axes[0].axvspan(42.03,44.07,color="#cc7951",alpha=.14)
axes[0].axvspan(46.72,46.90,color="#cc7951",alpha=.14)
axes[1].axvspan(247.1,249.0,color="#cc7951",alpha=.14)
axes[1].axvline(247.332,color="#9c5b40",lw=.7,ls=":")
axes[1].legend(fontsize=8,loc="upper left",frameon=False)
fig.savefig(here/"speed-events.png",dpi=175,bbox_inches="tight")
