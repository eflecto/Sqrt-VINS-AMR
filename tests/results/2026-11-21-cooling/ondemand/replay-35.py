"""Replay recorded RGB-D frames through the same tracker used by the ROS node."""

import csv
import sqlite3
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from rclpy.serialization import deserialize_message
from realsense2_camera_msgs.msg import Extrinsics
from sensor_msgs.msg import CameraInfo, Image

from sirius_perception.tracker import PersonTracker


def stamp(message):
    return message.header.stamp.sec * 1_000_000_000 + message.header.stamp.nanosec


def first(db, topic, kind):
    row = db.execute(
        'SELECT m.data FROM messages m JOIN topics t ON m.topic_id=t.id '
        'WHERE t.name=? ORDER BY m.timestamp LIMIT 1', (topic,)
    ).fetchone()
    return deserialize_message(row[0], kind)


def images(db, topic):
    rows = db.execute(
        'SELECT m.data FROM messages m JOIN topics t ON m.topic_id=t.id '
        'WHERE t.name=? ORDER BY m.timestamp', (topic,)
    )
    return [deserialize_message(row[0], Image) for row in rows]


def aligned_depth(message, depth_info, color_info, extrinsics):
    depth = np.ndarray((message.height, message.width), dtype='<u2',
                       buffer=message.data, strides=(message.step, 2))
    y, x = np.nonzero(depth)
    z = depth[y, x].astype(np.float32) * 0.001
    k = depth_info.k.reshape(3, 3)
    points = np.column_stack(((x - k[0, 2]) * z / k[0, 0],
                              (y - k[1, 2]) * z / k[1, 1], z))
    rotation = np.asarray(extrinsics.rotation).reshape(3, 3, order='F')
    points = points @ rotation.T + np.asarray(extrinsics.translation)
    positive = points[:, 2] > 0
    points = points[positive]
    projected, _ = cv2.projectPoints(
        points, np.zeros(3), np.zeros(3),
        color_info.k.reshape(3, 3), np.asarray(color_info.d)
    )
    xy = np.rint(projected.reshape(-1, 2)).astype(np.int32)
    valid = ((xy[:, 0] >= 0) & (xy[:, 0] < color_info.width)
             & (xy[:, 1] >= 0) & (xy[:, 1] < color_info.height))
    xy = xy[valid]
    z = points[valid, 2]
    output = np.full(color_info.height * color_info.width, np.inf, dtype=np.float32)
    np.minimum.at(output, xy[:, 1] * color_info.width + xy[:, 0], z)
    output[~np.isfinite(output)] = 0
    return output.reshape(color_info.height, color_info.width)


def main():
    bag, model, output = map(Path, sys.argv[1:4])
    cv2.setNumThreads(1)
    with sqlite3.connect(f'{bag.resolve().as_uri()}?mode=ro', uri=True) as db:
        color_info = first(db, '/camera_1/color/camera_info', CameraInfo)
        depth_info = first(db, '/camera_1/depth/camera_info', CameraInfo)
        extrinsics = first(db, '/camera_1/extrinsics/depth_to_color', Extrinsics)
        colors = images(db, '/camera_1/color/image_raw')[:35]
        depths = images(db, '/camera_1/depth/image_rect_raw')
    valid_depths = sorted((stamp(message), message) for message in depths)
    tracker = PersonTracker(str(model), threads=2)
    times, temperatures = [], []
    with output.open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame', 'stamp_ns', 'depth_delta_ms', 'state', 'source',
                         'target_id', 'box', 'score', 'depth_m', 'stable_s',
                         'temperature_c', 'processing_ms'])
        for frame, message in enumerate(colors):
            temp = int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000
            if temp >= 75:
                print(f'Stopped early at {temp} C after {frame} frames', flush=True)
                break
            nearest_stamp, depth_message = min(valid_depths, key=lambda p: abs(p[0] - stamp(message)))
            delta_ms = abs(nearest_stamp - stamp(message)) / 1e6
            rgb = np.frombuffer(message.data, np.uint8).reshape(
                message.height, message.step)[:, :message.width * 3].reshape(message.height, message.width, 3)
            started = time.monotonic()
            detection_frame = tracker.frame_count % tracker.interval == 0
            if tracker.state == 'SEARCHING' and detection_frame and delta_ms <= 120:
                depth = aligned_depth(depth_message, depth_info, color_info, extrinsics)
            else:
                depth = None
            result = tracker.update(rgb, stamp(message), depth, 1.0)
            duration = (time.monotonic() - started) * 1000
            temperatures.append(temp)
            times.append(duration)
            writer.writerow([frame, stamp(message), round(delta_ms, 2), result['state'], result['source'],
                             result['target_id'], result['box'], result['acquisition_score'],
                             result['acquisition_depth_m'], result['acquisition_stable_seconds'],
                             temp, round(duration, 1)])
            stream.flush()
            print(frame, result['state'], result['source'], result['box'],
                  'depth', round(result['acquisition_depth_m'], 2),
                  'temp', temp, 'ms', round(duration), flush=True)
    if times:
        print('SUMMARY frames', len(times), 'max_temp', max(temperatures),
              'mean_ms', round(float(np.mean(times))), flush=True)


if __name__ == '__main__':
    main()
