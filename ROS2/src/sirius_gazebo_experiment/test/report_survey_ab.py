"""Preregistered short surveyed-aid comparisons; truth is read locally, never a ROS input."""
import argparse
import bisect
import csv
import hashlib
import json
import math
from pathlib import Path
import numpy as np


def rows(path):
    with path.open() as f:return list(csv.DictReader(f))


def wrap(t):
    return math.atan2(math.sin(t),math.cos(t))


def pose(row):
    a,b,c,d=(float(row["q"+v]) for v in "xyzw")
    return np.array([float(row["x_m"]),float(row["y_m"]),math.atan2(2*(d*c+a*b),1-2*(b*b+c*c))])


def relative(u,v):
    x,y,theta=u-v
    c,s=math.cos(v[2]),math.sin(v[2])
    return np.array([x*c+y*s,-x*s+y*c,wrap(theta)])


def interp(t,st,vec,max_gap=140000000):
    i=bisect.bisect_left(st,t)
    if i==0 or i==len(st) or st[i]-st[i-1]>max_gap:return None
    a,b=vec[i-1],vec[i]
    frac=(t-st[i-1])/(st[i]-st[i-1])
    u=a+(b-a)*frac
    u[-1]=wrap(a[-1]+frac*wrap(b[-1]-a[-1]))
    return u


def examine(root,aid):
    q=json.loads(root.with_suffix(".check.json").read_text())
    g=rows(root/"Gazebo_ground_truth.csv")
    r=rows(root/"SQRTVINS_pose.csv")
    gt=[int(v["stamp_ns"]) for v in g]
    pv=[pose(v) for v in g]
    rv0=pose(r[0])
    gp=interp(int(r[0]["stamp_ns"]),gt,pv) # initial timestamp anchor, no later fitting
    if gp is None:raise AssertionError("no stationary truth bracket around raw anchor")
    local=[relative(v,gp) for v in pv]
    limit=next(i for i,v in enumerate(local) if v[0]>=150.)
    t0,t1=gt[limit-1:limit+1]
    va,vb=local[limit-1:limit+1]
    tf=(150.-va[0])/(vb[0]-va[0])
    t150=round(t0+tf*(t1-t0));at150=interp(t150,gt,local)
    if aid:
        t=rows(root/"survey_pose.csv")
        st=[int(v["stamp_ns"]) for v in t]
        p=[np.array([float(v[k]) for k in ("corrected_x_m","corrected_y_m","corrected_yaw_rad")]) for v in t]
        events=[json.loads(s) for s in (root/"survey_observations.jsonl").read_text().splitlines()]
        accepted=[x for x in events if x["status"]=="accepted"]
    else:
        st=[int(v["stamp_ns"]) for v in r]
        p=[relative(pose(v),rv0) for v in r]
        accepted=[]
    err=[]
    for tt,est in zip(st,p):
        if not 5100000000<tt<t150: continue
        actual=interp(tt,gt,local)
        if actual is not None:
            err.append([est[1]-actual[1],math.degrees(wrap(est[2]-actual[2]))])
    ep=interp(t150,st,p)
    if ep is None: raise ValueError("candidate estimate did not bracket x=150 m")
    u=np.array(err)
    cross=q["ordered_along_m"]
    return dict(physical_m=q["cumulative_ground_truth_m"],actual_x150_m=float(at150[0]),
                t150_s=t150/1e9,physical_y150_m=float(at150[1]),estimated_y150_m=float(ep[1]),
                signed_estimate_lateral_error_m=float(ep[1]-at150[1]),true_yaw150_deg=math.degrees(at150[2]),
                estimated_yaw150_deg=math.degrees(ep[2]),
                lateral_error_rms_m=float(np.sqrt(np.mean(u[:,0]**2))),
                yaw_error_rms_deg=float(np.sqrt(np.mean(u[:,1]**2))),
                pairs_0_to_150=len(err),last_ordered_checkpoint_m=cross,accepted_camera_observations=len(accepted),
                checker_physically_passed_150=cross>=150,contact=q["wall_event"],
                status=q["terminal_cause"],rates_hz=q["rates_hz"],
                peak_straight_m_s=q["peak_straight_physics_m_s"],config_hashes={
                   n:hashlib.sha256((root/n).read_bytes()).hexdigest()
                   for n in ("corridor_plan.csv","corridor_map.json","surveyed_landmarks.json")})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("A",type=Path);p.add_argument("B",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args()
    x=examine(a.A,False)
    y=examine(a.B,True)
    if x["config_hashes"]!=y["config_hashes"]:raise ValueError("map/tag geometry differed")
    target_150=(abs(y["physical_y150_m"])<=.60 and
        abs(y["physical_y150_m"])<=.8*abs(x["physical_y150_m"]))
    d=dict(scene_assets_match=True, A_raw_vio=x,B_survey_aid=y,
           preregistered_20pct_and_0p60_target_met=target_150,
           preregistered_no_extra_0p20deg_yaw_rms_met=y["yaw_error_rms_deg"]<=x["yaw_error_rms_deg"]+.20,
           caveat="same seed and scene, separate closed-loop sessions can receive different observed trajectories; not repeated trials")
    a.out.write_text(json.dumps(d,indent=2)+"\n")
    print(json.dumps(d))


if __name__=="__main__":main()
