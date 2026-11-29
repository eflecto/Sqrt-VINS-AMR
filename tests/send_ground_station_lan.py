"""Send one clearly labelled synthetic MSP/CRSF packet from Pi to NSU PC.

Usage on Pi: python3 send_ground_station_lan.py <operator-PC-IPv4>
"""

import socket
import sys


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 send_ground_station_lan.py <operator-PC-IPv4>")
    # Encoded status "LAN TEST", CRSF CRC and MSPv2 CRC were computed locally.
    packet = bytes.fromhex("24583c0011000d00c80b214c414e2054455354003898")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _ in range(3):
            sock.sendto(packet, (sys.argv[1], 14550))
    print("LAN_TEST_SENT")
