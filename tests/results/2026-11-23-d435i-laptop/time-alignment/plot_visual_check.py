"""Plot independent stereo estimates in metres relative to the near-static initial view."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


root=Path(__file__).resolve().parent
run="d435i-20261123-133234-608180"
anchor=np.genfromtxt(root/(run+"-anchor-stereo.csv"),names=True,delimiter=",")
anchor=anchor[anchor["reference_recorder_s"]==55.]
# Bag recorder time starts about 48 ms before the first gyro stamp.
recorder_minus_gyro=0.048025
fig,axes=plt.subplots(2,1,figsize=(8.6,5.1),sharex=True,constrained_layout=True)
for axis,level_field,anchor_field,title in zip(axes,["forward_m","up_m"],["forward_ref_m","up_ref_m"],
                                              ["Вдоль начального направления взгляда","Высота"]):
    for n,col in [(1,"#2563a3"),(3,"#608275")]:
        vo=np.genfromtxt(root/(run+f"-stereo-vo-step{n}.csv"),names=True,delimiter=",")
        t=vo["seconds_since_first_gyro"]+recorder_minus_gyro
        displacement=vo[level_field]-np.interp(55.,t,vo[level_field])
        axis.plot(t,displacement,color=col,lw=1.4,label=f"Стереоодометрия, шаг {n} кадр." )
    axis.scatter(anchor["target_recorder_s"],anchor[anchor_field],s=13,fc="none",ec="#a44424",
                 label="Прямой PnP от кадра на 55-й с")
    axis.set_title(title,loc="left",fontsize=11)
    axis.set_ylabel("Смещение, м")
    axis.grid(axis="y",alpha=.25)
    axis.spines[["top","right"]].set_visible(False)
axes[0].legend(loc="upper left",frameon=False,ncols=2,fontsize=8)
axes[1].set_xlabel("Время записи, с")
axes[1].set_xlim(0,70)
fig.savefig(root/"visual-check.png",dpi=170)

for ax in axes:
    ax.clear()
checks=[]
for name in ["ros-full1-8ogS","ros-full2-Io1X"]:
    file=root/(name+"-visual-check.csv")
    if file.exists():
        checks.append(np.genfromtxt(file,delimiter=",",names=True))
if len(checks)==2:
    for ax,coordinate,title in zip(axes,["forward","up"],["Вдоль направления взгляда","Высота"]):
        for idx,(check,color) in enumerate(zip(checks,["#2563a3","#589476"]),start=1):
            ax.plot(check["recorder_s"],check["vio_"+coordinate+"_m"],lw=1.5,color=color,
                    alpha=.9,label=f"√VINS, ROS 2 · прогон {idx}")
        ax.scatter(check["recorder_s"],check["pnp_"+coordinate+"_m"],s=19,ec="#963c28",fc="none",
                   label="Стерео-PnP относительно 55 с",zorder=3)
        ax.grid(axis="y",alpha=.25)
        ax.set_title(title,loc="left",fontsize=11)
        ax.set_ylabel("Смещение, м")
        ax.spines[["top","right"]].set_visible(False)
    axes[0].legend(loc="upper left",frameon=False,fontsize=8)
    axes[1].set_xlabel("Время записи, с")
    axes[1].set_xlim(0,70)
    fig.savefig(root/"ros-visual-check.png",dpi=170)
