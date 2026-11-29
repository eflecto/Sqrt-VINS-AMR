"""Measure the simultaneous two-ray triangulation condition number in D435i IR pairs."""
import argparse
import csv
import sqlite3
import struct
import sys
from pathlib import Path

import cv2
import numpy as np


def frames(db, stream):
    def topic_id(suffix):
        name = f"%/{stream}/%/{suffix}"
        return db.execute("SELECT id FROM topics WHERE name LIKE ?", (name,)).fetchone()[0]

    data = dict(db.execute("SELECT timestamp, id FROM messages WHERE topic_id=?", (topic_id("data"),)))
    result = {}
    metadata = db.execute("SELECT timestamp, data FROM messages WHERE topic_id=?", (topic_id("metadata"),))
    for storage_stamp, raw in metadata:
        if storage_stamp not in data:
            continue
        fields = dict(field.split("=", 1) for field in raw[8:].strip(b"\0").decode().split(";") if "=" in field)
        if fields["timestamp_domain"] in {"System Time", "Global Time"}:
            t = float(fields["timestamp"].replace(",", ".")) / 1000
            result[int(fields["Frame number"])] = (data[storage_stamp], t)
    return result


def image(db, message_id):
    raw = db.execute("SELECT data FROM messages WHERE id=?", (message_id,)).fetchone()[0]
    count = 640 * 480
    if struct.unpack_from("<II", raw, len(raw) - count - 8) != (640, count):
        raise ValueError("Unexpected serialized Y8 image step or size")
    return np.frombuffer(raw, np.uint8, count=count, offset=len(raw) - count).reshape(480, 640)


def unit_rays(pixels):
    focal = 384.845703125
    principal = np.array([315.533721924, 242.486587524])
    rays = np.column_stack(((pixels - principal) / focal, np.ones(len(pixels))))
    return rays / np.linalg.norm(rays, axis=1)[:, None]


def accepted_pairs(left, right):
    params = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))
    points = cv2.goodFeaturesToTrack(left, 360, 0.01, 10)
    match, forward, _ = cv2.calcOpticalFlowPyrLK(left, right, points, None, **params)
    check, backward, _ = cv2.calcOpticalFlowPyrLK(right, left, match, None, **params)
    p, q, back = [x.reshape(-1, 2) for x in (points, match, check)]
    mask = forward.ravel().astype(bool) & backward.ravel().astype(bool)
    mask &= np.linalg.norm(back - p, axis=1) < 0.7
    mask &= np.abs(p[:, 1] - q[:, 1]) < 0.75
    mask &= (p[:, 0] - q[:, 0]) > 0.5
    return p[mask].astype(np.float64), q[mask].astype(np.float64)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    db = sqlite3.connect(args.capture.resolve().as_uri() + "?mode=ro", uri=True)
    left = frames(db, "Infrared_1")
    right = frames(db, "Infrared_2")
    common = sorted(left.keys() & right.keys())
    start = left[common[0]][1]
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["target_sec", "actual_sec", "frame", "matched", "median_disparity_px", "median_condition",
                     "below_10000", "below_100000", "below_300000"])
    for second in (0, 1, 2, 3, 4, 5, 7, 10, 16, 30, 45, 58, 65):
        frame = min(common, key=lambda f: abs(left[f][1] - start - second))
        if left[frame][1] != right[frame][1]:
            raise ValueError("Left/right timestamps differ")
        p, q = accepted_pairs(image(db, left[frame][0]), image(db, right[frame][0]))
        # For A = (I-u uᵀ) + (I-v vᵀ), eigenvalues are 2 and 1 ± |u·v|.
        dots = np.einsum("ij,ij->i", unit_rays(p), unit_rays(q))
        condition = 2 / (1 - np.abs(dots))
        counts = [int((condition < limit).sum()) for limit in (10000, 100000, 300000)]
        output.writerow([second, f"{left[frame][1]-start:.6f}", frame, len(p),
                         f"{np.median(p[:, 0]-q[:, 0]):.3f}", f"{np.median(condition):.0f}", *counts])
    db.close()


if __name__ == "__main__":
    main()
