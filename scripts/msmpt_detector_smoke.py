"""Run the YOLO26n detector on one recorded ROS 2 RGB stream on the Pi."""
import csv
import json
import sqlite3
import sys
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import Image

bag, model, output = map(Path, sys.argv[1:4])
options = ort.SessionOptions()
options.intra_op_num_threads = 3
options.inter_op_num_threads = 1
options.log_severity_level = 3
session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
cv2.setNumThreads(1)
latencies = []
positive = 0
frames = 0
with sqlite3.connect(f"{bag.resolve().as_uri()}?mode=ro", uri=True) as db, output.open("w", newline="") as stream:
    rows = db.execute("SELECT m.data FROM messages m JOIN topics t ON t.id=m.topic_id WHERE t.name=? ORDER BY m.timestamp", ("/camera_1/color/image_raw",))
    writer = csv.writer(stream)
    writer.writerow(["frame", "stamp_ns", "score", "cx_fraction", "cy_fraction", "w_fraction", "h_fraction"])
    for (raw,) in rows:
        msg = deserialize_message(raw, Image)
        if msg.encoding != "rgb8":
            raise ValueError(msg.encoding)
        rgb = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width*3].reshape(msg.height, msg.width, 3)
        resized = cv2.resize(rgb, (640, 640), interpolation=cv2.INTER_LINEAR)
        tensor = np.ascontiguousarray(resized.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        t = perf_counter()
        logits, boxes = session.run(["logits", "pred_boxes"], {"pixel_values": tensor})
        latencies.append((perf_counter() - t) * 1000)
        scores = 1 / (1 + np.exp(-np.clip(logits[0, :, 0], -45, 45)))
        people = np.flatnonzero((scores >= 0.5) & (logits[0].argmax(axis=1) == 0))
        for ix in people:
            stamp = msg.header.stamp
            writer.writerow([frames, stamp.sec*10**9 + stamp.nanosec, float(scores[ix]), *map(float, boxes[0, ix])])
        positive += int(len(people) > 0)
        frames += 1
print(json.dumps({"frames": frames, "frames_with_person": positive, "p50_inference_ms": round(float(np.median(latencies[1:])), 1), "p95_inference_ms": round(float(np.percentile(latencies[1:], 95)), 1), "warmup_frames_excluded_from_timing": 1,"ort": ort.__version__, "opencv": cv2.__version__}))
