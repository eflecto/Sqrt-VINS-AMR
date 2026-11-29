"""Wire-format and local transport checks for the ground station."""

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ground_station"))
sys.path.insert(0, str(ROOT / "ROS2" / "src" / "sirius_rc"))
from protocol import decode_datagram, wrap_for_test
from server import ExclusiveHTTPServer, TelemetryStore, handler_factory, udp_loop
from sirius_rc.crsf_telemetry import gps_frame, status_frame


class GroundStationTests(unittest.TestCase):
    def test_backpack_gps_and_mode(self):
        gps = decode_datagram(wrap_for_test(gps_frame(55.751244, 37.618423, 2.0, 48.0, 156.0, 12)))
        self.assertEqual(gps["type"], 0x02)
        self.assertAlmostEqual(gps["gps"]["lat"], 55.751244)
        self.assertAlmostEqual(gps["gps"]["speed_mps"], 2.0, places=1)
        self.assertEqual(gps["gps"]["satellites"], 12)
        mode = decode_datagram(wrap_for_test(status_frame("GNSS FIX")))
        self.assertEqual(mode["mode"], "GNSS FIX")

    def test_bad_crc_rejected(self):
        datagram = bytearray(wrap_for_test(status_frame("GNSS FIX")))
        datagram[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "MSPv2 CRC"):
            decode_datagram(bytes(datagram))
        datagram = bytearray(wrap_for_test(status_frame("GNSS FIX")))
        datagram[11] ^= 1
        datagram[-1] = __import__("protocol").crc8(datagram[3:-1], 0xD5)
        with self.assertRaisesRegex(ValueError, "CRSF CRC"):
            decode_datagram(bytes(datagram))

    def test_no_fix_removes_position(self):
        store = TelemetryStore()
        store.ingest(wrap_for_test(gps_frame(55.75, 37.61, 0, 0, 100, 12)), ("127.0.0.1", 14550))
        self.assertIsNotNone(store.snapshot()["gps"])
        store.ingest(wrap_for_test(status_frame("GNSS NO FIX")), ("127.0.0.1", 14550))
        self.assertIsNone(store.snapshot()["gps"])
        self.assertEqual(store.snapshot()["mode"], "GNSS NO FIX")

    def test_udp_to_http_and_staleness(self):
        store = TelemetryStore()
        stop = threading.Event()
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(0.5)
        udp_port = receiver.getsockname()[1]
        thread = threading.Thread(target=udp_loop, args=(store, receiver, stop), daemon=True)
        thread.start()
        http = ExclusiveHTTPServer(("127.0.0.1", 0), handler_factory(store))
        server_thread = threading.Thread(target=http.serve_forever, daemon=True)
        server_thread.start()
        try:
            packet = wrap_for_test(gps_frame(55.751244, 37.618423, 2.0, 48.0, 156.0, 12))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for _ in range(5):
                    sock.sendto(packet, ("127.0.0.1", udp_port))
                    time.sleep(0.04)
            url = f"http://127.0.0.1:{http.server_port}/api/telemetry"
            with urlopen(url) as response:
                body = json.load(response)
            self.assertTrue(body["connected"])
            self.assertEqual(body["gps"]["satellites"], 12)
            self.assertGreaterEqual(body["packets"], 1)
            self.assertEqual(body["sender"], "127.0.0.1")
            with urlopen(f"http://127.0.0.1:{http.server_port}/") as response:
                self.assertIn(b"/app.js", response.read())
            store.last_packet = time.monotonic() - 6
            store.last_gps = time.monotonic() - 11
            self.assertFalse(store.snapshot()["connected"])
            self.assertIsNone(store.snapshot()["gps"])
        finally:
            stop.set()
            receiver.close()
            http.shutdown()
            http.server_close()


if __name__ == "__main__":
    unittest.main()
