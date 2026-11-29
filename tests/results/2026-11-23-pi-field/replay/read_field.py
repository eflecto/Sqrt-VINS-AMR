"""Stream original camera and IMU header times from a closed ROS 2 bag."""
import heapq
import json
import os
import struct
import sys
from collections import Counter
from pathlib import Path

from rclpy.serialization import deserialize_message
from rosbag2_py import ConverterOptions, SequentialReader, StorageFilter, StorageOptions
from sensor_msgs.msg import Image, Imu


def header_ns(msg):
    return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec


def main():
    bag_path = Path(sys.argv[1])
    if not (bag_path / "metadata.yaml").is_file():
        raise ValueError("Closed bag metadata required")
    reader = SequentialReader()
    reader.open(StorageOptions(uri=str(bag_path), storage_id="mcap"), ConverterOptions("cdr", "cdr"))
    names = ["/camera/camera/" + x for x in ("imu", "infra1/image_rect_raw", "infra2/image_rect_raw")]
    if not set(names) <= {x.name for x in reader.get_all_topics_and_types()}:
        raise ValueError("Missing stereo or combined IMU topic")
    reader.set_filter(StorageFilter(topics=names))
    out = os.fdopen(3, "wb", buffering=1024 * 1024)
    stats = Counter()
    latest = [None] * 3
    first = [None] * 3
    partial = {}
    frames = []
    imu = []
    sent_last = None
    sent_previous = None
    frame_last = None
    dropped = []
    last_sweep = -10**30

    def feed_imu():
        nonlocal sent_previous, sent_last
        t, values = heapq.heappop(imu)
        if sent_last is not None and t <= sent_last:
            stats["obsolete_imu"] += 1
            return
        out.write(struct.pack("<c7d", b"I", t * 1.e-9, *values))
        sent_previous, sent_last = sent_last, t
        stats["imu_fed"] += 1

    def drain(limit):
        nonlocal frame_last
        while frames and frames[0][0] <= limit:
            t, left, right = heapq.heappop(frames)
            while imu and (sent_last is None or sent_last < t):
                feed_imu()
            if frame_last is not None and frame_last >= t:
                raise ValueError("Out-of-order stereo timestamps exceed reorder buffer")
            frame_last = t
            # Same IMU bracket rule as the standalone 25 ms gate on earlier walks.
            if (sent_previous is None or sent_last is None or not sent_previous < t <= sent_last
                    or sent_last - sent_previous > 25_000_000):
                stats["stereo_without_imu_bracket"] += 1
                dropped.append(t)
                continue
            out.write(struct.pack("<cd", b"C", t * 1.e-9))
            out.write(left)
            out.write(right)
            stats["pairs_fed"] += 1
        # IMUs following the last frame stay buffered until the next pair, so the
        # two bounding samples remain available even when ROS arrival order varies.

    while reader.has_next():
        topic, data, _ = reader.read_next()
        k = names.index(topic)
        m = deserialize_message(data, Imu if k == 0 else Image)
        t = header_ns(m)
        first[k] = t if first[k] is None else min(first[k], t)
        latest[k] = t if latest[k] is None else max(latest[k], t)
        stats[names[k]] += 1
        if k == 0:
            w, a = m.angular_velocity, m.linear_acceleration
            heapq.heappush(imu, (t, (w.x, w.y, w.z, a.x, a.y, a.z)))
        else:
            if (m.width,m.height,m.step,m.encoding) != (640,480,640,"mono8"):
                raise ValueError(f"Unexpected image dimensions or encoding: {m.width} {m.height} {m.step} {m.encoding}")
            pair = partial.setdefault(t, {})
            if k in pair:
                stats["duplicate_image"] += 1
                continue
            pair[k] = m.data.tobytes()
            if len(pair) == 2:
                del partial[t]
                heapq.heappush(frames,(t,pair[1],pair[2]))
        if all(v is not None for v in latest):
            limit = min(latest) - 250_000_000
            drain(limit)
            if limit - last_sweep > 1_000_000_000:
                expired = [p for p in partial if p < limit]
                for p in expired:
                    del partial[p]
                stats["unpaired_expired"] += len(expired)
                last_sweep = limit
    drain(10**30)
    while imu:
        feed_imu()
    stats["unpaired_at_end"] = len(partial)
    out.close()
    summary = dict(bag=str(bag_path), topic_names=names, first_header_ns=first, last_header_ns=latest,
                   stats=dict(stats), omitted_stereo_ns=dropped)
    Path("input.json").write_text(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()
