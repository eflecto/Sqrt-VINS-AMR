"""Compare online/replayed sensor poses to the original same-session truth, for diagnosis only."""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
import numpy as np


def load(file):
    with file.open() as f:return list(csv.DictReader(f))


def wrap(v):
    return math.atan2(math.sin(v),math.cos(v))


def transform(p):
    x,y,z,w=(float(p["q"+i]) for i in "xyzw")
    return np.array((float(p["x_m"]),float(p["y_m"]),
       math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))))


def relative(p,o):
    x,y,h=p-o
    c,s=math.cos(o[2]),math.sin(o[2])
    return np.array((x*c+y*s,-x*s+y*c,wrap(h)))


def compare(truth,poses):
    stamps=np.array([int(x["stamp_ns"]) for x in truth]);g=[transform(r) for r in truth]
    matches=[]
    for r in poses:
        t=int(r["stamp_ns"]);i=bisect.bisect_left(stamps,t)
        if not 0<i<len(stamps) or stamps[i]-stamps[i-1]>120000000:continue
        k=(t-stamps[i-1])/(stamps[i]-stamps[i-1])
        a,b=g[i-1],g[i]
        actual=a+k*(b-a)
        actual[2]=wrap(a[2]+k*wrap(b[2]-a[2]))
        matches.append((t,actual,transform(r)))
    if len(matches)<200:raise ValueError("no usable actual visual corrections in replay")
    t0,go,vo=matches[0]
    clear=[(t,relative(a,go),relative(b,vo)) for t,a,b in matches]
    samples=[(t,a,b) for t,a,b in clear if 0<=a[0]<=150 and t>5e9]
    dy=[b[1]-a[1] for _,a,b in samples]
    yaw=[math.degrees(wrap(b[2]-a[2])) for _,a,b in samples]
    before=min(clear,key=lambda v:abs(v[1][0]-150))
    return dict(first_anchor_s=t0/1e9,matched=len(clear),last_s=clear[-1][0]/1e9,
        estimated_visual_rate_hz=(len(clear)-1)*1e9/(clear[-1][0]-t0),
        sample_count_0_to_150m=len(samples),fixed_x150_nearest=dict(
            actual_x_m=float(before[1][0]),physical_y_m=float(before[1][1]),estimated_y_m=float(before[2][1]),
            position_error_y_m=float(before[2][1]-before[1][1]),true_yaw_deg=math.degrees(before[1][2]),
            estimated_yaw_deg=math.degrees(before[2][2])),
        lateral_error_rms_m=float(np.sqrt(np.mean(np.array(dy)**2))),
        yaw_error_rms_deg=float(np.sqrt(np.mean(np.array(yaw)**2))))


def main():
    a=argparse.ArgumentParser()
    a.add_argument("recorded",type=Path);a.add_argument("offline",type=Path)
    p=a.parse_args()
    g=load(p.recorded/"Gazebo_ground_truth.csv")
    A=compare(g,load(p.recorded/"SQRTVINS_pose.csv"))
    B=compare(g,load(p.offline/"offline_sqrtvins_visual.csv"))
    summary=dict(online=A,offline=B,ground_truth="diagnostic CSV only; not published by replay")
    (p.offline/"online_vs_offline.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary))
    assert B["estimated_visual_rate_hz"]>=18 and B["fixed_x150_nearest"]["actual_x_m"]>=148


if __name__=="__main__":main()
