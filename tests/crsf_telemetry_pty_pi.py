"""End-to-end CRSF ROS node check on a Linux pseudo-terminal, no radio needed.

Run after sourcing /opt/ros/jazzy/setup.bash and the Sirius workspace.
"""

import math
import os
import pty
import struct
import time
import tty

import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sirius_interfaces.msg import GnssPvt, RcState
from sirius_rc.crsf_reader_node import CrsfNode
from sirius_rc.crsf_telemetry import crc8


def frame(frame_type, payload):
    body = bytes((frame_type,)) + payload
    return bytes((0xC8, len(body) + 1)) + body + bytes((crc8(body),))


def rc_frame():
    packed = sum(992 << (11 * channel) for channel in range(16))
    return frame(0x16, packed.to_bytes(22, 'little'))


def link_frame():
    return frame(0x14, bytes((0, 0, 100)) + bytes(7))


def pop_frames(buffer):
    result = []
    while buffer:
        if buffer[0] != 0xC8:
            del buffer[0]
            continue
        if len(buffer) < 2:
            break
        length = buffer[1]
        if not 2 <= length <= 62:
            del buffer[0]
            continue
        end = length + 2
        if len(buffer) < end:
            break
        item = bytes(buffer[:end])
        del buffer[:end]
        if crc8(item[2:-1]) == item[-1]:
            result.append(item)
    return result


def main():
    master_fd, slave_fd = pty.openpty()
    tty.setraw(slave_fd)
    os.set_blocking(master_fd, False)
    slave_name = os.ttyname(slave_fd)
    rclpy.init(args=['--ros-args', '-p', f'port:={slave_name}'])
    reader = CrsfNode()
    source = Node('crsf_telemetry_pty_source')
    publisher = source.create_publisher(GnssPvt, '/sensors/gnss/pvt',
                                        qos_profile_sensor_data)
    rc_samples = []
    source.create_subscription(RcState, '/rc/state', rc_samples.append, 10)
    executor = SingleThreadedExecutor()
    executor.add_node(reader)
    executor.add_node(source)
    serial_bytes = bytearray()
    telemetry = []
    t0 = time.monotonic()
    next_rc = next_gnss = t0
    try:
        while time.monotonic() - t0 < 5.0:
            now = time.monotonic()
            if now >= next_rc:
                os.write(master_fd, rc_frame() + link_frame())
                next_rc = now + 0.03
            if now >= next_gnss:
                gnss = GnssPvt()
                gnss.header.stamp = source.get_clock().now().to_msg()
                gnss.valid_3d = now - t0 < 2.5
                gnss.latitude_deg = 55.75 if gnss.valid_3d else math.nan
                gnss.longitude_deg = 37.6173 if gnss.valid_3d else math.nan
                gnss.altitude_msl_m = 173.0 if gnss.valid_3d else math.nan
                gnss.ground_speed_mps = 2.5 if gnss.valid_3d else math.nan
                gnss.heading_motion_deg = 90.0 if gnss.valid_3d else math.nan
                gnss.satellites_used = 12 if gnss.valid_3d else 0
                publisher.publish(gnss)
                next_gnss = now + 0.1
            executor.spin_once(timeout_sec=0.01)
            try:
                serial_bytes.extend(os.read(master_fd, 4096))
            except BlockingIOError:
                pass
            telemetry.extend(pop_frames(serial_bytes))
        statuses = [item[3:-2].decode('ascii') for item in telemetry
                    if item[2] == 0x21 and item[-2] == 0]
        gps = [item for item in telemetry if item[2] == 0x02]
        assert any(sample.valid and sample.channels[0] == 992
                   for sample in rc_samples), 'RC input did not survive the duplex path'
        assert 'GNSS FIX' in statuses and 'GNSS NO FIX' in statuses, statuses
        assert gps, 'No CRSF GPS frame emitted'
        decoded = struct.unpack('>iiHHHB', gps[0][3:-1])
        assert decoded == (557500000, 376173000, 90, 9000, 1173, 12), decoded
        print('PTY_PASS', f'rc_samples={len(rc_samples)}',
              f'gps_frames={len(gps)}', f'statuses={statuses}',
              f'first_gps={gps[0].hex()}')
    finally:
        reader.close_device()
        executor.remove_node(reader)
        executor.remove_node(source)
        reader.destroy_node()
        source.destroy_node()
        rclpy.try_shutdown()
        os.close(master_fd)
        os.close(slave_fd)


if __name__ == '__main__':
    main()
