"""Publish a labelled camera image for the person-tracking RViz display."""

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image
from sirius_interfaces.msg import TargetTrack2D


class TrackingOverlay(Node):
    def __init__(self):
        super().__init__('tracking_overlay')
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.target = None
        self.sub_target = self.create_subscription(
            TargetTrack2D, '/perception/target_2d', self.on_target, 10
        )
        self.sub_image = self.create_subscription(
            Image, '/camera/camera/color/image_raw', self.on_image, qos
        )
        self.pub = self.create_publisher(Image, '/perception/tracking_image', qos)

    def on_target(self, message):
        self.target = message

    def on_image(self, message):
        if message.encoding not in ('rgb8', 'bgr8'):
            return
        pixels = np.frombuffer(message.data, np.uint8).reshape(message.height, message.step)
        image = pixels[:, :message.width * 3].reshape(message.height, message.width, 3).copy()
        if message.encoding == 'bgr8':
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        target = self.target
        status = 'WAITING FOR TRACKER'
        color = (255, 180, 0)
        if target is not None:
            now = message.header.stamp.sec + message.header.stamp.nanosec * 1e-9
            then = target.header.stamp.sec + target.header.stamp.nanosec * 1e-9
            if abs(now - then) <= 0.7:
                status = {0: 'SEARCHING', 1: 'TRACKING', 2: 'LOST'}.get(target.state, 'UNKNOWN')
                if target.state == TargetTrack2D.TRACKING:
                    color = (0, 255, 90)
                    x = round(target.center_x - target.width / 2)
                    y = round(target.center_y - target.height / 2)
                    cv2.rectangle(image, (x, y),
                                  (round(x + target.width), round(y + target.height)), color, 2)
                    status += f' ID {target.target_id}'
                elif target.state == TargetTrack2D.LOST:
                    color = (255, 75, 75)
            else:
                status = 'TRACKER DATA STALE'
        cv2.rectangle(image, (4, 4), (min(420, message.width - 1), 40), (0, 0, 0), -1)
        cv2.putText(image, status, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        output = Image()
        output.header = message.header
        output.height = message.height
        output.width = message.width
        output.encoding = 'rgb8'
        output.step = message.width * 3
        output.data = image.tobytes()
        self.pub.publish(output)


def main():
    rclpy.init()
    node = TrackingOverlay()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
