"""Sirius ground station: local UDP gateway and responsive browser UI.

Python standard library only. Run on the operator's Windows/Linux computer;
the computer and GX12 TX Backpack must share a local Wi-Fi network.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import socket
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .protocol import decode_datagram
except ImportError:
    from protocol import decode_datagram

STATIC = Path(__file__).with_name("static")


class TelemetryStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.last_packet = None
        self.last_gps = None
        self.last_mode = None
        self.last_link = None
        self.last_battery = None
        self.gps = None
        self.mode = None
        self.link = None
        self.battery = None
        self.sender = None
        self.packets = 0
        self.invalid = 0
        self.types = {}
        self.track = deque(maxlen=300)

    def ingest(self, packet: bytes, address: tuple[str, int]) -> None:
        now = time.monotonic()
        try:
            event = decode_datagram(packet)
        except ValueError:
            with self.lock:
                self.invalid += 1
            return
        with self.lock:
            self.sender = address[0]
            self.last_packet = now
            self.packets += 1
            kind = f"0x{event['type']:02X}"
            self.types[kind] = self.types.get(kind, 0) + 1
            if "gps" in event:
                self.gps = event["gps"]
                self.last_gps = now
                pos = [self.gps["lat"], self.gps["lon"]]
                if not self.track or self.track[-1] != pos:
                    self.track.append(pos)
            if "mode" in event:
                self.mode = event["mode"]
                self.last_mode = now
                if self.mode in ("GNSS WAIT", "GNSS NO FIX"):
                    self.gps = None
                    self.last_gps = None
            if "link" in event:
                self.link = event["link"]
                self.last_link = now
            if "battery" in event:
                self.battery = event["battery"]
                self.last_battery = now

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self.lock:
            age = lambda value: None if value is None else round(now - value, 1)
            connected = self.last_packet is not None and now - self.last_packet < 5
            return {
                "connected": connected,
                "packet_age_s": age(self.last_packet),
                "gps_age_s": age(self.last_gps),
                "mode_age_s": age(self.last_mode),
                "link_age_s": age(self.last_link),
                "battery_age_s": age(self.last_battery),
                "gps": self.gps if connected and self.last_gps is not None and now - self.last_gps < 10 else None,
                "mode": self.mode if connected and self.last_mode is not None and now - self.last_mode < 10 else None,
                "link": self.link if connected and self.last_link is not None and now - self.last_link < 10 else None,
                "battery": self.battery if connected and self.last_battery is not None and now - self.last_battery < 30 else None,
                "sender": self.sender,
                "packets": self.packets,
                "invalid": self.invalid,
                "types": dict(self.types),
                "track": list(self.track),
                "uptime_s": round(now - self.started),
            }


def udp_loop(store: TelemetryStore, sock: socket.socket, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            data, address = sock.recvfrom(1024)
        except socket.timeout:
            continue
        except OSError:
            break
        store.ingest(data, address)


class ExclusiveHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False


def handler_factory(store: TelemetryStore):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/api/telemetry":
                body = json.dumps(store.snapshot(), ensure_ascii=False, separators=(",", ":")).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            file_path = STATIC / ("index.html" if path == "/" else path.lstrip("/"))
            if not file_path.resolve().is_relative_to(STATIC.resolve()) or not file_path.is_file():
                self.send_error(404)
                return
            body = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(file_path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Sirius NSU telemetry gateway")
    parser.add_argument("--http-host", default="0.0.0.0")
    parser.add_argument("--http-port", type=int, default=8765)
    parser.add_argument("--udp-host", default="0.0.0.0")
    parser.add_argument("--udp-port", type=int, default=14550)
    parser.add_argument("--open", action="store_true", help="open the dashboard in the default browser")
    args = parser.parse_args()
    store = TelemetryStore()
    stop = threading.Event()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        try:
            udp.bind((args.udp_host, args.udp_port))
        except OSError:
            raise SystemExit(f"UDP port {args.udp_port} is busy. Sirius NSU may already be running.") from None
        udp.settimeout(0.5)
        try:
            http = ExclusiveHTTPServer((args.http_host, args.http_port), handler_factory(store))
        except OSError:
            raise SystemExit(f"HTTP port {args.http_port} is busy. Sirius NSU may already be running.") from None
        with http as server:
            listener = threading.Thread(target=udp_loop, args=(store, udp, stop), daemon=True)
            listener.start()
            print(f"Sirius NSU: http://localhost:{args.http_port}  |  UDP {args.udp_port}", flush=True)
            if args.http_host == '127.0.0.1':
                print(f"На этом устройстве откройте http://127.0.0.1:{args.http_port}", flush=True)
            else:
                print("Для телефона откройте http://<IPv4 ноутбука>:%d в той же локальной сети." % args.http_port, flush=True)
            if args.open:
                webbrowser.open(f"http://localhost:{args.http_port}")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()


if __name__ == "__main__":
    main()
