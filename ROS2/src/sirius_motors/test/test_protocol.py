import struct

import pytest

from sirius_motors.protocol import FeedbackParser, encode_command


def feedback_packet(cmd1=10, cmd2=-20, right=-123, left=456):
    payload = struct.pack('<HhhhhhhH', 0xABCD, cmd1, cmd2, right, left, 3842, 315, 7)
    checksum = 0
    for word in struct.unpack('<8H', payload):
        checksum ^= word
    return payload + struct.pack('<H', checksum)


def test_known_command_wire_fixtures():
    assert encode_command(0, 0) == bytes.fromhex('cd ab 00 00 00 00 cd ab')
    assert encode_command(-100, 200) == bytes.fromhex('cd ab 9c ff c8 00 99 54')
    assert encode_command(-1000, 1000) == bytes.fromhex('cd ab 18 fc e8 03 3d 54')


@pytest.mark.parametrize('value', [-1001, 1001, 0.5, True, '100', None])
def test_rejects_non_integer_or_out_of_range_commands(value):
    with pytest.raises(ValueError):
        encode_command(value, 0)
    with pytest.raises(ValueError):
        encode_command(0, value)


def test_split_packet_at_every_possible_boundary():
    frame = feedback_packet()
    for split in range(1, len(frame)):
        parser = FeedbackParser()
        assert parser.feed(frame[:split]) == []
        result = parser.feed(frame[split:])
        assert len(result) == 1
        assert result[0].cmd1 == 10
        assert result[0].cmd2 == -20
        assert result[0].speed_right_rpm == -123
        assert result[0].speed_left_rpm == 456
        assert result[0].battery_raw == 3842
        assert result[0].temperature_raw == 315
        assert result[0].leds == 7


def test_bytewise_noise_and_concatenated_packets():
    parser = FeedbackParser()
    assert parser.feed(b'noise\xab\xcd') == []
    result = []
    first = feedback_packet()
    for byte in first[1:]:
        result.extend(parser.feed(bytes([byte])))
    assert len(result) == 1
    result = parser.feed(b'garbage' + first + feedback_packet(right=88))
    assert [packet.speed_right_rpm for packet in result] == [-123, 88]


def test_bad_checksum_resynchronizes_to_next_valid_packet():
    parser = FeedbackParser()
    corrupt = bytearray(feedback_packet())
    corrupt[6] ^= 0x01
    result = parser.feed(bytes(corrupt) + feedback_packet(right=99))
    assert [packet.speed_right_rpm for packet in result] == [99]
    assert parser.bad_packets >= 1


def test_embedded_marker_does_not_split_a_valid_packet():
    # -21555 has uint16 representation 0xABCD, the marker itself.
    result = FeedbackParser().feed(feedback_packet(cmd1=-21555))
    assert len(result) == 1
    assert result[0].cmd1 == -21555


def test_large_noise_input_keeps_only_a_partial_marker():
    parser = FeedbackParser()
    assert parser.feed(b'x' * 100000 + b'\xcd') == []
    assert len(parser._buffer) == 1
    assert len(parser.feed(feedback_packet()[1:])) == 1


def test_reset_drops_partial_packet():
    parser = FeedbackParser()
    assert parser.feed(feedback_packet()[:10]) == []
    parser.reset()
    assert parser.feed(feedback_packet()[10:]) == []
    assert len(parser.feed(feedback_packet())) == 1
