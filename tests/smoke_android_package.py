"""Run the packaged NSU on Linux/Termux-like Python and test UDP -> HTTP.

Usage: python3 smoke_android_package.py /path/to/extracted/package
"""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen


def main():
    package = Path(sys.argv[1]).resolve()
    if not (package / 'server.py').is_file():
        raise SystemExit('package directory missing server.py')
    process = subprocess.Popen(
        [sys.executable, str(package / 'server.py'), '--http-host', '127.0.0.1',
         '--http-port', '18766', '--udp-host', '127.0.0.1', '--udp-port', '14551'],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=package,
    )
    try:
        url = 'http://127.0.0.1:18766/api/telemetry'
        for _ in range(40):
            try:
                with urlopen(url, timeout=0.5) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError('HTTP server did not start')
        packet = bytes.fromhex('24583c0011000d00c80b214c414e2054455354003898')
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.sendto(packet, ('127.0.0.1', 14551))
        for _ in range(20):
            with urlopen(url, timeout=1) as response:
                state = json.load(response)
            if state['mode'] == 'LAN TEST':
                assert state['connected'] and state['packets'] == 1 and state['invalid'] == 0
                with urlopen('http://127.0.0.1:18766/') as response:
                    assert b'/app.js' in response.read()
                print('ANDROID_PACKAGE_SMOKE_PASS')
                return
            time.sleep(0.1)
        raise RuntimeError('UDP packet was not received')
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == '__main__':
    main()
