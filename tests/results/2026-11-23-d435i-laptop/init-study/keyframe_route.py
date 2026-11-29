"""Select a sparse, well-supported chain of stereo keyframes across motion blur."""
import csv
import json
import cv2
import numpy as np
from scipy.spatial.transform import Rotation
import keyframe_check as k


def estimate(offset):
    times = np.r_[0, np.arange(55.3 + offset, 56.7, 0.4), np.arange(56.7 + offset, 59.9, 0.20),
                  np.arange(59.9 + offset, 67.3, 0.58), 67.616]
    keys = [k.nearest(t) for t in times]
    parent = [None] * len(keys)
    costs = [float("inf")] * len(keys)
    costs[0] = 0
    failed = []
    for j in range(1, len(keys)):
        for i in range(max(0, j-4),j):
            if not np.isfinite(costs[i]):
                continue
            row = k.compare(keys[i], keys[j], rotations=True)
            n = row.get("inliers",0)
            if n < 12 or row.get("tracked_area_fraction",0) < 0.018 or row.get("inverse_agreement_m",1) > 0.15:
                failed.append((round(times[i],3),round(times[j],3),n))
                continue
            score = costs[i] + 0.025 + 1 / np.sqrt(n) + 4 * row["inverse_agreement_m"]
            if score < costs[j]:
                costs[j] = score
                parent[j] = (i,row)
    j = max(i for i,c in enumerate(costs) if np.isfinite(c))
    last = j
    rows = []
    while j:
        j, row = parent[j]
        rows.append(row)
    rows.reverse()
    p = np.zeros(3)
    rot = np.eye(3)
    for row in rows:
        p += rot @ row["translation_m"]
        rot = rot @ row["rotation_B_to_A"]
        row["from_start_xyz_m"] = p.tolist()
        row["height_m"] = float(p @ k.up)
    return dict(offset=offset,ok=last==len(keys)-1,span_s=float(times[last]),segments=rows,
                failed_edges=failed)


k.sift = cv2.SIFT_create(nfeatures=3200, contrastThreshold=0.015)
out = []
for offset in [0,0.094]:
    c = estimate(offset)
    print(offset, c["ok"], c["span_s"], c["segments"][-1]["from_start_xyz_m"],flush=True)
    out.append(c)
    (k.here/"keyframe_route.json").write_text(json.dumps(out,indent=2)+"\n", encoding="utf-8")

# Rotate only the independent image-based positions into the original VIO world
# convention using its first orientation. Its position estimates are unused.
pose0 = np.genfromtxt(k.here.parent / "trajectory.csv", delimiter=",", names=True)[0]
world_from_start = Rotation.from_quat([pose0[x] for x in ("qx","qy","qz","qw")]).as_matrix()
imu_from_camera = np.array([-0.00552000012249,0.00510000018403,0.0117399999872])
with (k.here/"keyframe_positions.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["chain","seconds_from_first_vio","world_x_m","world_y_m","world_z_m","bidirectional_inliers"])
    for i, c in enumerate(out):
        writer.writerow([i,0,0,0,0,""])
        rot = np.eye(3)
        for row in c["segments"]:
            rot = rot @ row["rotation_B_to_A"]
            p = row["from_start_xyz_m"] + (np.eye(3) - rot) @ imu_from_camera
            writer.writerow([i,row["t1"], *(world_from_start @ p), row["inliers"]])
