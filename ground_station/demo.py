"""Send synthetic Backpack UDP telemetry to the local ground station."""

import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ROS2" / "src" / "sirius_rc"))
from sirius_rc.crsf_telemetry import gps_frame, status_frame

try:
    from .protocol import wrap_for_test
except ImportError:
    from protocol import wrap_for_test


def main():
    print("ДЕМО: синтетическая телеметрия в localhost:14550. Роботом не управляет.")
    path = [(55.751244 + i * 0.000035, 37.618423 + i * 0.000052) for i in range(60)]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for lat, lon in path:
            for frame in (status_frame("GNSS FIX"), gps_frame(lat, lon, 1.3, 48.0, 156.0, 12)):
                sock.sendto(wrap_for_test(frame), ("127.0.0.1", 14550))
            time.sleep(1)


if __name__ == "__main__":
    main()
