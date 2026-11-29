"""Record the Sirius D435i on Windows for playback through realsense2_camera."""

import argparse
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import time

import pyrealsense2 as rs


SERIAL = "947122071240"


def capture(device, output, seconds, rgbd, stop_file=None):
    config = rs.config()
    config.enable_device(SERIAL)
    for index in (1, 2):
        config.enable_stream(rs.stream.infrared, index, 640, 480, rs.format.y8, 30)
    config.enable_stream(rs.stream.gyro, rs.format.motion_xyz32f, 200)
    config.enable_stream(rs.stream.accel, rs.format.motion_xyz32f, 63)
    if rgbd:
        config.enable_stream(rs.stream.color, 640, 480, rs.format.rgb8, 30)
        config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
    config.enable_record_to_file(str(output))
    pipe = rs.pipeline()
    if not config.can_resolve(rs.pipeline_wrapper(pipe)):
        raise RuntimeError("Камера не может открыть выбранные потоки. Проверьте USB 3 и закройте RealSense Viewer.")
    sensor = device.first_depth_sensor()
    emitter = rs.option.emitter_enabled
    previous = sensor.get_option(emitter)
    sensor.set_option(emitter, 0)
    try:
        pipe.start(config)
        try:
            duration = "До команды остановки" if stop_file else f"{seconds} с"
            print(f"Запись началась. {duration}. Файл: {output}", flush=True)
            end = None if stop_file else time.monotonic() + seconds
            while (not stop_file.exists()) if stop_file else time.monotonic() < end:
                pipe.wait_for_frames(3000)
        except KeyboardInterrupt:
            print("Завершаю запись.")
        finally:
            pipe.stop()
    finally:
        sensor.set_option(emitter, previous)


def inspect_file(path, rgbd):
    counts = {}
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for name, msg_type, count in conn.execute(
            "SELECT t.name, t.type, count(m.id) FROM topics t "
            "LEFT JOIN messages m ON m.topic_id=t.id GROUP BY t.id"
        ):
            if msg_type.rsplit("/", 1)[-1] in {"Image", "CompressedImage", "Imu"}:
                stream = name.split("/")[3].lower()
                counts[stream] = counts.get(stream, 0) + count
    finally:
        conn.close()
    required = ["infrared_1", "infrared_2", "gyro_0", "accel_0"]
    if rgbd:
        required.extend(["color_0", "depth_0"])
    for stream in required:
        print(f"  {stream}: {counts.get(stream, 0)}")
    if any(not counts.get(stream) for stream in required):
        raise RuntimeError("В записи отсутствуют данные обязательного потока. Файл сохранён для диагностики.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=40)
    parser.add_argument("--stop-file", type=Path, help="Писать до появления указанного файла")
    parser.add_argument("--rgbd", action="store_true", help="Также записать цвет и глубину")
    parser.add_argument("--probe", action="store_true", help="Только проверить подключение камеры")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    context = rs.context()
    for device in context.query_devices():
        if device.get_info(rs.camera_info.serial_number) == SERIAL:
            break
    else:
        raise RuntimeError(f"D435i {SERIAL} не обнаружена. Подключите её к ноутбуку по USB 3.")
    print(f"{device.get_info(rs.camera_info.name)} {SERIAL}, USB {device.get_info(rs.camera_info.usb_type_descriptor)}")
    if args.probe:
        return
    folder = Path.home() / "Videos" / "Sirius"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / (datetime.now().strftime("d435i-%Y%m%d-%H%M%S-%f") + ".db3")
    capture(device, output, args.seconds, args.rgbd, args.stop_file)
    print("Число сохранённых измерений:")
    inspect_file(output, args.rgbd)
    print(output)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, sqlite3.Error) as error:
        sys.exit(str(error))
