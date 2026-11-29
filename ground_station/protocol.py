"""Decode ExpressLRS TX Backpack MSPv2 UDP telemetry carrying CRSF frames.

Backpack sends a complete MSPv2 packet whose 0x11 payload is a complete CRSF
frame. Both layers are checked before any telemetry enters the UI.
"""

from __future__ import annotations

import struct

MSP_CRSF_TELEMETRY = 0x11


def crc8(data: bytes, polynomial: int) -> int:
    result = 0
    for value in data:
        result ^= value
        for _ in range(8):
            result = ((result << 1) ^ (polynomial if result & 0x80 else 0)) & 0xFF
    return result


def decode_datagram(datagram: bytes) -> dict:
    """Return a supported telemetry event or raise ValueError on bad framing."""
    if len(datagram) < 9 or datagram[:2] != b"$X" or datagram[2:3] not in (b"<", b">"):
        raise ValueError("not an MSPv2 packet")
    flags, function, size = struct.unpack_from("<BHH", datagram, 3)
    if flags != 0 or function != MSP_CRSF_TELEMETRY or size > 64:
        raise ValueError("unsupported MSPv2 packet")
    if len(datagram) != 9 + size:
        raise ValueError("MSPv2 length mismatch")
    if crc8(datagram[3:-1], 0xD5) != datagram[-1]:
        raise ValueError("MSPv2 CRC mismatch")
    frame = datagram[8:-1]
    if len(frame) < 4 or frame[1] != len(frame) - 2 or not 2 <= frame[1] <= 62:
        raise ValueError("CRSF length mismatch")
    if crc8(frame[2:-1], 0xD5) != frame[-1]:
        raise ValueError("CRSF CRC mismatch")

    kind, payload = frame[2], frame[3:-1]
    event = {"type": kind, "address": frame[0]}
    if kind == 0x02:
        if len(payload) != 15:
            raise ValueError("CRSF GPS payload length mismatch")
        lat, lon, speed, heading, altitude, sats = struct.unpack(">iiHHHB", payload)
        lat, lon = lat / 1e7, lon / 1e7
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("CRSF GPS coordinates out of range")
        event["gps"] = {
            "lat": lat,
            "lon": lon,
            "speed_mps": speed / 36.0,
            "heading_deg": heading / 100.0,
            "altitude_m": altitude - 1000,
            "satellites": sats,
        }
    elif kind == 0x21:
        event["mode"] = payload.split(b"\0", 1)[0][:32].decode("ascii", errors="replace")
    elif kind == 0x14 and len(payload) >= 10:
        event["link"] = {
            "uplink_lq": payload[2],
            "uplink_rssi_dbm": -payload[0],
            "uplink_snr_db": struct.unpack("b", payload[3:4])[0],
            "downlink_lq": payload[8],
        }
    elif kind == 0x08 and len(payload) >= 8:
        voltage, current = struct.unpack(">HH", payload[:4])
        capacity = int.from_bytes(payload[4:7], "big")
        event["battery"] = {
            "voltage_v": voltage / 10.0,
            "current_a": current / 10.0,
            "capacity_mah": capacity,
            "remaining_pct": payload[7],
        }
    return event


def wrap_for_test(frame: bytes) -> bytes:
    """Build the exact MSPv2 envelope emitted by Backpack for integration tests."""
    core = struct.pack("<BHH", 0, MSP_CRSF_TELEMETRY, len(frame)) + frame
    return b"$X<" + core + bytes((crc8(core, 0xD5),))
