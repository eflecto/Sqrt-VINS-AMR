"""Estimate start-to-end displacement along independently sampled sparse keyframe chains."""
import json
import numpy as np
from keyframe_check import compare, here, nearest, reference, up


def chain(step, offset):
    times = list(np.arange(55 + offset, 67.4, step)) + [67.616]
    keys = [reference] + [nearest(t) for t in times]
    p = np.zeros(3)
    R = np.eye(3)
    segments = []
    for a, b in zip(keys, keys[1:]):
        row = compare(a, b, rotations=True)
        segments.append(row)
        if row.get("inliers", 0) < 8 or row.get("tracked_area_fraction", 0) < 0.01:
            break
        p += R @ row["translation_m"]
        R = R @ row["rotation_B_to_A"]
        row["from_start_xyz_m"] = p.tolist()
        row["height_m"] = float(p @ up)
    ok = all("height_m" in row for row in segments) and segments[-1]["b"] == keys[-1]
    return dict(step_s=step, offset_s=offset, ok=ok, segments=segments)


results = [chain(0.55, 0.13), chain(0.38, 0.0), chain(0.86, 0.2)]
for c in results:
    end = c["segments"][-1]
    print(c["ok"], c["step_s"], end["t1"], end.get("from_start_xyz_m"),
          min(r.get("inliers", 0) for r in c["segments"]),
          max(r.get("inverse_agreement_m", 0) for r in c["segments"]))
(here / "keyframe_segments.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
