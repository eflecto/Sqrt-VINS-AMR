#!/usr/bin/env python3
"""Start, stop or inspect a detached D435i stereo/IMU recorder on the Raspberry Pi."""
import argparse
import shutil
import os
import re
from datetime import datetime
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path.home() / "sqrtvins_ws" / "recordings"
CURRENT = ROOT / ".d435i-current"
UNIT = "sirius-d435i-record"
TOPICS = [
    "infra1/image_rect_raw", "infra2/image_rect_raw", "infra1/camera_info",
    "infra2/camera_info", "infra1/metadata", "infra2/metadata", "imu",
    "gyro/sample", "accel/sample", "gyro/metadata", "accel/metadata",
    "gyro/imu_info", "accel/imu_info", "extrinsics/depth_to_infra1",
    "extrinsics/depth_to_infra2", "extrinsics/depth_to_gyro", "extrinsics/depth_to_accel",
]


LIVE = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "sirius-record-session"
STATUS = LIVE.with_name("sirius-record-status")


def set_status(label):
    temp = STATUS.with_suffix(".tmp")
    temp.write_text(label + "\n")
    temp.replace(STATUS)


def active():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT]).returncode == 0


def verify_chunk(chunk):
    result = subprocess.run(["ros2", "bag", "info", "-s", "mcap", str(chunk)],
                            capture_output=True, text=True, timeout=15, check=True)
    counts = dict(re.findall(r"Topic: (\S+) \| Type: [^|]+\| Count: (\d+)", result.stdout))
    for name in ("infra1/image_rect_raw", "infra2/image_rect_raw", "imu"):
        if int(counts.get("/camera/camera/" + name, 0)) == 0:
            raise RuntimeError(f"Missing {name} in {chunk.name}")


def confirm_saved(folder):
    bag = folder / "stereo-imu"
    if not (bag / "metadata.yaml").is_file():
        raise RuntimeError("Recorder did not close metadata")
    # Check totals across the recording. A clean last split can contain only a few messages.
    verify_chunk(bag)
    last = max(bag.glob("stereo-imu_*.mcap"), key=lambda p: int(p.stem.rsplit("_", 1)[1]))
    subprocess.run(["ros2", "bag", "info", "-s", "mcap", str(last)],
                   check=True, capture_output=True, timeout=15)
    os.sync()
    set_status("REC SAVED")


def run_capture():
    folder = Path.cwd()
    stop_file = folder / "STOP"
    def stop_requested(signum, frame):
        stop_file.touch()
    signal.signal(signal.SIGTERM, stop_requested)
    signal.signal(signal.SIGINT, stop_requested)

    def launch(name, args):
        with (folder / (name + ".log")).open("ab", buffering=0) as log:
            process = subprocess.Popen(args, stdout=log, stderr=log, start_new_session=True)
        return process

    camera = launch("camera", ["ros2", "launch", "realsense2_camera", "rs_launch.py",
        "enable_infra1:=true", "enable_infra2:=true", "depth_module.infra_profile:=640x480x30",
        "enable_color:=false", "enable_depth:=false", "enable_gyro:=true", "enable_accel:=true",
        "gyro_fps:=200", "accel_fps:=63", "unite_imu_method:=2", "enable_sync:=false"])
    recorder = None
    try:
        recorder = launch("record", ["ros2", "bag", "record", "-s", "mcap",
            "-o", str(folder / "stereo-imu"), "-b", "268435456", "--topics",
            *["/camera/camera/" + name for name in TOPICS], "/tf_static"])
        emitter_set = False
        next_chunk = 0
        deadline = time.monotonic() + 90
        last_bytes = -1
        last_growth = time.monotonic()
        label = None
        while not stop_file.exists():
            bag = folder / "stereo-imu"
            if (bag / f"stereo-imu_{next_chunk + 1}.mcap").exists():
                verify_chunk(bag / f"stereo-imu_{next_chunk}.mcap")
                (folder / "verified-chunk").write_text(f"{next_chunk}\n")
                next_chunk += 1
                deadline = time.monotonic() + 90
            current = bag / f"stereo-imu_{next_chunk}.mcap"
            if current.exists():
                size = current.stat().st_size
                if size != last_bytes:
                    last_bytes, last_growth = size, time.monotonic()
            state = "REC ON" if next_chunk and time.monotonic() - last_growth < 3 else "REC WAIT"
            if state != label:
                set_status(state)
                label = state
            if time.monotonic() > deadline:
                raise RuntimeError("No complete stereo/IMU chunk within 90 seconds")
            if shutil.disk_usage(folder).free < 2 * 1024**3:
                raise RuntimeError("Low disk space. Closing recording.")
            if camera.poll() is not None or recorder.poll() is not None:
                raise RuntimeError("Camera or recorder exited. See camera.log and record.log.")
            if not emitter_set and "RealSense Node Is Up" in (folder / "camera.log").read_text(errors="replace"):
                with (folder / "emitter.log").open("ab") as out:
                    subprocess.run(["ros2", "param", "set", "/camera/camera", "depth_module.emitter_enabled", "0"],
                                   stdout=out, stderr=out, timeout=12)
                emitter_set = True
            time.sleep(.4)
    finally:
        set_status("REC SAVING")
        for process in (recorder, camera):
            if process and process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                process.wait()
    if recorder.returncode not in (0, -signal.SIGINT):
        raise RuntimeError(f"Recorder exited with {recorder.returncode}")
    confirm_saved(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status", "_boot"])
    action = parser.parse_args().action
    if action == "_boot":
        ROOT.mkdir(parents=True, exist_ok=True)
        LIVE.unlink(missing_ok=True)
        set_status("REC WAIT")
        print("Waiting for D435i and disk space", flush=True)
        while True:
            devices = Path("/sys/bus/usb/devices").glob("*/idProduct")
            try:
                present = any(d.read_text().strip().lower() == "0b3a"
                              and d.with_name("idVendor").read_text().strip() == "8086"
                              for d in devices)
            except FileNotFoundError:
                continue
            if present and shutil.disk_usage(ROOT).free > 3 * 1024**3:
                break
            time.sleep(2)
        now = datetime.now()
        folder = ROOT / now.strftime("%Y-%m-%d") / now.strftime("pi-d435i-%H%M%S-%f")
        folder.mkdir(parents=True)
        with tempfile.NamedTemporaryFile("w", dir=ROOT, delete=False) as pointer:
            print(folder, file=pointer)
        os.replace(pointer.name, CURRENT)
        LIVE.write_text(str(folder))
        os.chdir(folder)
        try:
            run_capture()
        except Exception:
            set_status("REC ERROR")
            raise
        finally:
            LIVE.unlink(missing_ok=True)
        return
    if action in ("start", "stop"):
        subprocess.run(["systemctl", "--user", action, UNIT], check=True)
    if active() and not LIVE.exists():
        print("WAITING for D435i or disk space")
        return
    if not CURRENT.exists():
        print("No recording has been started.")
        return
    folder = Path(CURRENT.read_text().strip())
    bag = folder / "stereo-imu"
    size = sum(p.stat().st_size for p in bag.glob("*.mcap"))
    state = ("CAPTURING" if size else "STARTING") if active() else (
        "CLOSED" if (bag / "metadata.yaml").exists() else "INCOMPLETE")
    if state == "CAPTURING" and (folder / "verified-chunk").exists():
        state = "RECORDING (stereo + IMU verified)"
    print(state, folder, f"{size/1024**2:.1f} MiB")


if __name__ == "__main__":
    main()
