"""Cross-check the paper's ATE using UZH RPG's alignment on both recorded trajectories."""

import argparse
import csv
import hashlib
import io
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np


def read_positions(raw):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    next(rows)
    return {int(t): np.array(xyz[:3], dtype=float) for t, *xyz in rows}


def match_reference(stamps, truth):
    times = np.array(sorted(truth), dtype=np.int64)
    matched, positions = [], []
    for stamp in stamps:
        i = times.searchsorted(stamp)
        if i < len(times) and times[i] == stamp:
            pos = truth[stamp]
        elif 0 < i < len(times) and times[i] - times[i - 1] <= 20_000_000:
            left, right = times[i - 1], times[i]
            frac = (stamp - left) / (right - left)
            pos = truth[left] + frac * (truth[right] - truth[left])
        else:
            continue
        matched.append(stamp)
        positions.append(pos)
    return matched, np.stack(positions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("references", type=Path, help="EuRoC V1_*/mav0/state_groundtruth_estimate0/data.csv in a ZIP")
    parser.add_argument("rpg_module_dir", type=Path, help="Directory containing upstream align_trajectory.py and transformations.py")
    args = parser.parse_args()
    sys.path.insert(0, str(args.rpg_module_dir.resolve(strict=True)))
    from align_trajectory import align_umeyama

    print("sequence,common_poses,baseline_ate_m,qr_ate_m,abs_difference_mm")
    with ZipFile(args.evidence) as data, ZipFile(args.references) as refs:
        for seq in ("V1_01_easy", "V1_02_medium", "V1_03_difficult"):
            reference = refs.read(f"{seq}/mav0/state_groundtruth_estimate0/data.csv")
            expected = data.read(f"datasets/{seq}/reference-sha256.txt").decode().split()[0]
            if hashlib.sha256(reference).hexdigest() != expected:
                raise ValueError(f"{seq}: reference hash mismatch")
            runs = [read_positions(data.read(f"runs/{seq}-{mode}/poses.csv")) for mode in ("baseline", "qr")]
            stamps, gt = match_reference(sorted(runs[0].keys() & runs[1].keys()), read_positions(reference))
            rmse = []
            for run in runs:
                positions = np.stack([run[t] for t in stamps])
                scale, rot, offset = align_umeyama(gt, positions, known_scale=True, yaw_only=True)
                residuals = scale * positions @ rot.T + offset - gt
                rmse.append(np.sqrt(np.mean(np.sum(residuals**2, axis=1))))
            print(f"{seq},{len(stamps)},{rmse[0]:.10f},{rmse[1]:.10f},{1000 * abs(rmse[0] - rmse[1]):.8f}")


if __name__ == "__main__":
    main()
