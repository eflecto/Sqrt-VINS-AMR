"""Small CRSF telemetry encoder; see the TBS CRSF specification, frame 0x02."""

import math
import struct


def crc8(data):
    crc = 0
    for value in data:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (0xD5 if crc & 0x80 else 0)) & 0xFF
    return crc


def gps_frame(latitude_deg, longitude_deg, ground_speed_mps,
              heading_motion_deg, altitude_msl_m, satellites_used):
    values = (latitude_deg, longitude_deg, ground_speed_mps,
              heading_motion_deg, altitude_msl_m)
    if not all(math.isfinite(value) for value in values):
        raise ValueError('non-finite GNSS telemetry')
    if not (-90 <= latitude_deg <= 90 and -180 <= longitude_deg <= 180):
        raise ValueError('GNSS coordinates out of range')
    if not (0 <= ground_speed_mps <= 100 and 0 <= heading_motion_deg <= 360):
        raise ValueError('GNSS speed or heading out of range')
    altitude_encoded = round(altitude_msl_m) + 1000
    if not (0 <= altitude_encoded <= 65535 and 0 <= satellites_used <= 255):
        raise ValueError('GNSS altitude or satellite count out of range')

    payload = struct.pack(
        '>iiHHHB',
        round(latitude_deg * 1e7),
        round(longitude_deg * 1e7),
        round(ground_speed_mps * 36),  # m/s -> 0.1 km/h
        round(heading_motion_deg * 100) % 36000,  # degrees -> 0.01 degree
        altitude_encoded,  # metres above MSL with +1000 m offset
        satellites_used,
    )
    content = bytes((0x02,)) + payload
    return bytes((0xC8, len(content) + 1)) + content + bytes((crc8(content),))


def status_frame(label):
    """Encode the short text field shown as a mode on EdgeTX."""
    if not label.isascii() or '\x00' in label or len(label) > 15:
        raise ValueError('CRSF status must be at most 15 ASCII characters')
    content = bytes((0x21,)) + label.encode('ascii') + b'\x00'
    return bytes((0xC8, len(content) + 1)) + content + bytes((crc8(content),))
