"""RC control policy, independent of ROS and UART.

Channel numbers are one based: CH3 is forward/back and CH1 is turning by default.
Calibration uses raw CRSF values, not transmitter microsecond displays.
``enable_channel=0`` disables the enable-switch check; fresh RC data and neutral
arming are still required.
"""

from dataclasses import dataclass
import math
from numbers import Integral, Real


def _integer(value, low, high):
    return (isinstance(value, Integral) and not isinstance(value, bool)
            and low <= value <= high)


def _finite(value):
    return (isinstance(value, Real) and not isinstance(value, bool)
            and math.isfinite(value))


@dataclass(frozen=True)
class ControlConfig:
    forward_channel: int = 3
    turn_channel: int = 1
    enable_channel: int = 0
    enable_threshold: int = 1500
    rc_min: int = 172
    rc_center: int = 992
    rc_max: int = 1811
    deadband: float = 0.08
    max_forward_command: int = 1000
    max_turn_command: int = 1000
    forward_sign: int = 1
    turn_sign: int = 1
    rc_timeout_sec: float = 0.25
    arc_min_inner_ratio: float = 0.2
    independent_steering: bool = False
    emergency_channel: int = 0

    def __post_init__(self):
        if not isinstance(self.independent_steering, bool):
            raise ValueError('independent_steering must be boolean')
        for name in ('forward_channel', 'turn_channel'):
            if not _integer(getattr(self, name), 1, 16):
                raise ValueError(f'{name} must be a channel number from 1 to 16')
        if not _integer(self.enable_channel, 0, 16):
            raise ValueError('enable_channel must be 0 (unused) or 1..16')
        channels = [self.forward_channel, self.turn_channel]
        if not _integer(self.emergency_channel, 0, 16):
            raise ValueError('emergency_channel must be 0 (unused) or 1..16')
        channels.extend(ch for ch in (self.enable_channel, self.emergency_channel) if ch)
        if len(set(channels)) != len(channels):
            raise ValueError('forward, turn and enabled switch channels must differ')
        if not all(_integer(v, 0, 2047) for v in
                   (self.rc_min, self.rc_center, self.rc_max)):
            raise ValueError('RC calibration values must be integers in 0..2047')
        if not self.rc_min < self.rc_center < self.rc_max:
            raise ValueError('RC calibration must satisfy min < center < max')
        if not _integer(self.enable_threshold, 0, 2047):
            raise ValueError('enable_threshold must be an integer in 0..2047')
        if not _finite(self.deadband) or not 0 <= self.deadband < 1:
            raise ValueError('deadband must be finite and in [0, 1)')
        if not _finite(self.rc_timeout_sec) or self.rc_timeout_sec <= 0:
            raise ValueError('rc_timeout_sec must be finite and positive')
        if not _finite(self.arc_min_inner_ratio) or not 0 < self.arc_min_inner_ratio <= 1:
            raise ValueError('arc_min_inner_ratio must be in (0, 1]')
        for name in ('max_forward_command', 'max_turn_command'):
            if not _integer(getattr(self, name), 0, 1000):
                raise ValueError(f'{name} must be an integer in 0..1000')
        for name in ('forward_sign', 'turn_sign'):
            value = getattr(self, name)
            if not _integer(value, -1, 1) or value == 0:
                raise ValueError(f'{name} must be -1 or 1')


