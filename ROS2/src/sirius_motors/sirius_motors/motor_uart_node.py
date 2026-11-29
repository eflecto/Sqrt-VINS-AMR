"""RC speed control with periodic UART packets and loss-of-input stopping."""
from dataclasses import fields
import math
import os
import signal
import time

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sirius_interfaces.msg import RcState
from std_msgs.msg import Int16MultiArray

from .control import ControlConfig, DriveController
from .serial_link import SerialLink


class MotorUartNode(Node):
    def __init__(self, **kwargs):
        super().__init__('motor_uart_node', **kwargs)
        self.links = []
        self._stopped = False
        if self.get_parameter('use_sim_time').value:
            raise ValueError('Motor UART control requires use_sim_time=false')
        default = ControlConfig()
        config = ControlConfig(**{
            f.name: self.setting(f.name, getattr(default, f.name)) for f in fields(default)
        })
        self.controller = DriveController(config)
        self.dry_run = self.setting('dry_run', True)
        self.rate = self.setting('send_rate_hz', 40.0)
        self.baudrate = self.setting('baudrate', 115200)
        self.feedback_timeout = self.setting('feedback_timeout_sec', 0.25)
        self.require_feedback = self.setting('require_feedback', True)
        self.reconnect_interval = self.setting('reconnect_interval_sec', 1.0)
        write_timeout = self.setting('write_timeout_sec', 0.005)
        ports = self.setting('ports', [''])
        self.ports = [] if ports == [''] else ports
        if not self.ports and not self.dry_run:
            raise ValueError('Set ports to at least one explicit serial device path')
        if any(not p.strip() or not os.path.isabs(p) for p in self.ports):
            raise ValueError('ports must contain nonempty absolute paths')
        canonical = [os.path.realpath(p) for p in self.ports]
        if len(set(canonical)) != len(canonical):
            raise ValueError('Two configured paths refer to the same UART device')
        if not math.isfinite(self.rate) or not 30 <= self.rate <= 50:
            raise ValueError('send_rate_hz must be between 30 and 50')
        for name, value in [('feedback_timeout_sec', self.feedback_timeout),
                            ('reconnect_interval_sec', self.reconnect_interval),
                            ('write_timeout_sec', write_timeout)]:
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f'{name} must be finite and positive')
        if write_timeout * max(1, len(self.ports)) >= 1.0 / self.rate:
            raise ValueError('Combined UART write timeouts must be shorter than one send period')
        self.left_signs = self.signs('left_signs')
        self.right_signs = self.signs('right_signs')
        self.links = [SerialLink(p, self.baudrate, write_timeout) for p in self.ports]
        self.retry_at = [0.0] * len(self.links)
        self.feedback_at = [float('-inf')] * len(self.links)
        self.feedback = [None] * len(self.links)
        self.errors = ['not opened'] * len(self.links)
        self.source_deadline = float('-inf')
        self.last_command = (0, 0)
        self.reason = 'no_rc'
        self.command_pub = self.create_publisher(Int16MultiArray, '~/command', 1)
        self.diagnostic_pub = self.create_publisher(DiagnosticArray, '/diagnostics', 10)
        topic = self.setting('rc_topic', '/rc/state')
        qos = QoSProfile(depth=1, history=HistoryPolicy.KEEP_LAST,
                         reliability=ReliabilityPolicy.BEST_EFFORT)
        self.rc_sub = self.create_subscription(RcState, topic, self.on_rc, qos)
        self.steady_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.timer = self.create_timer(1.0 / self.rate, self.tick, clock=self.steady_clock)
        self.diag_timer = self.create_timer(1.0, self.diagnostics, clock=self.steady_clock)
        self.get_logger().info(
            f'{"DRY RUN (UART closed)" if self.dry_run else "UART output enabled"}; '
            f'{self.rate:g} Hz; ports={self.ports}; CH{config.forward_channel}=forward, '
            f'CH{config.turn_channel}=turn; neutral={config.rc_center}; '
            f'limits={config.max_forward_command}/{config.max_turn_command}; '
            'firmware must use SPD_MODE')

    def setting(self, name, default):
        return self.declare_parameter(
            name, default, ParameterDescriptor(read_only=True)).value

    def signs(self, name):
        values = self.setting(name, [1])
        if any(v not in (-1, 1) for v in values):
            raise ValueError(f'{name} must contain only -1 or 1')
        if len(values) == 1:
            return values * len(self.ports)
        if len(values) != len(self.ports):
            raise ValueError(f'{name} needs one value or one value per configured port')
        return values

    def on_rc(self, msg):
        now = time.monotonic()
        stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        age = (self.get_clock().now().nanoseconds - stamp) / 1e9
        fresh = stamp > 0 and -0.05 <= age <= self.controller.config.rc_timeout_sec
        self.source_deadline = (now + self.controller.config.rc_timeout_sec - max(0, age)
                                if fresh else float('-inf'))
        self.controller.update(msg.channels, msg.valid, msg.channels_fresh,
                               msg.uplink_quality, now, source_fresh=fresh)

    def failed(self, index, error, now):
        self.controller.disarm('uart_error')
        self.errors[index] = str(error)
        self.feedback_at[index] = float('-inf')
        try:
            self.links[index].close()
        except OSError:
            pass
        self.retry_at[index] = now + self.reconnect_interval
        self.get_logger().warning(f'{self.ports[index]}: {error}', throttle_duration_sec=5.0)

    def poll_links(self, now):
        for i, link in enumerate(self.links):
            try:
                if not link.is_open:
                    if now < self.retry_at[i]:
                        continue
                    link.open()
                    self.controller.disarm('uart_reconnected')
                    self.feedback_at[i] = float('-inf')
                    self.errors[i] = 'waiting for feedback' if self.require_feedback else ''
                packets = link.read_feedback()
                if packets:
                    self.feedback[i] = packets[-1]
                    self.feedback_at[i] = now
                    self.errors[i] = ''
            except OSError as error:
                self.failed(i, error, now)
        return bool(self.links) and all(
            link.is_open and (not self.require_feedback or
                              now - self.feedback_at[i] <= self.feedback_timeout)
            for i, link in enumerate(self.links))

    def write_commands(self, left, right, now):
        failed = False
        for i, link in enumerate(self.links):
            if not link.is_open:
                continue
            try:
                link.send(left * self.left_signs[i], right * self.right_signs[i])
            except OSError as error:
                self.failed(i, error, now)
                failed = True
                break
        if failed:
            # Any side that already received motion gets a best-effort stop.
            self.stop_links(now)
        return not failed

    def stop_links(self, now):
        for i, link in enumerate(self.links):
            if link.is_open:
                try:
                    link.send(0, 0)
                except OSError as error:
                    self.failed(i, error, now)

    def tick(self):
        now = time.monotonic()
        ready = self.dry_run or self.poll_links(now)
        now = time.monotonic()
        if now > self.source_deadline:
            left, right, reason = self.controller.disarm('stale_source')
        else:
            left, right, reason = self.controller.step(now, ports_ready=ready)
        if not self.dry_run and not self.write_commands(left, right, now):
            left, right, reason = self.controller.disarm('uart_error')
        self.last_command = (left, right)
        if reason != self.reason:
            self.get_logger().info(f'Control state: {reason}')
        self.reason = reason
        self.command_pub.publish(Int16MultiArray(data=[left, right]))

    def diagnostics(self):
        now = time.monotonic()
        message = ('DRY RUN: ' if self.dry_run else '') + self.reason
        healthy = self.reason in ('ready', 'straight', 'arc', 'turn')
        status = DiagnosticStatus(
            name=self.get_name(), hardware_id='hoverboard4/SPD_MODE',
            level=DiagnosticStatus.OK if healthy and not self.dry_run else DiagnosticStatus.WARN,
            message=message)
        values = {'dry_run': self.dry_run, 'armed': self.controller.armed,
                  'send_rate_hz': self.rate, 'left_command': self.last_command[0],
                  'right_command': self.last_command[1], 'configured_ports': len(self.links)}
        for i, link in enumerate(self.links):
            prefix = f'board_{i + 1}'
            values.update({f'{prefix}/port': link.port, f'{prefix}/open': link.is_open,
                           f'{prefix}/tx_packets': link.tx_packets,
                           f'{prefix}/rx_packets': link.rx_packets,
                           f'{prefix}/bad_packets': link.parser.bad_packets,
                           f'{prefix}/feedback_fresh': now - self.feedback_at[i] <= self.feedback_timeout,
                           f'{prefix}/error': self.errors[i]})
            if self.feedback[i] is not None:
                values[f'{prefix}/left_rpm'] = self.feedback[i].speed_left_rpm
                values[f'{prefix}/right_rpm'] = self.feedback[i].speed_right_rpm
        status.values = [KeyValue(key=k, value=str(v)) for k, v in values.items()]
        output = DiagnosticArray(status=[status])
        output.header.stamp = self.get_clock().now().to_msg()
        self.diagnostic_pub.publish(output)

    def shutdown(self):
        if self._stopped:
            return
        self._stopped = True
        self.timer.cancel()
        if not self.dry_run:
            self.stop_links(time.monotonic())
        for link in self.links:
            try:
                link.close()
            except OSError:
                pass


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = MotorUartNode()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        # launch and the terminal may both deliver SIGINT. Finish sending the
        # stop frame and closing UARTs before allowing another interruption.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if node is not None:
            node.shutdown()
            node.destroy_node()
        rclpy.try_shutdown()
