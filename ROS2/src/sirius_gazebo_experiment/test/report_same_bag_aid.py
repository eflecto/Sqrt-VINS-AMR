"""Matched camera-aid replay scores on one recorded raw route. No commanded motion."""
import argparse, csv, json, math
from pathlib import Path
import numpy as np
from report_survey_ab import rows,pose,relative,interp,wrap


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recorded",type=Path);p.add_argument("offline",type=Path)
    a=p.parse_args()
    g=rows(a.recorded/"Gazebo_ground_truth.csv")
    gt=[int(r["stamp_ns"]) for r in g];gps=[pose(r) for r in g]
    v=rows(a.offline/"offline_sqrtvins_visual.csv")
    anchor_t=int(v[0]["stamp_ns"])
    anchor=interp(anchor_t,gt,gps)
    if anchor is None:raise ValueError("missing same-session diagnostic initial bracket")
    loc=[relative(x,anchor) for x in gps]
    both=rows(a.offline/"survey_pose.csv")
    est_st=[int(x["stamp_ns"]) for x in both]
    raw=[np.array([float(r[k]) for k in ("raw_x_m","raw_y_m","raw_yaw_rad")]) for r in both]
    corrected=[np.array([float(r[k]) for k in ("corrected_x_m","corrected_y_m","corrected_yaw_rad")]) for r in both]
    q=[(t,interp(t,gt,loc),r,c) for t,r,c in zip(est_st,raw,corrected)]
    pairs=[(t,d,r,c) for t,d,r,c in q if d is not None and 0<=d[0]<=150 and t>5100000000]
    data={}
    use=min(pairs,key=lambda row:abs(row[1][0]-150.0))
    for key,i in (("raw",2),("camera_aided",3)):
        lateral=[float(r[i][1]-r[1][1]) for r in pairs]
        yaw=[math.degrees(wrap(r[i][2]-r[1][2])) for r in pairs]
        data[key]=dict(lateral_rmse_m=float(np.sqrt(np.mean(np.array(lateral)**2))),
           yaw_rmse_deg=float(np.sqrt(np.mean(np.array(yaw)**2))),
           y_error_at_nearest_150_m=float(use[i][1]-use[1][1]),
           yaw_error_at_nearest_150_deg=math.degrees(wrap(use[i][2]-use[1][2])))
    obs=[json.loads(s) for s in (a.offline/"survey_observations.jsonl").read_text().splitlines()]
    accepted=[x for x in obs if x["status"]=="accepted"]
    from collections import Counter
    data.update(matched_same_bag=len(pairs),true_x_nearest_150_m=float(use[1][0]),anchor_sim_s=anchor_t/1e9,
                detects=len(obs),accepted_camera_constraints=len(accepted),statuses=dict(Counter(x["status"] for x in obs)),
                true_robot_path_never_changes_in_this_comparison=True,ground_truth_csv_used_for_diagnostics_only=True)
    (a.offline/"same_bag_survey_comparison.json").write_text(json.dumps(data,indent=2)+"\n")
    print(json.dumps(data))
    assert len(pairs)>500 and len(accepted)>10 and use[1][0]>148


if __name__=="__main__":main()
