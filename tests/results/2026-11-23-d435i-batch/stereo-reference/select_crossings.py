"""Select several distinct near-boundary reference views from neighboring causal VO segments."""
from pathlib import Path
import json
import numpy as np


root=Path(__file__).resolve().parent
p=root/"d435i-20261123-153258-554030-online.csv"
r=np.genfromtxt(p,delimiter=",",dtype=None,names=True,encoding="utf8")
segments=[]
for s in np.unique(r["segment"]):
    t=r["stamp_s"][(r["segment"]==s)&np.isfinite(r["optical_z_m"])]+.010
    if len(t)>=6 and t[-1]-t[0]>.35:
        segments.append((s,t))
pairs=set()
for (a,t),(b,u) in zip(segments,segments[1:]):
    if u[0]-t[-1]>10 or (a,b) in [(23,24),(24,27)]:
        continue
    left={t[abs(t-(t[-1]-dt)).argmin()] for dt in (0.,.18,.45,.90,1.7,3.)}
    right={u[abs(u-(u[0]+dt)).argmin()] for dt in (0.,.18,.45,.90,1.7,3.)}
    pairs.update((round(x,6),round(y,6)) for x in left for y in right)
(root/"wide-requests.json").write_text(json.dumps(sorted(pairs)),encoding="utf8")
print(len(pairs),"requested pairs,",len(set(v for pair in pairs for v in pair)),"unique images")
