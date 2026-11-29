"""Choose reproducible test pairs from each quarter of the pose timeline."""
import json
import sys
from pathlib import Path

import numpy as np


def main():
    folder,state,output=sys.argv[1:4]
    data=np.genfromtxt(Path(folder)/state,delimiter=",",names=True,invalid_raise=False)
    data=data[np.isfinite(data["qw"])]
    t=data["stamp_s"]
    p=np.column_stack((data["x"],data["y"],data["z"]))
    # Exactly observed VIO times within ±15 ms of a 0.5 s separation.
    i=np.arange(len(t))
    j=np.searchsorted(t,t+.50)
    ok=(j<len(t))
    i,j=i[ok],j[ok]
    ok=np.abs(t[j]-t[i]-.50)<.015
    i,j=i[ok],j[ok]
    dr=p[j]-p[i]
    splits=np.linspace(t[0],t[-1]+1.e-5,5)
    pairs=[]
    def add(label,a,b):
        if not any(abs(x["pair"][0]-a)<.15 and abs(x["pair"][1]-b)<.15 for x in pairs):
            pairs.append(dict(reason=label,pair=[float(a),float(b)]))
    for segment,(start,end) in enumerate(zip(splits,splits[1:]),1):
        sel=np.flatnonzero((t[i]>=start)&(t[j]<end))
        if not len(sel):continue
        speed=np.linalg.norm(dr[sel],axis=1)/(t[j[sel]]-t[i[sel]])
        for reason,index in (("peak vertical",sel[np.argmax(abs(dr[sel,2]))]),
                             ("peak speed",sel[np.argmax(speed)]),
                             ("middle timestamp",sel[len(sel)//2])):
            add(f"quarter {segment} {reason}",t[i[index]],t[j[index]])
    # A direct view-to-view check for a possible revisit. Failure to find
    # common points does not imply that the camera did not return.
    add("start/end overlap check",t[min(100,len(t)-1)],t[-1])
    for key,idx in (("lowest",np.argmin(p[:,2])),("highest",np.argmax(p[:,2]))):
        a=np.flatnonzero(t<t[idx]-.05)
        if len(a):
            begin=max(0,np.searchsorted(t,t[idx]-1.))
            add(f"one second before {key} z",t[begin],t[idx])
    Path(output).write_text(json.dumps(pairs,indent=2))


if __name__=="__main__":
    main()
