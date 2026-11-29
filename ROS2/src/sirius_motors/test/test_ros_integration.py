"""ROS integration against three virtual UARTs; never opens robot devices.

Run with a separate ROS_DOMAIN_ID, e.g. 173, to isolate the test publisher.
These tests skip on development machines without ROS and generated interfaces.
"""

import os
import struct
import time

import pytest

rclpy = pytest.importorskip('rclpy')
pytest.importorskip('sirius_interfaces.msg')

from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from sirius_interfaces.msg import RcState

from sirius_motors.motor_uart_node import MotorUartNode


def telemetry():
    payload = struct.pack('<HhhhhhhH', 0xABCD, 0, 0, 12, -13, 3800, 250, 0)
    checksum = 0
    for word in struct.unpack('<8H', payload):
        checksum ^= word
    return payload + struct.pack('<H', checksum)


class VirtualRobot:
    def __init__(self, *, dry_run=False, require_feedback=True):
        import pty

        self.fds = [pty.openpty() for _ in range(3)]
        self.masters = [pair[0] for pair in self.fds]
        self.ports = [os.ttyname(pair[1]) for pair in self.fds]
        for fd in self.masters:
            os.set_blocking(fd, False)
        self.buffers = [bytearray() for _ in self.fds]
        self.received = [[] for _ in self.fds]
        self.context = Context()
        rclpy.init(context=self.context)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.publisher_node = Node('virtual_rc_publisher', context=self.context)
        topic = f'/test_motor_uart_{os.getpid()}/rc_state'
        self.publisher = self.publisher_node.create_publisher(RcState, topic, 1)
        parameters = {
            'dry_run': dry_run,
            'ports': self.ports,
            'rc_topic': topic,
            'send_rate_hz': 40.0,
            'forward_channel': 3,
            'turn_channel': 1,
            'enable_channel': 0,
            'left_signs': [1, -1, 1],
            'right_signs': [1, 1, -1],
            'max_forward_command': 150,
            'max_turn_command': 100,
            'rc_timeout_sec': 0.25,
            'feedback_timeout_sec': 0.25,
            'require_feedback': require_feedback,
        }
        self.motor = MotorUartNode(
            context=self.context,
            parameter_overrides=[Parameter(name, value=value)
                                 for name, value in parameters.items()])
        self.executor.add_node(self.publisher_node)
        self.executor.add_node(self.motor)
        self.last_publish = float('-inf')
        self.last_feedback = float('-inf')
        deadline = time.monotonic() + 3.0
        while not self.publisher.get_subscription_count() and time.monotonic() < deadline:
            self.executor.spin_once(timeout_sec=0.01)
        assert self.publisher.get_subscription_count(), 'ROS pub/sub discovery timed out'

    def close(self):
        self.motor.shutdown()
        self.executor.remove_node(self.motor)
        self.executor.remove_node(self.publisher_node)
        self.motor.destroy_node()
        self.publisher_node.destroy_node()
        self.executor.shutdown()
        rclpy.shutdown(context=self.context)
        for pair in self.fds:
            for fd in pair:
                os.close(fd)

    def read_commands(self):
        for index, fd in enumerate(self.masters):
            while True:
                try:
                    chunk = os.read(fd, 4096)
                except BlockingIOError:
                    break
                if not chunk:
                    break
                self.buffers[index].extend(chunk)
            buffer = self.buffers[index]
            while len(buffer) >= 8:
                frame = bytes(buffer[:8])
                del buffer[:8]
                marker, left, right, checksum = struct.unpack('<HhhH', frame)
                assert marker == 0xABCD, f'Unexpected UART bytes: {frame.hex()}'
                assert checksum == marker ^ (left & 0xFFFF) ^ (right & 0xFFFF)
                assert -1000 <= left <= 1000 and -1000 <= right <= 1000
                self.received[index].append((time.monotonic(), left, right))

    def phase(self, duration, *, forward=992, turn=992, valid=True,
              channels_fresh=True, quality=100, publish=True,
              source_age=0.0, feedback_mask=(True, True, True)):
        self.received = [[] for _ in self.masters]
        started = time.monotonic()
        while time.monotonic() - started < duration:
            now = time.monotonic()
            if publish and now - self.last_publish >= 0.01:
                message = RcState()
                message.channels = [992] * 16
                message.channels[2] = forward
                message.channels[0] = turn
                message.valid = valid
                message.channels_fresh = channels_fresh
                message.uplink_quality = quality
                stamp = self.publisher_node.get_clock().now().nanoseconds - int(source_age * 1e9)
                message.header.stamp.sec = stamp // 1_000_000_000
                message.header.stamp.nanosec = stamp % 1_000_000_000
                self.publisher.publish(message)
                self.last_publish = now
            if now - self.last_feedback >= 0.025:
                for index, link in enumerate(self.motor.links):
                    # The slave must be in raw mode before injecting feedback;
                    # otherwise a newly created PTY would echo these bytes.
                    if feedback_mask[index] and link.is_open:
                        assert os.write(self.masters[index], telemetry()) == 18
                self.last_feedback = now
            self.executor.spin_once(timeout_sec=0.002)
            self.read_commands()
        self.read_commands()
        return self.received

    def expect_tail(self, left, right, *, minimum=3):
        expected = [(left, right), (-left, right), (left, -right)]
        for index, values in enumerate(self.received):
            assert len(values) >= minimum, (index, values)
            assert all((l, r) == expected[index] for _, l, r in values[-minimum:]), (
                index, expected[index], values)


