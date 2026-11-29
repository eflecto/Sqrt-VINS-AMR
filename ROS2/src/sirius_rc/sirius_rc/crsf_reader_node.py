import os
import time

from builtin_interfaces.msg import Time
from diagnostic_msgs.msg import DiagnosticStatus
from rclpy.qos import qos_profile_sensor_data
from sirius_interfaces.msg import GnssPvt, RcState
from sirius_sensors.driver import SerialNode, run
from .crsf_telemetry import crc8, gps_frame, status_frame
from .field_switches import FieldSwitches


class CrsfNode(SerialNode):
    def __init__(self):
        super().__init__('crsf_reader_node', '/dev/ttyAMA0', 420000)
        self.pub = self.create_publisher(RcState, '/rc/state', 1)
        self.channels = [0] * 16
        self.stamp = Time()
        self.quality = -1
        self.channels_at = self.quality_at = float('-inf')
        self.gnss = None
        self.gnss_at = self.telemetry_at = self.status_at = float('-inf')
        self.telemetry_enabled = self.declare_parameter('telemetry_enabled', True).value
        self.field = (FieldSwitches(os.environ['XDG_RUNTIME_DIR'])
                      if os.environ.get('SIRIUS_FIELD_SWITCHES') == '1' else None)
        self.create_subscription(GnssPvt, '/sensors/gnss/pvt', self.on_gnss,
                                 qos_profile_sensor_data)
        self.create_timer(0.02, self.publish_state)

    def on_gnss(self, msg):
        self.gnss = msg
        self.gnss_at = time.monotonic()

    def open_device(self):
        device = super().open_device()
        device.write_timeout = 0.05
        return device

    def close_device(self):
        super().close_device()
        self.channels_at = self.quality_at = float('-inf')

    def poll(self):
        self.send_telemetry_if_due()
        self.send_status_if_due()
        buf = self.buffer
        buf.extend(self.device.read(8192))
        now = time.monotonic()
        # Flight-controller destination, as observed on the ELRS output.
        while buf:
            idx = buf.find(b'\xc8')
            if idx < 0:
                buf.clear()
                return
            del buf[:idx]
            if len(buf) < 2:
                return
            size = buf[1]
            if not 2 <= size <= 62:
                del buf[:1]
                continue
            end = size + 2
            if len(buf) < end:
                return
            if crc8(buf[2:end - 1]) != buf[end - 1]:
                del buf[:1]
                continue
            if buf[2] == 0x16 and size == 24:
                packed = int.from_bytes(buf[3:end - 1], 'little')
                self.channels = [(packed >> (11 * i)) & 0x7FF for i in range(16)]
                self.channels_at = now
                self.stamp = self.get_clock().now().to_msg()
            elif buf[2] == 0x14 and size == 12 and buf[5] <= 100:
                self.quality = buf[5]
                self.quality_at = now
            del buf[:end]

    def send_telemetry_if_due(self):
        if not self.telemetry_enabled or self.gnss is None:
            return
        now = time.monotonic()
        if (now - self.telemetry_at < 1.0 or now - self.gnss_at > 1.0 or
                now - self.channels_at > 0.1 or not self.gnss.valid_3d):
            return
        try:
            frame = gps_frame(
                self.gnss.latitude_deg, self.gnss.longitude_deg,
                self.gnss.ground_speed_mps, self.gnss.heading_motion_deg,
                self.gnss.altitude_msl_m, self.gnss.satellites_used)
        except ValueError as error:
            self.get_logger().warning(str(error), throttle_duration_sec=5.0)
            return
        self.device.write(frame)
        self.telemetry_at = now

    def send_status_if_due(self):
        if not self.telemetry_enabled:
            return
        now = time.monotonic()
        if now - self.status_at < 2.0 or now - self.channels_at > 0.1:
            return
        if self.field is not None:
            label = self.field.recording_label()
        elif self.gnss is None or now - self.gnss_at > 2.0:
            label = 'GNSS WAIT'
        else:
            label = 'GNSS FIX' if self.gnss.valid_3d else 'GNSS NO FIX'
        self.device.write(status_frame(label))
        self.status_at = now

    def publish_state(self):
        now = time.monotonic()
        msg = RcState()
        msg.header.stamp = self.stamp
        msg.channels = self.channels
        msg.channels_fresh = now - self.channels_at < 0.1
        msg.uplink_quality = self.quality if now - self.quality_at < 0.5 else -1
        msg.valid = msg.channels_fresh and msg.uplink_quality > 0
        self.pub.publish(msg)
        if self.field is not None:
            self.field.update(self.channels, msg.valid)
        if msg.channels_fresh:
            self.report(f'Uplink quality={msg.uplink_quality}',
                        DiagnosticStatus.OK if msg.valid else DiagnosticStatus.WARN)


def main():
    run(CrsfNode)
