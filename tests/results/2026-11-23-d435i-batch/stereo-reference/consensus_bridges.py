"""Require consistent cross-occlusion transforms from several independent stereo frame pairs."""
from collections import defaultdict
from pathlib import Path
import json
import sys

import numpy as np
from scipy.spatial.transform import Rotation


base=Path(__file__).resolve().parent
name="d435i-20261123-153258-554030"
d=np.genfromtxt(base/(name+"-online.csv"),delimiter=",",names=True,dtype=None,encoding="utf8")
lookup={}
for row in d[np.isfinite(d["optical_z_m"])]:
    T=np.eye(4)
    T[:3,:3]=Rotation.from_quat([row[k] for k in ("qx","qy","qz","qw")]).as_matrix()
    T[:3,3]=[row[k] for k in ("optical_x_m","optical_y_m","optical_z_m")]
    lookup[round(row["stamp_s"]*1000)+10]=int(row["segment"]),T
groups=defaultdict(list)
prefix=sys.argv[1] if len(sys.argv)>1 else "event"
for item in json.loads((base/(prefix+"-validated.json")).read_text()):
    ta,tb=(round(item[k]*1000) for k in ("stamp_a_s","stamp_b_s"))
    if ta not in lookup or tb not in lookup:
        continue
    sa,A=lookup[ta];sb,B=lookup[tb]
    V=np.eye(4)
    V[:3,:3]=item["T_a_b_rotation"];V[:3,3]=item["T_a_b_translation_m"]
    groups[sa,sb].append((item,A@V@np.linalg.inv(B)))
reports=[];selected=[]
for pair,results in groups.items():
    mats=np.array([x[1] for x in results])
    delta=mats[:,None,:3,3]-mats[None,:,:3,3]
    terr=np.linalg.norm(delta,axis=-1)
    errs=mats[:,None,:3,:3].transpose(0,1,3,2)@mats[None,:,:3,:3]
    rerr=np.degrees(Rotation.from_matrix(errs.reshape(-1,3,3)).magnitude()).reshape(terr.shape)
    supports=(terr<=.20)&(rerr<2.5)
    medoid=np.argmax(supports.sum(axis=1)-.1*np.median(terr,axis=1))
    good=np.flatnonzero(supports[medoid])
    report={"segments":list(pair),"total_pairs":len(results),"consensus_pairs":len(good),
            "translation_scatter_med_p95_m":np.percentile(terr[medoid,good],[50,95]).tolist(),
            "rotation_scatter_med_p95_deg":np.percentile(rerr[medoid,good],[50,95]).tolist()}
    sels=[]
    if len(good)>=3:
        ranked=sorted(good,key=lambda k:-results[k][0]["unique_locations"])
        for k in ranked:
            item=results[k][0]
            if any(abs(item["t_a_s"]-old["t_a_s"])<.55 and abs(item["t_b_s"]-old["t_b_s"])<.55 for old in sels):
                continue
            sels.append(item)
            if len(sels)>=6:
                break
    report["retained_anchors"]=len(sels)
    reports.append(report)
    if len(sels)>=3 and len({s["stamp_a_s"] for s in sels})>=2 and len({s["stamp_b_s"] for s in sels})>=2:
        selected+=sels
(base/(prefix+"-consensus.json")).write_text(json.dumps(reports,indent=2),encoding="utf8")
(base/(prefix+"-graph-edges.json")).write_text(json.dumps(selected,indent=2),encoding="utf8")
print(json.dumps(reports))
