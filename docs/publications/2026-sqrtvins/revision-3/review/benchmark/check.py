"""Recompute EuRoC quantities from the archived traces, matrices, and native clocks.

Usage: python check.py path/to/tests/results/2026-11-23-euroc path/to/reference.zip
Dependencies: Python 3.10+, NumPy. No published scores are used as inputs.
"""

import argparse
import csv
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
from statistics import median
from zipfile import ZipFile

import numpy as np

SEQUENCES = ("V1_01_easy", "V1_02_medium", "V1_03_difficult")
MODES = ("baseline", "qr")


def positions(blob):
    rows = list(csv.reader(StringIO(blob.decode())))[1:]
    time = np.array([int(row[0]) for row in rows], dtype=np.int64)
    xyz = np.array([row[1:4] for row in rows], dtype=np.float64)
    assert np.all(np.diff(time) > 0) and np.isfinite(xyz).all()
    return time, xyz


def align(estimate, reference):
    p = estimate - estimate.mean(axis=0)
    g = reference - reference.mean(axis=0)
    pxy = p[:, 0] + 1j * p[:, 1]
    gxy = g[:, 0] + 1j * g[:, 1]
    correlation = np.vdot(pxy, gxy)
    assert abs(correlation) > 0
    rotated = pxy * (correlation / abs(correlation))
    return np.column_stack((rotated.real, rotated.imag, p[:, 2])) + reference.mean(axis=0)


def rmse(residuals):
    return np.sqrt(np.mean(np.einsum("ij,ij->i", residuals, residuals)))


def read_case(archive, seq, mode, name):
    return archive.read(f"runs/{seq}-{mode}/{name}")


def trajectories(archive, groundtruth, seq):
    blob = groundtruth.read(f"{seq}/mav0/state_groundtruth_estimate0/data.csv")
    expected = archive.read(f"datasets/{seq}/reference-sha256.txt").split()[0].decode()
    assert hashlib.sha256(blob).hexdigest() == expected
    gt, ref = positions(blob)
    estimates = [positions(read_case(archive, seq, mode, "poses.csv")) for mode in MODES]
    pair_time, ix, iy = np.intersect1d(estimates[0][0], estimates[1][0], return_indices=True)
    assert len(pair_time) == len(estimates[0][0]) == len(estimates[1][0])

    # Align on identical accepted timestamps; reject extrapolation, accept exact endpoints.
    valid, synchronised = [], []
    exact, max_gap = 0, 0
    for j, t in enumerate(pair_time):
        hi = np.searchsorted(gt, t)
        if hi < len(gt) and gt[hi] == t:
            pos = ref[hi]
            exact += 1
        elif 0 < hi < len(gt) and gt[hi] - gt[hi - 1] <= 20_000_000:
            gap = gt[hi] - gt[hi - 1]
            alpha = (t - gt[hi - 1]) / gap
            pos = ref[hi - 1] * (1 - alpha) + ref[hi] * alpha
            max_gap = max(max_gap, gap)
        else:
            continue
        valid.append(j)
        synchronised.append(pos)
    ref = np.array(synchronised)
    aligned = [align(estimate[1][idx[valid]], ref) for estimate, idx in zip(estimates, (ix, iy))]
    scores = np.array([rmse(p - ref) for p in aligned])
    latency = []
    for mode in MODES:
        start, end, frame_count, poses, _ = map(int, read_case(archive, seq, mode, "coverage.txt").split())
        assert pair_time[-1] == end and len(pair_time) == poses
        assert int(read_case(archive, seq, mode, "init_frame_ns.txt")) == pair_time[0]
        latency.append((int(pair_time[0]) - start) / 1e9)
    assert latency[0] == latency[1]
    print("  frames/poses/reference/exact:", frame_count, len(pair_time), len(valid), exact,
          "max interpolated gap, ms:", float(max_gap) / 1e6)
    print("  sensor time to first pose, s:", latency[0])
    print("  ATE cm:", scores * 100, "difference QR minus baseline, mm:", np.diff(scores)[0] * 1000)
    print("  aligned pointwise RMS distance between trajectories, mm:", 1000 * rmse(aligned[0] - aligned[1]))


