"""Display all sixteen CRSF channels and link status in a terminal."""

import sys
import time

import rclpy
from rclpy.node import Node
from sirius_interfaces.msg import RcState


class RcMonitor(Node):
    def __init__(self):
        super().__init__('rc_channels_monitor')
        self.message = None
        self.received_at = None
        self.subscription = self.create_subscription(RcState, '/rc/state', self.on_state, 10)
        self.timer = self.create_timer(0.2, self.display)

    def on_state(self, message):
        self.message = message
        self.received_at = time.monotonic()

    def display(self):
        if sys.stdout.isatty():
            sys.stdout.write('\033[2J\033[H')
        print('SIRIUS RC  |  /rc/state', flush=False)
        print('Ctrl+C — закрыть монитор\n')
        if self.message is None:
            print('Ожидание данных...')
        else:
            message = self.message
            for index in range(0, 16, 4):
                print('  '.join(
                    f'CH{channel + 1:02d} {message.channels[channel]:4d}'
                    for channel in range(index, index + 4)
                ))
            elapsed = time.monotonic() - self.received_at
            fresh = message.channels_fresh and elapsed <= 1.0
            print(f'\nСвежие данные: {fresh}   Канал связи: {message.uplink_quality}%'
                  f'   valid: {message.valid and elapsed <= 1.0}')
        sys.stdout.flush()


def main():
    rclpy.init()
    node = RcMonitor()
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
