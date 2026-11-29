"""Re-run the recorded S2 experiment with temperature and clock sampling."""
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import threading
import time

ROOT = Path("/home/sirius_robot/sirius_ws")
ORIGINAL = ROOT / "benchmarks/autolock_ws/msmpt_autolock_replay.py"
BAG = ROOT / "recordings/msmpt-16418518/sequences-test/s2/out_0.db3"
MODEL = ROOT / "benchmarks/msmpt-s2/yolo26n-fp32.onnx"
OUT = Path(__file__).resolve().parent
PYTHON = ROOT / "benchmarks/msmpt-s2/venv/bin/python"
TEMP = Path("/sys/class/thermal/thermal_zone0/temp")
CLOCK = Path("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq")
THROTTLED = Path("/sys/devices/platform/soc/soc:firmware/get_throttled")


def read(path):
    try:
        return path.read_text().strip()
    except OSError as exc:
        return str(exc)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def execute():
    import cv2
    import numpy
    import onnxruntime
    import sirius_perception.tracker as tracker
    sources = [ORIGINAL, MODEL, Path(tracker.__file__),
               ROOT / "src/sirius_perception/sirius_perception/selection.py"]
    metadata = {
        "start_unix": time.time(), "machine": platform.machine(),
        "host": platform.node(), "python": sys.version,
        "cv2": cv2.__version__, "numpy": numpy.__version__,
        "onnxruntime": onnxruntime.__version__, "tracker_import": tracker.__file__,
        "source_sha256": {str(path): sha(path) for path in sources},
        "governor": read(CLOCK.parent / "scaling_governor"),
        "max_frequency_khz": read(CLOCK.parent / "cpuinfo_max_freq"),
        "initial_throttled": read(THROTTLED), "cooling": "installed, reported by user",
        "short_repetitions": 3, "full_repetitions": 3,
        "full_copy_change": "Only removed [:35] from the camera_1/color/image_raw list",
        "environment": {k: os.environ.get(k) for k in
                        ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2))
    shutil.copy2(ORIGINAL, OUT / "replay-35.py")
    source = ORIGINAL.read_text()
    limited = "colors = images(db, '/camera_1/color/image_raw')[:35]"
    assert source.count(limited) == 1
    (OUT / "replay-full.py").write_text(source.replace(limited, limited[:-5]))
    shutil.copy2(ROOT / "benchmarks/autolock_ws/s2-autolock-optimized.csv", OUT / "baseline-20261120.csv")
    shutil.copy2(ROOT / "benchmarks/autolock_ws/s2-autolock-optimized.log", OUT / "baseline-20261120.log")
    subprocess.run(["ps", "-eo", "pid,comm,pcpu,pmem,args", "--sort=-pcpu"],
                   stdout=(OUT / "processes-before.txt").open("w"), check=True)
    done = threading.Event()
    phase = {"name": "startup"}
    def monitor():
        with (OUT / "thermal.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["unix", "phase", "temperature_c", "frequency_khz", "throttled", "load1"])
            while not done.is_set():
                writer.writerow([time.time(), phase["name"], int(read(TEMP))/1000,
                                 read(CLOCK), read(THROTTLED), os.getloadavg()[0]])
                stream.flush()
                done.wait(.2)
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    runs = []
    try:
        for full in (False, True):
            for rep in range(1, 4):
                name = ("full" if full else "short") + f"-{rep}"
                phase["name"] = name
                cmd = [str(PYTHON), "-u", str(OUT / ("replay-full.py" if full else "replay-35.py")),
                       str(BAG), str(MODEL), str(OUT / (name + ".csv"))]
                start = time.monotonic()
                with (OUT / (name + ".log")).open("w") as stream:
                    run = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, timeout=150)
                elapsed = time.monotonic() - start
                rows = list(csv.DictReader((OUT / (name + ".csv")).open()))
                times = [float(row["processing_ms"]) for row in rows]
                info = {"name": name, "returncode": run.returncode, "frames": len(rows),
                        "wall_seconds_including_load": elapsed, "processing_seconds": sum(times)/1000,
                        "video_seconds": (int(rows[-1]["stamp_ns"])-int(rows[0]["stamp_ns"]))/1e9,
                        "peak_frame_temperature": max(float(row["temperature_c"]) for row in rows),
                        "sources": {source: sum(row["source"] == source for row in rows)
                                    for source in ("NONE", "YOLO", "KCF")},
                        "states": {state: sum(row["state"] == state for row in rows)
                                   for state in set(row["state"] for row in rows)},
                        "median_ms": {source: float(numpy.median([float(row["processing_ms"]) for row in rows if row["source"] == source]))
                                      for source in ("YOLO", "KCF")},
                        "p95_ms": {source: float(numpy.percentile([float(row["processing_ms"]) for row in rows if row["source"] == source],95))
                                  for source in ("YOLO", "KCF")}}
                runs.append(info)
                (OUT / "summary.json").write_text(json.dumps(runs, indent=2))
                print(json.dumps(info), flush=True)
                if run.returncode or len(rows) != (183 if full else 35):
                    raise RuntimeError("Run failed or ended before the expected last frame")
    finally:
        done.set()
        thread.join()
        metadata["final_throttled"] = read(THROTTLED)
        metadata["end_unix"] = time.time()
        (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2))
    (OUT / "COMPLETE").write_text("OK\n")

if __name__ == "__main__":
    execute()

