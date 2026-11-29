"""Read-only recomputation of trajectory metrics, using retained aligned positions."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path, help="Regression directory containing G105, Free2 etc.")
parser.add_argument("summary", type=Path, help="The retained fourteen-flight-summary.csv")
parser.add_argument("--output",type=Path, default=Path(__file__).with_name("regression-verification.json"))
args=parser.parse_args()

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def vectors(observations, names):
    return np.array([[float(row[key]) for key in names] for row in observations])

trajectory_checks = {}
for summary in rows(args.summary):
    seq = summary["flight"]
    report = {}
    inputs = []
    for key,folder in [("off", "off"),("qr","double_qr")]:
        base = args.archive/seq/folder
        stamps = rows(base/"input-timestamps.csv")
        inputs.append([(int(row["camera_ns"]),int(row["source_ns"])) for row in stamps])
        obs = rows(base/"raw-state.csv")
        state = vectors(obs, ("px","py","pz","qx","qy","qz","qw","vx","vy","vz","bgx","bgy","bgz","bax","bay","baz"))
        assert np.isfinite(state).all()
        distances = np.linalg.norm(np.diff(state[:,:3], axis=0),axis=1)
        idx = int(np.argmax(distances))
        max_distance = float(distances[idx])
        assert abs(max_distance-float(summary[f"{key}_max_pose_step_m"])) < 1e-7, (seq, key, max_distance)
        assert len(obs) == int(summary[f"{key}_published_rows"])
        report[key] = {"states":len(obs), "max_step_m":max_distance,
                       "dt_s":(int(obs[idx+1]["source_ns"])-int(obs[idx]["source_ns"]))*1e-9,
                       "first_source_ns":int(obs[0]["source_ns"])}
    assert inputs[0] == inputs[1]
    report["same_camera_and_source_timestamps"] = len(inputs[0])
    trajectory_checks[seq] = report
gps_samples=rows(args.archive/"G105/gps-series.csv")
gnss = {}
grid=None
for variant in ("x86_off","x86_double_qr","arm_off","arm_double_qr"):
    obs=[row for row in gps_samples if row["variant"]==variant]
    stamps = [int(row["source_ns"]) for row in obs]
    if grid is None: grid = stamps
    assert stamps == grid and len(grid) == 1960
    diff = vectors(obs, ("east","north","up"))-vectors(obs, ("gps_east","gps_north","gps_up"))
    gnss[variant]={"rms_xy_m":float(np.sqrt(np.mean(np.sum(diff[:,:2]**2,axis=1)))),
                   "rms_z_m":float(np.sqrt(np.mean(diff[:,2]**2)))}
for obs in rows(args.archive/"G105/gps-summary.csv"):
    for key, val in gnss[obs["variant"]].items():
        assert abs(float(obs[key])-val) < 1e-7
result = {"type":"Reanalysis of archived states and already-aligned GNSS positions; no new hardware or full VIO executions",
          "complete_pairs":len(trajectory_checks), "series":trajectory_checks,"common_timestamps":len(grid),"G105":gnss}
args.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps({k:v for k,v in result.items() if k!="series"},indent=2))
