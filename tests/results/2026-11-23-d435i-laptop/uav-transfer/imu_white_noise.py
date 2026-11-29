"""Estimate short-tau noise density from contiguous samples of native D435i IMU."""
import argparse
import csv
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np


def sdk_stream(db, stream):
    def topic(suffix):
        name = f"%/{stream}/imu/{suffix}"
        return db.execute("SELECT id FROM topics WHERE name LIKE ?", (name,)).fetchone()[0]

    offset = 132 if stream == "Gyro_0" else 228
    xyz = {}
    for stamp, blob in db.execute("SELECT timestamp,data FROM messages WHERE topic_id=?", (topic("data"),)):
        if len(blob) != 324 or blob[:4] != b"\x00\x01\x00\x00":
            raise ValueError("Unexpected D435i IMU CDR layout for this capture")
        xyz[stamp] = struct.unpack_from("<3d", blob, offset)
    raw = []
    for stamp, blob in db.execute("SELECT timestamp,data FROM messages WHERE topic_id=? ORDER BY id", (topic("metadata"),)):
        if stamp not in xyz:
            continue
        fields = dict(item.split("=", 1) for item in blob[8:].strip(b"\0").decode().split(";") if "=" in item)
        # Hardware timestamp is in microseconds, regardless of the SDK display clock domain.
        raw.append((float(fields["Frame Timestamp"]) * 1e-6, int(fields["Frame number"]), *xyz[stamp]))
    return np.asarray(raw)


def short_allan(values, block):
    """Differences of adjacent non-overlapping means, sliding start by one sample."""
    sums = np.vstack((np.zeros(3), values.cumsum(axis=0)))
    return (sums[2 * block:] - 2 * sums[block:-block] + sums[:-2 * block]) / block


def summarize(output, label, sensor, times, numbers, values, start, stop):
    delta = np.diff(times)
    dt = np.median(delta[(delta > 0) & (np.diff(numbers) == 1)])
    gaps = np.flatnonzero((np.abs(delta - dt) > dt * 0.15) | (np.diff(numbers) != 1)) + 1
    group = np.zeros(len(times), dtype=int)
    group[gaps] = 1
    group = group.cumsum()
    elapsed = times - times[0]
    for block in [1, 2, 4, 8, 16, 32]:
        all_diffs = []
        windows = []
        for left in np.arange(start, stop, 2.0):
            selected = (elapsed >= left) & (elapsed < min(left + 2, stop))
            timeslice = []
            for gid in np.unique(group[selected]):
                segment = values[selected & (group == gid)]
                if len(segment) >= 2 * block:
                    timeslice.append(short_allan(segment, block))
            if timeslice:
                diff = np.vstack(timeslice)
                windows.append(np.sqrt(0.5 * dt * block * (diff ** 2).mean()))
                all_diffs.append(diff)
        if not all_diffs:
            continue
        diff = np.vstack(all_diffs)
        densities = np.sqrt(0.5 * dt * block * (diff ** 2).mean(axis=0))
        scalar = np.sqrt((densities ** 2).mean())
        output.writerow([label, sensor, f"{1/dt:.3f}", block, f"{dt*block:.6f}", len(diff),
                         *[f"{v:.9g}" for v in (*densities, scalar, *np.percentile(windows, [10, 50, 90]))]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("long_capture", type=Path)
    parser.add_argument("short_capture", type=Path)
    parser.add_argument("pi_static", type=Path)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["sequence", "sensor", "sample_hz", "samples_per_block", "tau_s", "adjacent_pairs",
                     "density_x", "density_y", "density_z", "density_isotropic_rms", "window_p10", "window_median", "window_p90"])
    for name, file, start, stop in [("win_motion_5_50", args.long_capture, 5, 50), ("win_short", args.short_capture, 0, 4)]:
        db = sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True)
        for sensor, stream in [("gyro", "Gyro_0"), ("accel", "Accel_0")]:
            raw = sdk_stream(db, stream)
            summarize(writer, name, sensor, raw[:, 0], raw[:, 1], raw[:, 2:5], start, stop)
        db.close()
    obs = np.load(args.pi_static)["observations"]
    for sensor, values in [("gyro", obs[:, 1:4]), ("accel_interpolated", obs[:, 4:7])]:
        summarize(writer, "pi_stationary", sensor, obs[:, 0], np.arange(len(obs)), values, 0, obs[-1, 0] - obs[0, 0])


if __name__ == "__main__":
    main()
