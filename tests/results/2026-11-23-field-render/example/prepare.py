"""Build the small two-session demonstration from real archived D435i frames."""

import csv
import json
import zipfile
from decimal import Decimal
from pathlib import Path

import cv2
import numpy as np


here = Path(__file__).resolve().parent
results = here.parents[1]
first = results / "2026-11-23-d435i-laptop"
second = results / "2026-11-23-d435i-batch/window-study/hong-154128"
inputs = here / "inputs"
inputs.mkdir(exist_ok=True)


def csv_write(name, columns, rows):
    with (inputs / name).open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out)
        writer.writerow(columns)
        writer.writerows(rows)


def nano(stamp):
    return int((Decimal(stamp) * 1_000_000_000).to_integral_value())


# The contact sheet contains genuine left IR thumbnails at printed acquisition times.
# Recover the timestamp of each tile in the corrected camera clock of the measured run.
sheet = cv2.imread(str(first / "init-study/keyframes.jpg"))
assert sheet.shape[:2] == (360, 1680)
source = next((first / "time-alignment").glob("*-stereo-vo-step1.csv"))
with source.open(encoding="utf8") as handle:
    clock = list(csv.DictReader(handle))
frame_clock = []
for i, sec in enumerate(range(55, 61)):
    row = min(
        clock,
        key=lambda r: abs(float(r["sdk_stamp_epoch_s"]) - 1795429958.195722 - sec),
    )
    # Backend timestamps have millisecond precision. Avoid binary-float formatting noise.
    stamp = round(float(row["corrected_stamp_epoch_s"]) * 1000) * 1_000_000
    crop = sheet[25:180, (i + 1) * 240 : (i + 2) * 240]
    file = f"ir-133234-{i}.png"
    assert cv2.imwrite(str(inputs / file), crop)
    frame_clock.append([i, stamp, file])
csv_write("walk.csv", ["frame_index", "stamp_ns", "path"], frame_clock)
with (first / "verified-profile/measured/traj.csv").open(encoding="utf8") as handle:
    poses = [
        [nano(r["stamp_s"]), r["x"], r["y"], r["z"]]
        for r in csv.DictReader(handle)
        if frame_clock[0][1] <= nano(r["stamp_s"]) <= frame_clock[-1][1]
    ]
csv_write("walk-poses.csv", ["stamp_ns", "x", "y", "z"], poses)

# Independent capture, the first second precedes the first Hong pose. Show this as observed.
with zipfile.ZipFile(second / "first-26s-frames.zip") as archive:
    entries = sorted(k for k in archive.namelist() if k.endswith("-1.raw"))[:2]
    cap = cv2.VideoWriter(
        str(inputs / "startup.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 1, (640, 480)
    )
    assert cap.isOpened()
    try:
        for name in entries:
            src = np.frombuffer(archive.read(name), np.uint8).reshape(480, 640)
            cap.write(cv2.cvtColor(src, cv2.COLOR_GRAY2BGR))
    finally:
        cap.release()
    csv_write(
        "startup.csv",
        ["frame_index", "stamp_ns"],
        [(i, nano(name.split("-")[0])) for i, name in enumerate(entries)],
    )

manifest = {
    "title": "Визуально-инерциальная одометрия",
    "transition_s": 1.5,
    "sessions": [
        {
            "name": "13:32:34 · архивные кадры, 1 Гц",
            "frames_csv": "inputs/walk.csv",
            "frames_dir": "inputs",
            "poses": "inputs/walk-poses.csv",
            "max_frame_age_s": 1.05,
        },
        {
            "name": "15:41:28 · запуск камеры, 1 Гц",
            "frames_csv": "inputs/startup.csv",
            "video": "inputs/startup.avi",
            "max_frame_age_s": 1.05,
        },
    ],
}
(here / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
