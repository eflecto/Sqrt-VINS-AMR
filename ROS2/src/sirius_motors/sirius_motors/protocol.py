"""Binary UART protocol used by hoverboard4 VARIANT_USART."""

from dataclasses import dataclass
from numbers import Integral
import struct


START_FRAME = 0xABCD
MARKER = b'\xcd\xab'
COMMAND_SIZE = 8
FEEDBACK_SIZE = 18
_COMMAND = struct.Struct('<HhhH')
_FEEDBACK = struct.Struct('<HhhhhhhHH')
_FEEDBACK_WORDS = struct.Struct('<9H')


def encode_command(steer: int, speed: int) -> bytes:
    """Encode the two normalized command fields, including their XOR checksum.

    The names match the firmware: with TANK_STEERING, steer is the left
    channel and speed is the right channel. These values are not RPM.
    """
    for name, value in (('steer', steer), ('speed', speed)):
        if isinstance(value, bool) or not isinstance(value, Integral):
            raise ValueError(f'{name} must be an integer')
        if not -1000 <= value <= 1000:
            raise ValueError(f'{name} must be between -1000 and 1000')
    steer, speed = int(steer), int(speed)
    checksum = START_FRAME ^ (steer & 0xFFFF) ^ (speed & 0xFFFF)
    return _COMMAND.pack(START_FRAME, steer, speed, checksum)


@dataclass(frozen=True)
class Feedback:
    """One validated telemetry packet; battery/temperature scales stay raw."""

    start: int
    cmd1: int
    cmd2: int
    speed_right_rpm: int
    speed_left_rpm: int
    battery_raw: int
    temperature_raw: int
    leds: int
    checksum: int


class FeedbackParser:
    """Incremental parser that recovers from noise and damaged packets.

    Each input is consumed in bounded chunks. After feed(), at most one
    incomplete packet remains. No assumption is made about USB read sizes.
    """

    def __init__(self):
        self._buffer = bytearray()
        self.bad_packets = 0

    def reset(self) -> None:
        """Drop partial data across reconnects, preserving diagnostic counters."""
        self._buffer.clear()

    def feed(self, data: bytes) -> list[Feedback]:
        result = []
        view = memoryview(data)
        for offset in range(0, len(view), 4096):
            self._buffer.extend(view[offset:offset + 4096])
            self._drain(result)
        return result

    def _drain(self, result: list[Feedback]) -> None:
        while self._buffer:
            marker_at = self._buffer.find(MARKER)
            if marker_at < 0:
                # Keep a possible first marker byte split across two reads.
                last = self._buffer[-1:]
                self._buffer[:] = last if last == MARKER[:1] else b''
                return
            if marker_at:
                del self._buffer[:marker_at]
            if len(self._buffer) < FEEDBACK_SIZE:
                return
            words = _FEEDBACK_WORDS.unpack_from(self._buffer)
            checksum = 0
            for word in words[:-1]:
                checksum ^= word
            if checksum != words[-1]:
                self.bad_packets += 1
                del self._buffer[0]
                continue
            result.append(Feedback(*_FEEDBACK.unpack_from(self._buffer)))
            del self._buffer[:FEEDBACK_SIZE]