@pytest.mark.skipif(os.name != 'posix', reason='virtual UARTs need POSIX PTYs')
def test_three_uart_ros_control_and_fault_recovery():
    robot = VirtualRobot()
    try:
        robot.phase(0.5)
        robot.expect_tail(0, 0)
        assert robot.motor.controller.armed

        # Same command reaches all boards; configured per-board signs apply.
        robot.phase(1.0, forward=1811)
        robot.expect_tail(150, 150)
        assert robot.motor.rate == 40.0
        for frames in robot.received:
            # Wall-clock tolerance allows loaded CI/Raspberry scheduling.
            assert 25 <= len(frames) <= 55, len(frames)
        robot.phase(0.25, forward=172)
        robot.expect_tail(-150, -150)
        robot.phase(0.25, forward=1811, turn=1811)
        robot.expect_tail(150, 30)
        robot.phase(0.25, forward=172, turn=1811)
        robot.expect_tail(-30, -150)
        robot.phase(0.25, turn=172)
        robot.expect_tail(-100, 100)

        robot.phase(0.2, forward=1811, valid=False)
        robot.expect_tail(0, 0)
        assert not robot.motor.controller.armed
        robot.phase(0.2, forward=1811)
        robot.expect_tail(0, 0)  # No automatic restart while stick is high.
        robot.phase(0.2)
        robot.phase(0.2, forward=1811)
        robot.expect_tail(150, 150)

        robot.phase(0.2, forward=1811, quality=0)
        robot.expect_tail(0, 0)
        robot.phase(0.2)
        robot.phase(0.2, forward=1811)
        robot.expect_tail(150, 150)

        last_rc = robot.last_publish
        robot.phase(0.5, publish=False)
        robot.expect_tail(0, 0)
        for frames in robot.received:
            after_deadline = [frame for frame in frames if frame[0] > last_rc + 0.35]
            assert after_deadline
            assert all(left == right == 0 for _, left, right in after_deadline)

        robot.phase(0.2, forward=1811)
        robot.expect_tail(0, 0)
        robot.phase(0.2)
        robot.phase(0.2, forward=1811)
        robot.expect_tail(150, 150)
        robot.phase(0.2, forward=1811, source_age=1.0)
        robot.expect_tail(0, 0)  # Fresh arrival does not make an old frame fresh.

        robot.phase(0.2)
        robot.phase(0.2, forward=1811)
        robot.expect_tail(150, 150)
        robot.phase(0.5, forward=1811, feedback_mask=(True, True, False))
        robot.expect_tail(0, 0)  # One stale board stops all three outputs.
        robot.phase(0.25, forward=1811)
        robot.expect_tail(0, 0)  # Feedback recovery still requires neutral.
        robot.phase(0.2)
        robot.phase(0.25, forward=1811)
        robot.expect_tail(150, 150)
        assert all(link.rx_packets > 20 for link in robot.motor.links)
        assert all(link.parser.bad_packets == 0 for link in robot.motor.links)
    finally:
        robot.close()


@pytest.mark.skipif(os.name != 'posix', reason='virtual UARTs need POSIX PTYs')
def test_receive_only_boards_preserve_rc_timeout_and_neutral_arming():
    robot = VirtualRobot(require_feedback=False)
    no_feedback = (False, False, False)
    try:
        robot.phase(0.25, forward=1811, feedback_mask=no_feedback)
        robot.expect_tail(0, 0)
        assert not robot.motor.controller.armed

        robot.phase(0.2, feedback_mask=no_feedback)
        robot.expect_tail(0, 0)
        assert robot.motor.controller.armed
        robot.phase(0.25, forward=1811, feedback_mask=no_feedback)
        robot.expect_tail(150, 150)
        robot.phase(0.25, forward=172, feedback_mask=no_feedback)
        robot.expect_tail(-150, -150)
        assert all(link.is_open and link.rx_packets == 0 for link in robot.motor.links)

        last_rc = robot.last_publish
        robot.phase(0.5, publish=False, feedback_mask=no_feedback)
        robot.expect_tail(0, 0)
        assert not robot.motor.controller.armed
        for frames in robot.received:
            after_deadline = [frame for frame in frames if frame[0] > last_rc + 0.35]
            assert after_deadline
            assert all(left == right == 0 for _, left, right in after_deadline)

        robot.phase(0.25, forward=1811, feedback_mask=no_feedback)
        robot.expect_tail(0, 0)
        assert not robot.motor.controller.armed
        robot.phase(0.2, feedback_mask=no_feedback)
        robot.phase(0.25, forward=1811, feedback_mask=no_feedback)
        robot.expect_tail(150, 150)
        assert all(link.rx_packets == 0 for link in robot.motor.links)
    finally:
        robot.close()


@pytest.mark.skipif(os.name != 'posix', reason='virtual UARTs need POSIX PTYs')
def test_dry_run_never_opens_or_writes_uart(monkeypatch):
    def forbidden_open(_link):
        raise AssertionError('dry_run must not open a serial device')

    monkeypatch.setattr('sirius_motors.motor_uart_node.SerialLink.open', forbidden_open)
    robot = VirtualRobot(dry_run=True)
    try:
        robot.phase(0.25)
        robot.phase(0.25, forward=1811)
        assert robot.motor.last_command == (150, 150)
        assert all(not link.is_open and link.tx_packets == 0 for link in robot.motor.links)
        assert all(not frames for frames in robot.received)
    finally:
        robot.close()
