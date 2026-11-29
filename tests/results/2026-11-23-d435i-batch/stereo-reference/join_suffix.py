"""Verify duplicate poses around restart, then reference the suffix in the same frame if supported."""
from pathlib import Path
import csv
import json
import numpy as np
from scipy.spatial.transform import Rotation

root=Path(__file__).resolve().parent
n="d435i-20261123-154128-020646"
def read(path):
    with path.open() as f:
        return [r for r in csv.DictReader(f) if r.get("qw")]
def tick(r):
    return round(float(r["stamp_s"])*1000)
def pose(r):
    if not np.isfinite(float(r["optical_x_m"])):
        return None
    m=np.eye(4)
    m[:3,:3]=Rotation.from_quat([float(r[k]) for k in ("qx","qy","qz","qw")]).as_matrix()
    m[:3,3]=[float(r[k]) for k in ("optical_x_m","optical_y_m","optical_z_m")]
    return m
a=read(root/(n+"-first.csv"));b=read(root/(n+"-suffix.csv"))
end=max(tick(r) for r in a);pseg=int(a[-1]["segment"])
cut=next(r for r in b if tick(r)>end);sseg=int(cut["segment"])
prefix={tick(r):pose(r) for r in a if int(r["segment"])==pseg and end-4400<tick(r)<=end and pose(r) is not None}
matches=[]
for row in b:
    t=tick(row)
    if t in prefix and int(row["segment"])==sseg and pose(row) is not None:
        matches.append((t,prefix[t]@np.linalg.inv(pose(row))))
m=np.array([v for _,v in matches]);valid=False;stats={"prefix_rows":len(a),"suffix_rows":len(b),"overlap_valid_pairs":len(m)}
if len(m)>=10:
    median=Rotation.from_matrix(m[:,:3,:3]).mean()
    tr=np.median(m[:,:3,3],axis=0)
    pe=np.linalg.norm(m[:,:3,3]-tr,axis=1)
    re=np.degrees((median.inv()*Rotation.from_matrix(m[:,:3,:3])).magnitude())
    span=(matches[-1][0]-matches[0][0])*.001
    stats.update(overlap_s=span,p95_translation_m=np.percentile(pe,95),p95_orientation_deg=np.percentile(re,95))
    valid=span>1. and np.percentile(pe,95)<.08 and np.percentile(re,95)<2.
    transform=np.eye(4);transform[:3,:3]=median.as_matrix();transform[:3,3]=tr
stats["linked"]=bool(valid)
offset=pseg-sseg if valid else pseg+1-sseg
for row in b:
    if tick(row)<=end:
        continue
    seg=int(row["segment"])
    m=pose(row)
    if valid and seg==sseg and m is not None:
        m=transform@m
        for k,v in zip(("optical_x_m","optical_y_m","optical_z_m","qx","qy","qz","qw"),[*m[:3,3],*Rotation.from_matrix(m[:3,:3]).as_quat()]):
            row[k]=v
    row["segment"]=seg+offset
    a.append(row)
with (root/(n+"-online.csv")).open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(a[0]));w.writeheader();w.writerows(a)
assert len({tick(r) for r in a})==len(a)
stats["joined_rows"]=len(a)
(root/"suffix-overlap.json").write_text(json.dumps(stats,indent=2),encoding="utf8")
print(stats)
