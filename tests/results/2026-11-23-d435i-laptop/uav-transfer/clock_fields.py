"""Compare saved SDK and backend timestamps without assigning an exposure time."""
import argparse
import csv
import sqlite3
import sys
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    db = sqlite3.connect(args.capture.resolve().as_uri() + "?mode=ro", uri=True)
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["stream", "samples", "min_ms", "p05_ms", "p25_ms", "median_ms",
                     "p75_ms", "p95_ms", "max_ms", "backend_nonincreasing"])
    for stream in ("Infrared_1", "Infrared_2", "Gyro_0", "Accel_0"):
        name = f"%/{stream}/%/metadata"
        topic = db.execute("SELECT id FROM topics WHERE name LIKE ?", (name,)).fetchone()[0]
        measurements = []
        for (raw,) in db.execute("SELECT data FROM messages WHERE topic_id=? ORDER BY id", (topic,)):
            fields = dict(item.split("=", 1) for item in raw[8:].strip(b"\0").decode().split(";") if "=" in item)
            if fields["timestamp_domain"] in {"System Time", "Global Time"}:
                measurements.append([float(fields[key].replace(",", ".")) for key in ("timestamp", "Backend Timestamp")])
        sdk, backend = np.asarray(measurements).T
        quantiles = np.percentile(sdk - backend, [0, 5, 25, 50, 75, 95, 100])
        output.writerow([stream, len(sdk), *[f"{q:.2f}" for q in quantiles], int((np.diff(backend) <= 0).sum())])
    db.close()


if __name__ == "__main__":
    main()