def first_step(archive, seq):
    def read(mode, name):
        return np.loadtxt(BytesIO(read_case(archive, seq, mode, name + ".txt")), dtype=np.float32)

    for field in ("H", "U", "r"):
        assert read("baseline", field).tobytes() == read("qr", field).tobytes()
    h, u, rhs = (read("baseline", field).astype(np.float64) for field in ("H", "U", "r"))
    a = h @ u.T
    b = np.vstack((a, np.eye(len(rhs))))
    lhs, singular, right_t = np.linalg.svd(b, full_matrices=False)
    solution = right_t.T @ ((lhs.T @ np.r_[rhs, np.zeros_like(rhs)]) / singular)
    dx = u.T @ solution
    outputs = [read(mode, "dx") for mode in MODES]
    errors = [np.linalg.norm(x - dx) / np.linalg.norm(dx) for x in outputs]
    llt = np.linalg.cholesky(np.eye(len(rhs)) + a @ a.T)
    weights = np.linalg.solve(llt.T, np.linalg.solve(llt, rhs))
    llt64 = (u.T @ (a.T @ weights)).astype(np.float32)
    matches = (llt64.view(np.uint32) == outputs[1].view(np.uint32)).sum()
    print("  relative errors:", *errors, "improvement:", errors[0] / errors[1])
    print("  min eigenvalue:", np.linalg.eigvalsh(read("baseline", "S").astype(float))[0],
          "LLT64 matches QR after cast:", matches)


def timing(raw, profile, accuracy, seq, pose_hashes):
    full = [r for r in csv.DictReader(StringIO(raw["times.csv"].decode())) if r["seq"] == seq]
    warmed = [r for r in csv.DictReader(StringIO(raw["inplace.csv"].decode())) if r["sequence"] == seq]
    assert len(full) == 8 and len(warmed) == 96
    warm_centres = []
    totals = {}
    for mode, label in zip(MODES, ("LLT32", "QR64")):
        binaries = np.loadtxt(BytesIO(read_case(accuracy, seq, mode, "dx.txt")), dtype="<f4").tobytes()
        centres = []
        for repeat in (1, 2):
            assert profile.read(f"inplace/{seq}.{mode}.{repeat}/dx.bin") == binaries
            rows = [r for r in warmed if int(r["repeat"]) == repeat and r["method"] == label]
            assert sorted(int(r["block"]) for r in rows) == list(range(24))
            centres.append(median(float(r["ns_per_call"]) / 1000 for r in rows))
        warm_centres.append(median(centres))
        rows = [r for r in full if r["mode"] == mode]
        assert sorted(int(r["order"]) for r in rows) == [1, 1, 2, 2]
        steps_ms, first_us = [], []
        calls = set()
        for r in rows:
            prefix = f"measurements/{seq}.{r['pair']}.{r['order']}.{mode}"
            assert hashlib.sha256(read_case(accuracy, seq, mode, "poses.csv")).hexdigest() == pose_hashes[prefix + "/poses.csv"]
            steps = list(csv.DictReader(StringIO(profile.read(prefix + "/steps.csv").decode())))
            assert all(row["dimension"] == "45" for row in steps)
            ns = [int(row["ns"]) for row in steps]
            assert len(ns) == int(r["solver_calls"])
            duration = sum(ns) / 1e6
            assert duration == float(r["kernel_total_ms"]) and ns[0] / 1000 == float(r["first_kernel_us"])
            pose_s, replay_s = map(float, profile.read(prefix + "/time.txt").split())
            assert pose_s == float(r["first_pose_wall_s"]) and replay_s == float(r["replay_wall_s"])
            totals[int(r["pair"]), mode] = replay_s
            steps_ms.append(duration)
            first_us.append(ns[0] / 1000)
            calls.add(len(ns))
        print(" ", mode, "calls / total solve ms / native first us:", calls, median(steps_ms), median(first_us))
    print("  warm us:", *warm_centres, "ratio:", warm_centres[1] / warm_centres[0])
    changes = [100 * (totals[n, "qr"] / totals[n, "baseline"] - 1) for n in range(1, 5)]
    print("  paired replay change, %:", changes, "median:", median(changes))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    with (ZipFile(args.data / "evidence.zip") as accuracy,
          ZipFile(args.data / "timing/profiling.zip") as profile,
          ZipFile(args.reference) as groundtruth):
        for archive in (accuracy, profile, groundtruth):
            assert archive.testzip() is None
        raw = {name: (args.data / "timing" / name).read_bytes() for name in ("times.csv", "inplace.csv")}
        assert all(value == profile.read(name) for name, value in raw.items())
        hashes = {}
        for row in profile.read("pose-hashes.txt").decode().splitlines():
            digest, path = row.split()
            hashes[path] = digest
        pairs = []
        for seq in SEQUENCES:
            print(seq)
            trajectories(accuracy, groundtruth, seq)
            first_step(accuracy, seq)
            pairs.extend(timing(raw, profile, accuracy, seq, hashes))
        print("pooled replay pairs: positive/n, median, min, max (%):",
              sum(p > 0 for p in pairs), len(pairs), median(pairs), min(pairs), max(pairs))


if __name__ == "__main__":
    main()
