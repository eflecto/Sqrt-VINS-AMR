import struct

from diagnostic_msgs.msg import DiagnosticStatus
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import MagneticField
from smbus import SMBus
from .driver import HardwareNode, run


class CompassNode(HardwareNode):
    def __init__(self):
        super().__init__('qmc5883l_node', 0.025)
        self.bus = self.declare_parameter('bus', 1).value
        self.address = self.declare_parameter('address', 0x0D).value
        self.frame = self.declare_parameter('frame_id', 'mag_link').value
        self.hardware_id = f'/dev/i2c-{self.bus}@{self.address:#x}'
        self.pub = self.create_publisher(MagneticField, '/sensors/mag', qos_profile_sensor_data)

    def open_device(self):
        bus = SMBus(self.bus)
        try:
            if bus.read_byte_data(self.address, 0x0D) != 0xFF:
                raise OSError('Unexpected QMC5883L chip ID')
            self.previous = [bus.read_byte_data(self.address, r) for r in (0x09, 0x0B)]
            try:
                bus.write_byte_data(self.address, 0x0B, 0x01)
                bus.write_byte_data(self.address, 0x09, 0x01)  # 10 Hz, +/-2 G, OSR 512
            except OSError:
                self.restore(bus)
                raise
            return bus
        except OSError:
            bus.close()
            raise

    def restore(self, bus):
        for reg, value in zip((0x09, 0x0B), self.previous):
            try:
                bus.write_byte_data(self.address, reg, value)
            except OSError as error:
                self.get_logger().warning(f'Could not restore register {reg:#x}: {error}')

    def close_device(self):
        if self.device is not None:
            self.restore(self.device)
        super().close_device()

    def poll(self):
        status = self.device.read_byte_data(self.address, 0x06)
        if not status & 3:
            return
        raw = bytes(self.device.read_i2c_block_data(self.address, 0, 6))
        if status & 2:
            self.report('Magnetic field overflow', DiagnosticStatus.WARN)
            return
        # +/-2 G range: 12000 counts/G and 1 G = 0.0001 T.
        x, y, z = (v / 120000000.0 for v in struct.unpack('<hhh', raw))
        msg = MagneticField()
        msg.header.frame_id = self.frame
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.magnetic_field.x, msg.magnetic_field.y, msg.magnetic_field.z = x, y, z
        self.pub.publish(msg)
        self.report('Magnetic field in sensor axes, uncalibrated')


def main():
    run(CompassNode)
