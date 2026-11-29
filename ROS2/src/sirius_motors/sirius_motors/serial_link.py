"""Bounded, non-blocking UART I/O; lifecycle and retry policy belong to the node."""

import math
from numbers import Integral

import serial

from .protocol import Feedback, FeedbackParser, encode_command


class SerialLink:
    def __init__(self, port: str, baudrate: int = 115200,
                 write_timeout_sec: float = 0.005):
        if not isinstance(port, str) or not port.strip():
            raise ValueError('port must be a nonempty device path')
        if (isinstance(baudrate, bool) or not isinstance(baudrate, Integral)
                or baudrate <= 0):
            raise ValueError('baudrate must be a positive integer')
        if (isinstance(write_timeout_sec, bool)
                or not math.isfinite(write_timeout_sec) or write_timeout_sec <= 0):
            raise ValueError('write_timeout_sec must be finite and positive')
        self.port = port
        self.baudrate = int(baudrate)
        self.write_timeout_sec = float(write_timeout_sec)
        self.parser = FeedbackParser()
        self.tx_packets = 0
        self.rx_packets = 0
        self._device = None

    @property
    def is_open(self) -> bool:
        return self._device is not None and self._device.is_open

    def open(self) -> None:
        """Open without sending bytes. RTS and DTR are not used by this link."""
        if self.is_open:
            return
        self.close()
        device = serial.Serial(
            port=None, baudrate=self.baudrate,
            bytesize=serial.EIGHTBITS, parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE, timeout=0,
            write_timeout=self.write_timeout_sec,
            xonxoff=False, rtscts=False, dsrdtr=False, exclusive=True)
        try:
            device.dtr = False
            device.rts = False
            device.port = self.port
            device.open()
            device.reset_input_buffer()
        except (OSError, ValueError):
            device.close()
            raise
        self._device = device

    def close(self) -> None:
        device, self._device = self._device, None
        self.parser.reset()
        if device is not None:
            device.close()

    def send(self, steer: int, speed: int) -> None:
        """Write exactly one command packet, with a bounded write timeout."""
        packet = encode_command(steer, speed)
        if not self.is_open:
            raise OSError(f'UART is closed: {self.port}')
        try:
            written = self._device.write(packet)
        except serial.SerialTimeoutException as error:
            raise OSError(f'UART write timed out: {self.port}') from error
        if written != len(packet):
            raise OSError(f'Short UART write on {self.port}: {written}/{len(packet)} bytes')
        self.tx_packets += 1

    def read_feedback(self) -> list[Feedback]:
        """Read at most 4096 queued bytes; this call never waits for a packet."""
        if not self.is_open:
            raise OSError(f'UART is closed: {self.port}')
        count = min(self._device.in_waiting, 4096)
        if not count:
            return []
        packets = self.parser.feed(self._device.read(count))
        self.rx_packets += len(packets)
        return packets
