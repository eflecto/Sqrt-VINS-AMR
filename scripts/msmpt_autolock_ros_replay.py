"""ROS topic integration check using RGB-D frames from the MSMPT S2 bag."""

import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from realsense2_camera_msgs.msg import Extrinsics
from sensor_msgs.msg import CameraInfo, Image
from sirius_interfaces.msg import TargetTrack2D

from msmpt_autolock_replay import aligned_depth, first, images, stamp


def main():
    bag = Path(sys.argv[1])
    with sqlite3.connect(f'{bag.resolve().as_uri()}?mode=ro', uri=True) as db:
        color_info = first(db, '/camera_1/color/camera_info', CameraInfo)
        depth_info = first(db, '/camera_1/depth/camera_info', CameraInfo)
        extrinsics = first(db, '/camera_1/extrinsics/depth_to_color', Extrinsics)
        colors = images(db, '/camera_1/color/image_raw')[:21]
        depths = images(db, '/camera_1/depth/image_rect_raw')
    depths = sorted((stamp(message), message) for message in depths)
    rclpy.init()
    node = Node('autolock_replay_test')
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
    rgb_pub = node.create_publisher(Image, '/autolock_test/image', qos)
    depth_pub = node.create_publisher(Image, '/autolock_test/depth', qos)
    received = {}
    def on_target(message):
        received[stamp(message)] = message
    sub = node.create_subscription(TargetTrack2D, '/perception/target_2d', on_target, 10)
    try:
        deadline = time.monotonic() + 10
        while (rgb_pub.get_subscription_count() == 0 or depth_pub.get_subscription_count() == 0
               or sub.get_publisher_count() == 0) and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if not rgb_pub.get_subscription_count() or not depth_pub.get_subscription_count() or not sub.get_publisher_count():
            raise RuntimeError('Tracker topics did not appear')
        for index, color in enumerate(colors):
            temp = int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000
            if temp >= 75:
                print('Temperature limit reached', temp)
                break
            nearest_stamp, depth = min(depths, key=lambda p: abs(p[0] - stamp(color)))
            if abs(nearest_stamp - stamp(color)) > 120_000_000:
                continue
            aligned = aligned_depth(depth, depth_info, color_info, extrinsics).astype('<f4')
            depth_msg = Image()
            depth_msg.header = color.header
            depth_msg.height, depth_msg.width = aligned.shape
            depth_msg.encoding = '32FC1'
            depth_msg.step = depth_msg.width * 4
            depth_msg.data = np.ascontiguousarray(aligned).tobytes()
            deadline = time.monotonic() + 5
            next_publish = 0.0
            while stamp(color) not in received and time.monotonic() < deadline:
                if time.monotonic() >= next_publish:
                    depth_pub.publish(depth_msg)
                    time.sleep(0.1)
                    rgb_pub.publish(color)
                    next_publish = time.monotonic() + 0.7
                rclpy.spin_once(node, timeout_sec=0.1)
            result = received.get(stamp(color))
            if result is None:
                raise RuntimeError(f'No tracker result for frame {index}')
            print(index, result.state, result.source, result.target_id,
                  round(result.acquisition_depth_m, 2), temp, flush=True)
        print('received', len(received), 'frames')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
