"""ROS 2 node for automatic person acquisition and 2D tracking."""

import cv2
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image
from sirius_interfaces.msg import TargetTrack2D
from std_srvs.srv import Trigger

from .tracker import PersonTracker
from .identity_tracker import IdentityTracker


class PersonTrackerNode(Node):
    def __init__(self):
        super().__init__('person_tracker_node')
        self.declare_parameter('model_path', '')
        installed_reid = Path.home() / 'sirius_ws/models/osnet-msmt17-b1.onnx'
        self.declare_parameter('reid_model_path', str(installed_reid) if installed_reid.is_file() else '')
        self.declare_parameter('image_topic', '/camera/camera/color/image_raw')
        self.declare_parameter('depth_topic', '/camera/camera/aligned_depth_to_color/image_raw')
        self.declare_parameter('max_depth_age', 0.12)
        self.declare_parameter('detection_interval', 5)
        self.declare_parameter('confirmation_count', 3)
        self.declare_parameter('stable_time', 1.0)
        self.declare_parameter('center_scale', 0.35)
        self.declare_parameter('distance_scale', 2.0)
        self.declare_parameter('center_weight', 0.4)
        self.declare_parameter('distance_weight', 0.35)
        self.declare_parameter('time_weight', 0.25)
        self.declare_parameter('minimum_margin', 0.08)
        self.declare_parameter('max_center_speed', 0.15)
        self.declare_parameter('max_depth_speed', 0.5)
        self.declare_parameter('max_candidate_gap', 1.0)
        self.declare_parameter('score_threshold', 0.5)
        self.declare_parameter('inference_threads', 2)
        reid = self.get_parameter('reid_model_path').value
        engine = IdentityTracker if reid else PersonTracker
        self.engine = engine(
            self.get_parameter('model_path').value,
            **({'reid_model_path': reid} if reid else {}),
            detection_interval=self.get_parameter('detection_interval').value,
            confirmation_count=self.get_parameter('confirmation_count').value,
            stable_time=self.get_parameter('stable_time').value,
            selection_options={
                'center_scale': self.get_parameter('center_scale').value,
                'distance_scale': self.get_parameter('distance_scale').value,
                'center_weight': self.get_parameter('center_weight').value,
                'distance_weight': self.get_parameter('distance_weight').value,
                'time_weight': self.get_parameter('time_weight').value,
                'minimum_margin': self.get_parameter('minimum_margin').value,
                'max_center_speed': self.get_parameter('max_center_speed').value,
                'max_depth_speed': self.get_parameter('max_depth_speed').value,
                'max_gap': self.get_parameter('max_candidate_gap').value,
            },
            score_threshold=self.get_parameter('score_threshold').value,
            threads=self.get_parameter('inference_threads').value,
        )
        self.publisher = self.create_publisher(TargetTrack2D, '/perception/target_2d', 10)
        self.depth_message = None
        sensor_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.subscription = self.create_subscription(
            Image, self.get_parameter('image_topic').value, self.on_image, sensor_qos
        )
        self.depth_subscription = self.create_subscription(
            Image, self.get_parameter('depth_topic').value, self.on_depth, sensor_qos
        )
        self.reset_service = self.create_service(Trigger, '~/reset', self.on_reset)

    def on_reset(self, request, response):
        self.engine.reset()
        response.success = True
        response.message = 'Target selection reset'
        return response

    def on_depth(self, message):
        self.depth_message = message

    def depth_for(self, stamp_ns):
        message = self.depth_message
        if message is None:
            return None, 0.001
        depth_ns = message.header.stamp.sec * 1_000_000_000 + message.header.stamp.nanosec
        if abs(stamp_ns - depth_ns) > self.get_parameter('max_depth_age').value * 1e9:
            return None, 0.001
        endian = '>' if message.is_bigendian else '<'
        if message.encoding == '16UC1':
            dtype, scale = np.dtype(endian + 'u2'), 0.001
        elif message.encoding == '32FC1':
            dtype, scale = np.dtype(endian + 'f4'), 1.0
        else:
            return None, 0.001
        if message.step < message.width * dtype.itemsize:
            return None, scale
        depth = np.ndarray(
            (message.height, message.width), dtype=dtype,
            buffer=message.data, strides=(message.step, dtype.itemsize)
        )
        return depth, scale

    def on_image(self, message):
        if message.encoding not in ('rgb8', 'bgr8') or message.step < message.width * 3:
            self.get_logger().error('Expected an rgb8 or bgr8 image')
            return
        try:
            pixels = np.frombuffer(message.data, dtype=np.uint8).reshape(message.height, message.step)
            rgb = pixels[:, :message.width * 3].reshape(message.height, message.width, 3)
            if message.encoding == 'bgr8':
                rgb = np.ascontiguousarray(rgb[:, :, ::-1])
            stamp_ns = message.header.stamp.sec * 1_000_000_000 + message.header.stamp.nanosec
            depth, scale = self.depth_for(stamp_ns)
            result = self.engine.update(rgb, stamp_ns, depth, scale)
        except (ValueError, RuntimeError, cv2.error) as error:
            self.get_logger().error(f'Image processing failed: {error}')
            self.engine.state = 'LOST'
            self.engine.box = None
            result = self.engine.result('NONE')
        output = TargetTrack2D()
        output.header = message.header
        output.state = getattr(TargetTrack2D, result['state'])
        # A reacquisition publishes the measured YOLO box through the existing ROS interface.
        source = 'YOLO' if result['source'] == 'REID' else result['source']
        output.source = getattr(TargetTrack2D, 'SOURCE_' + source)
        output.target_id = result['target_id']
        output.detector_score = result['score']
        output.acquisition_score = result['acquisition_score']
        output.acquisition_depth_m = result['acquisition_depth_m']
        output.acquisition_stable_seconds = result['acquisition_stable_seconds']
        output.last_detection.sec = result['last_detection_ns'] // 1_000_000_000
        output.last_detection.nanosec = result['last_detection_ns'] % 1_000_000_000
        if result['box'] is not None:
            x, y, width, height = result['box']
            output.center_x = float(x + width / 2)
            output.center_y = float(y + height / 2)
            output.width = float(width)
            output.height = float(height)
        self.publisher.publish(output)


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = PersonTrackerNode()
        try:
            rclpy.spin(node)
        except KeyboardInterrupt:
            pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