class DriveController:
    def __init__(self, config: ControlConfig):
        self.config = config
        self.armed = False
        self._channels = None
        self._received_at = None
        self._sample_error = 'no_rc'
        self._last_step_at = None

    def disarm(self, reason='disarmed'):
        """Require neutral again, e.g. after a serial-port failure."""
        self.armed = False
        return 0, 0, reason

    def update(self, channels, valid, channels_fresh, uplink_quality,
               received_at, source_fresh=True):
        """Store an RC sample; invalid samples disarm immediately.

        ``received_at`` and ``step(now)`` use the same monotonic clock.
        ``source_fresh`` is checked by the caller against the ROS header stamp.
        """
        try:
            values = tuple(channels)
        except TypeError:
            values = ()
        error = ''
        if len(values) != 16 or not all(_integer(v, 0, 2047) for v in values):
            error = 'invalid_channels'
        elif not _finite(received_at):
            error = 'invalid_clock'
        elif valid is not True or channels_fresh is not True:
            error = 'invalid_rc'
        elif not _integer(uplink_quality, 1, 100):
            error = 'invalid_link_quality'
        elif source_fresh is not True:
            error = 'stale_source'
        elif self.config.emergency_channel and values[self.config.emergency_channel - 1] >= 1632:
            error = 'rc_emergency_stop'
        self._channels = values
        self._received_at = received_at
        self._sample_error = error
        if error:
            self.disarm(error)

    def _axis(self, channel):
        c = self.config
        offset = self._channels[channel - 1] - c.rc_center
        span = c.rc_max - c.rc_center if offset >= 0 else c.rc_center - c.rc_min
        value = max(-1.0, min(1.0, offset / span))
        magnitude = max(0.0, (abs(value) - c.deadband) / (1.0 - c.deadband))
        return math.copysign(magnitude, value)

    def step(self, now, ports_ready=True):
        """Return (left, right, reason); positive turn means turn right.

        Moving turns mix throttle and yaw. Steering alone requests a pivot.
        Outputs are signed SPD_MODE requests in firmware command units.
        """
        if not _finite(now):
            self._last_step_at = None
            return self.disarm('invalid_clock')
        previous = self._last_step_at
        self._last_step_at = now
        if previous is not None:
            if now < previous:
                return self.disarm('clock_jump')
            if now - previous > self.config.rc_timeout_sec:
                return self.disarm('timer_gap')
        if not ports_ready:
            return self.disarm('uart_unavailable')
        if self._sample_error:
            return self.disarm(self._sample_error)
        age = now - self._received_at
        if age < 0:
            return self.disarm('clock_jump')
        if age > self.config.rc_timeout_sec:
            return self.disarm('rc_timeout')
        c = self.config
        if c.enable_channel and self._channels[c.enable_channel - 1] < c.enable_threshold:
            return self.disarm('disabled')
        forward = self._axis(c.forward_channel) * c.forward_sign
        turn = self._axis(c.turn_channel) * c.turn_sign
        if not self.armed:
            if forward != 0 or turn != 0:
                return self.disarm('neutral_required')
            self.armed = True
        if c.independent_steering:
            speed = forward * c.max_forward_command
            yaw = turn * c.max_turn_command
            limit = max(c.max_forward_command, c.max_turn_command)
            if limit == 0:
                return 0, 0, 'ready'
            left = round(max(-limit, min(limit, speed + yaw)))
            right = round(max(-limit, min(limit, speed - yaw)))
            if left == right == 0:
                return 0, 0, 'ready'
            reason = 'arc' if speed and yaw else 'straight' if speed else 'turn'
            return left, right, reason
        if forward:
            speed = forward * c.max_forward_command
            if round(speed) == 0:
                return 0, 0, 'ready'
            # (speed - delta) / (speed + delta) equals the requested inner/outer ratio.
            ratio = c.arc_min_inner_ratio
            max_delta = min(c.max_turn_command, c.max_forward_command * (1 - ratio) / (1 + ratio))
            delta = abs(forward) * turn * max_delta
            if delta == 0:
                return round(speed), round(speed), 'straight'
            scale = max(1.0, (abs(speed) + abs(delta)) / c.max_forward_command)
            left, right = (speed + delta) / scale, (speed - delta) / scale
            # Even at the first nonzero throttle step, keep both outputs in the travel direction.
            sign = 1 if speed > 0 else -1
            return sign * max(1, round(abs(left))), sign * max(1, round(abs(right))), 'arc'
        if turn:
            command = round(turn * c.max_turn_command)
            return command, -command, 'turn'
        return 0, 0, 'ready'
