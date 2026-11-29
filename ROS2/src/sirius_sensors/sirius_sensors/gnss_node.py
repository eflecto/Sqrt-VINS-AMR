import math
import struct

from diagnostic_msgs.msg import DiagnosticStatus
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import NavSatFix, NavSatStatus
from sirius_interfaces.msg import GnssPvt
from .driver import SerialNode, run


class GnssNode(SerialNode):
    def __init__(self):
        super().__init__('gnss_node', '/dev/ttyAMA4', 230400)
        self.frame = self.declare_parameter('frame_id', 'gnss_link').value
        self.pub = self.create_publisher(NavSatFix, '/sensors/gnss/fix', qos_profile_sensor_data)
        self.pvt_pub = self.create_publisher(GnssPvt, '/sensors/gnss/pvt', qos_profile_sensor_data)

    def poll(self):
        buf = self.buffer
        buf.extend(self.device.read(8192))
        # Find the fixed NAV-PVT header, ignoring other UBX classes on this stream.
        header = b'\xb5\x62\x01\x07\x5c\x00'
        while True:
            start = buf.find(header)
            if start < 0:
                del buf[:-5]
                return
            del buf[:start]
            if len(buf) < 100:
                return
            a = b = 0
            for value in buf[2:98]:
                a = (a + value) & 255
                b = (b + a) & 255
            if buf[98:100] != bytes((a, b)):
                del buf[:1]
                continue
            self.publish_fix(buf[6:98])
            del buf[:100]

    def publish_fix(self, payload):
        fix_type, flags, satellites = payload[20], payload[21], payload[23]
        valid = bool(flags & 1) and fix_type in (2, 3, 4) and not (payload[78] & 1)
        msg = NavSatFix()
        msg.header.frame_id = self.frame
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.status.status = NavSatStatus.STATUS_FIX if valid else NavSatStatus.STATUS_NO_FIX
        pvt = GnssPvt()
        pvt.header = msg.header
        pvt.valid_3d = valid and fix_type in (3, 4)
        pvt.satellites_used = satellites
        # NAV-PVT does not identify the constellations used in this solution.
        if valid:
            lon, lat, height = struct.unpack_from('<iii', payload, 24)
            msg.latitude = lat * 1e-7
            msg.longitude = lon * 1e-7
            msg.altitude = height * 0.001 if fix_type != 2 else math.nan
            if pvt.valid_3d:
                altitude_msl_mm = struct.unpack_from('<i', payload, 36)[0]
                ground_speed_mm_s = struct.unpack_from('<i', payload, 60)[0]
                heading_motion_e5 = struct.unpack_from('<i', payload, 64)[0]
                pvt.latitude_deg = msg.latitude
                pvt.longitude_deg = msg.longitude
                pvt.altitude_msl_m = altitude_msl_mm * 0.001
                pvt.ground_speed_mps = ground_speed_mm_s * 0.001
                pvt.heading_motion_deg = (heading_motion_e5 * 1e-5) % 360.0
        else:
            msg.latitude = msg.longitude = msg.altitude = math.nan
        if not pvt.valid_3d:
            pvt.latitude_deg = pvt.longitude_deg = math.nan
            pvt.altitude_msl_m = pvt.ground_speed_mps = pvt.heading_motion_deg = math.nan
        self.pub.publish(msg)
        self.pvt_pub.publish(pvt)
        self.report(f'fixType={fix_type}, satellites used={satellites}',
                    DiagnosticStatus.OK if valid else DiagnosticStatus.WARN)


def main():
    run(GnssNode)
