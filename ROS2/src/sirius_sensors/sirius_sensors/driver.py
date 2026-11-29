"""Polling and diagnostics shared by the physical sensor drivers."""
import time

import rclpy
import serial
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node


class HardwareNode(Node):
    def __init__(self, name, period):
        super().__init__(name)
        self.device = None
        self.retry_at = 0.0
        self.last_sample = None
        self.detail = 'Waiting for device'
        self.level = DiagnosticStatus.WARN
        self.diag = self.create_publisher(DiagnosticArray, '/diagnostics', 10)
        self.create_timer(period, self.tick)
        self.create_timer(1.0, self.diagnostics)

    def tick(self):
        now = time.monotonic()
        try:
            if self.device is None:
                if now < self.retry_at:
                    return
                self.device = self.open_device()
                self.detail = 'Waiting for samples'
                self.level = DiagnosticStatus.WARN
            self.poll()
        except OSError as error:
            self.close_device()
            self.detail = str(error)
            self.level = DiagnosticStatus.ERROR
            self.retry_at = now + 1.0
            self.get_logger().warning(self.detail, throttle_duration_sec=5.0)

    def report(self, detail, level=DiagnosticStatus.OK):
        self.last_sample = time.monotonic()
        self.detail = detail
        self.level = level

    def diagnostics(self):
        status = DiagnosticStatus(name=self.get_name(), hardware_id=self.hardware_id,
                                  level=self.level, message=self.detail)
        if self.device is not None and (self.last_sample is None or
                                       time.monotonic() - self.last_sample > 2.0):
            status.level = DiagnosticStatus.STALE
            status.message = 'No recent valid samples'
        msg = DiagnosticArray(status=[status])
        msg.header.stamp = self.get_clock().now().to_msg()
        self.diag.publish(msg)

    def close_device(self):
        if self.device is not None:
            self.device.close()
            self.device = None
        self.last_sample = None


class SerialNode(HardwareNode):
    def __init__(self, name, port, baudrate):
        super().__init__(name, 0.01)
        self.hardware_id = self.declare_parameter('port', port).value
        self.baudrate = self.declare_parameter('baudrate', baudrate).value
        self.buffer = bytearray()

    def open_device(self):
        self.buffer.clear()
        return serial.Serial(self.hardware_id, self.baudrate, timeout=0, exclusive=True)


def run(node_type):
    rclpy.init()
    node = node_type()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        try:
            node.close_device()
        finally:
            node.destroy_node()
            rclpy.try_shutdown()
