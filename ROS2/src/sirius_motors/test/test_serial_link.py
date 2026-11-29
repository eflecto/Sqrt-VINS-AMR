import os
import select
import struct
import time
from unittest.mock import MagicMock

import pytest
import serial

from sirius_motors.protocol import encode_command
from sirius_motors.serial_link import SerialLink


@pytest.fixture
def device(monkeypatch):
    fake = MagicMock()
    fake.is_open = False
    fake.open.side_effect = lambda: setattr(fake, 'is_open', True)
    fake.close.side_effect = lambda: setattr(fake, 'is_open', False)
    fake.write.side_effect = lambda packet: len(packet)
    fake.in_waiting = 0
    factory = MagicMock(return_value=fake)
    monkeypatch.setattr('sirius_motors.serial_link.serial.Serial', factory)
    return fake, factory


def test_constructor_does_not_open_or_transmit(device):
    fake, factory = device
    link = SerialLink('/dev/test-only')
    assert not link.is_open
    factory.assert_not_called()
    fake.write.assert_not_called()


def test_open_uses_bounded_raw_uart_and_disabled_control_lines(device):
    fake, factory = device
    link = SerialLink('/dev/test-only')
    link.open()
    options = factory.call_args.kwargs
    assert options['port'] is None
    assert options['baudrate'] == 115200
    assert options['timeout'] == 0
    assert options['write_timeout'] == 0.005
    assert options['exclusive'] is True
    assert not options['xonxoff'] and not options['rtscts'] and not options['dsrdtr']
    assert fake.port == '/dev/test-only'
    assert fake.dtr is False and fake.rts is False
    fake.write.assert_not_called()
    assert link.is_open


def test_send_is_one_complete_write(device):
    fake, _ = device
    link = SerialLink('/dev/test-only')
    link.open()
    link.send(-100, 200)
    fake.write.assert_called_once_with(encode_command(-100, 200))
    assert link.tx_packets == 1


def test_short_write_and_timeout_are_errors(device):
    fake, _ = device
    link = SerialLink('/dev/test-only')
    link.open()
    fake.write.side_effect = None
    fake.write.return_value = 3
    with pytest.raises(OSError, match='Short UART write'):
        link.send(0, 0)
    fake.write.side_effect = serial.SerialTimeoutException('test timeout')
    with pytest.raises(OSError, match='timed out'):
        link.send(0, 0)
    assert link.tx_packets == 0


def test_reads_are_nonblocking_and_bounded(device):
    fake, _ = device
    link = SerialLink('/dev/test-only')
    link.open()
    assert link.read_feedback() == []
    fake.read.assert_not_called()
    fake.in_waiting = 20000
    fake.read.return_value = b'x' * 4096
    assert link.read_feedback() == []
    fake.read.assert_called_once_with(4096)


def test_close_clears_partial_feedback_and_stops_io(device):
    link = SerialLink('/dev/test-only')
    link.open()
    link.parser.feed(b'\xcd\xab\x00')
    link.close()
    assert not link.is_open
    assert not link.parser._buffer
    with pytest.raises(OSError, match='closed'):
        link.send(0, 0)
    with pytest.raises(OSError, match='closed'):
        link.read_feedback()


def test_failed_open_closes_the_device(device):
    fake, _ = device
    fake.open.side_effect = serial.SerialException('test failure')
    link = SerialLink('/dev/test-only')
    with pytest.raises(serial.SerialException):
        link.open()
    assert not link.is_open
    fake.close.assert_called_once()


@pytest.mark.skipif(os.name != 'posix', reason='PTY test requires POSIX')
def test_virtual_pty_transmits_and_receives_binary_frames():
    """Exercise pySerial against a virtual terminal, never real motor hardware."""
    import pty

    master, slave = pty.openpty()
    link = SerialLink(os.ttyname(slave))
    try:
        link.open()
        link.send(-12, 34)
        assert select.select([master], [], [], 1.0)[0]
        assert os.read(master, 100) == encode_command(-12, 34)
        payload = struct.pack('<HhhhhhhH', 0xABCD, -12, 34, 7, -8, 3800, 250, 0)
        checksum = 0
        for word in struct.unpack('<8H', payload):
            checksum ^= word
        frame = payload + struct.pack('<H', checksum)
        os.write(master, frame[:5])
        time.sleep(0.01)
        assert link.read_feedback() == []
        os.write(master, frame[5:])
        packets = []
        deadline = time.monotonic() + 1.0
        while not packets and time.monotonic() < deadline:
            packets.extend(link.read_feedback())
            time.sleep(0.005)
        assert len(packets) == 1
        assert packets[0].speed_right_rpm == 7
        assert packets[0].speed_left_rpm == -8
        assert link.rx_packets == 1
    finally:
        link.close()
        os.close(slave)
        os.close(master)
