import csv
import gzip
import itertools
import json
import math
import sys
from pathlib import Path


def main(folder):
    info = json.loads((folder / "input.json").read_text())
    origin = info["first_header_ns"][1] / 1e9
    with (folder / "state.csv").open() as stream:
        poses = []
        for row in csv.DictReader(stream):
            poses.append([float(row[k]) for k in ("stamp_s","x","y","z","vx","vy","vz")])
    if any(not math.isfinite(value) for row in poses for value in row):
        raise ValueError("Nonfinite state")
    if any(b[0] <= a[0] for a,b in zip(poses,poses[1:])):
        raise ValueError("Nonmonotonic published states")
    frames = points = 0
    counts = []
    image_stamps = []
    with gzip.open(folder / "tracks.csv.gz","rt") as stream:
        for t, rows in itertools.groupby(csv.DictReader(stream), lambda r: float(r["stamp_s"])):
            ids = set()
            for row in rows:
                ident = int(row["id"])
                if ident in ids:
                    raise ValueError("Repeated ID in left frame")
                ids.add(ident)
                if not (0 <= float(row["u"]) < 640 and 0 <= float(row["v"]) < 480):
                    raise ValueError("Invalid pixel")
            image_stamps.append(t)
            frames += 1
            points += len(ids)
            counts.append(len(ids))
    if any(b <= a for a,b in zip(image_stamps,image_stamps[1:])):
        raise ValueError("Nonmonotonic feature frame stamps")
    summary = dict(bag=info["bag"],origin_s=origin,origin_definition="first recorded left camera header stamp",
                   pose_count=len(poses),track_frames=frames,track_observations=points,
                   median_tracks=sorted(counts)[len(counts)//2] if counts else None,
                   frames_fed=info["stats"].get("pairs_fed",0),
                   omitted_stereo=info["stats"].get("stereo_without_imu_bracket",0),
                   static_trace=next((x for x in (folder / "vio.log").read_text(errors="replace").splitlines()
                                      if "STATIC_SUCCESS" in x),None))
    if poses:
        p0=poses[0]
        summary.update(start_s=p0[0]-origin,end_s=poses[-1][0]-origin,
                       displacement_m=[poses[-1][k]-p0[k] for k in (1,2,3)],
                       path_length_m=sum(math.dist(a[1:4],b[1:4]) for a,b in zip(poses,poses[1:])),
                       z_min_m=min(r[3]-p0[3] for r in poses),z_max_m=max(r[3]-p0[3] for r in poses),
                       max_speed_m_s=max(math.hypot(*r[4:]) for r in poses),
                       max_pose_gap_s=max((b[0]-a[0] for a,b in zip(poses,poses[1:])), default=0))
    (folder / "metrics.json").write_text(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
