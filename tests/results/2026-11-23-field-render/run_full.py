"""Process one explicitly selected, closed RealSense bag into CSV and H.264."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def store(path, obj):
    temporary = path.with_suffix(path.suffix + ".pending")
    temporary.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    temporary.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def plan(args):
    bag, mount, replay, export, render = (
        path.resolve(strict=True)
        for path in [args.bag, args.mount, args.replay, args.export, args.render]
    )
    if mount == Path(mount.anchor) or not mount.is_dir():
        raise ValueError(f"Expected an output directory, got {mount}")
    if not args.project_output and not os.path.ismount(mount):
        raise ValueError(f"Expected the external volume mount point, got {mount}")
    metadata = bag / "metadata.yaml"
    if not metadata.is_file():
        raise ValueError(
            f"Expected the closed bag DIRECTORY with metadata.yaml and MCAP files: {bag}"
        )
    import yaml

    listed = yaml.safe_load(metadata.read_text())["rosbag2_bagfile_information"][
        "relative_file_paths"
    ]
    files = [(bag / name).resolve(strict=True) for name in listed]
    if (
        not files
        or len(set(files)) != len(files)
        or any(file.suffix != ".mcap" or not file.is_relative_to(bag) for file in files)
    ):
        raise ValueError("Missing, duplicate or invalid MCAP entries in metadata.yaml")
    for helper in (replay / "run.sh", export / "export_closed.sh", render):
        if not helper.is_file():
            raise FileNotFoundError(helper)
    label = next(
        (
            p.name
            for p in (bag, *bag.parents)
            if re.fullmatch(r"pi-d435i-\d{6}-\d+", p.name)
        ),
        bag.name,
    )
    parent = mount if args.project_output else mount / "Sirius" / "field-results"
    target = (parent / label).resolve()
    if (
        not target.is_relative_to(mount)
        or target.is_relative_to(bag)
        or bag.is_relative_to(target)
    ):
        raise ValueError("Input and output directories must be separate")
    fingerprint = {
        "path": str(bag),
        "metadata_sha256": digest(metadata),
        "mcap_files": {str(p.relative_to(bag)): p.stat().st_size for p in files},
    }
    return (
        bag,
        target,
        label,
        replay / "run.sh",
        export / "export_closed.sh",
        render,
        fingerprint,
    )


def command(argv, log):
    print(f"Running {log.stem} (log: {log})", flush=True)
    with log.open("a", encoding="utf8") as handle:
        subprocess.run(
            list(map(str, argv)), stdout=handle, stderr=subprocess.STDOUT, check=True
        )


def static_only(cfg):
    values = {}
    for line in cfg.read_text(encoding="utf8").splitlines():
        key, _, value = line.partition(":")
        values[key.strip()] = value.split("#")[0].strip()
    if (
        float(values["init_window_time"]) != 4
        or values["init_dyn_use"].lower() != "false"
    ):
        raise RuntimeError(
            f"Expected static initialization with a four-second window: {cfg}"
        )


def process(args):
    bag, target, label, replay, export, renderer, subject = plan(args)
    print(f"Input  {bag}\nOutput {target}", flush=True)
    if args.check:
        return
    import fcntl

    target.mkdir(parents=True, exist_ok=True)
    with (target / ".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        identity = target / "source.json"
        if identity.exists() and load(identity) != subject:
            raise RuntimeError(f"Different input already registered at {identity}")
        store(identity, subject)
        vio, images = target / "vio", target / "images"
        # Both subprocesses receive the exact same resolved input. Each keeps its own completion marker.
        command(["bash", replay, bag, vio], target / "01-vio.log")
        static_only(vio / "estimator_config.yaml")
        if Path((vio / "bag.path").read_text().strip()).resolve() != bag:
            raise RuntimeError("Estimator reported a different source")
        command(["bash", export, bag, images], target / "02-images.log")
        if Path((images / "source.path").read_text().strip()).resolve() != bag:
            raise RuntimeError("Image exporter reported a different source")
        summary, metrics = load(images / "summary.json"), load(vio / "metrics.json")
        if sorted(summary["source_files"]) != sorted(
            Path(name).name for name in subject["mcap_files"]
        ):
            raise RuntimeError("Image exporter reported different MCAP parts")
        match = re.search(r"pi-d435i-(\d{2})(\d{2})(\d{2})-", label)
        name = ":".join(match.groups()) if match else label
        manifest = {
            "title": "Визуально-инерциальная одометрия",
            "sessions": [
                {
                    "name": name,
                    "frames_csv": "images/left.csv",
                    "video": "images/left.avi",
                    "poses": "vio/state.csv",
                    "tracks": "vio/tracks.csv.gz",
                }
            ],
        }
        config = target / "manifest.json"
        store(config, manifest)
        movie = target / f"{label}-vio.mp4"
        marker = target / "completed.json"
        inputs = {
            p.name: digest(p)
            for p in [config, renderer, images / "checksums.sha256", vio / "sha256.txt"]
        }
        if marker.exists():
            prior = load(marker)
            if (
                prior["inputs"] == inputs
                and movie.is_file()
                and digest(movie) == prior["movie_sha256"]
            ):
                print(f"Verified completed video {movie}", flush=True)
                return
        command(
            [sys.executable, renderer, config, movie, "--force"],
            target / "03-render.log",
        )
        actual = load(movie.with_suffix(".render.json"))
        if (
            len(actual["sessions"]) != 1
            or actual["width"] != 1280
            or actual["height"] != 720
            or actual["fps"] != 30
        ):
            raise ValueError("Unexpected output format")
        session = actual["sessions"][0]
        if (
            metrics["pose_count"] == 0
            and session["without_fresh_pose_frames"] != actual["frames"]
        ):
            raise RuntimeError("The movie showed poses for an uninitialized session")
        import cv2

        video = cv2.VideoCapture(str(movie))
        try:
            size = (
                round(video.get(cv2.CAP_PROP_FRAME_WIDTH)),
                round(video.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            )
            fourcc = int(video.get(cv2.CAP_PROP_FOURCC)).to_bytes(4, "little").lower()
            if (
                size != (1280, 720)
                or abs(video.get(cv2.CAP_PROP_FPS) - 30) > 0.01
                or round(video.get(cv2.CAP_PROP_FRAME_COUNT)) != actual["frames"]
                or fourcc not in (b"h264", b"avc1")
                or not video.read()[0]
            ):
                raise RuntimeError("The encoded video did not pass the decoder check")
        finally:
            video.release()
        store(
            marker,
            dict(
                inputs=inputs,
                source=str(bag),
                video=movie.name,
                movie_sha256=digest(movie),
                pose_count=metrics["pose_count"],
                image_count=summary["counts"]["left"],
                frames=actual["frames"],
                duration_s=actual["duration_s"],
                trajectory="vio/state.csv",
            ),
        )
        print(f"Verified {movie}\nTrajectory {vio / 'state.csv'}", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("bag", "mount", "replay", "export", "render"):
        cli.add_argument(name, type=Path)
    cli.add_argument(
        "--project-output", action="store_true",
        help="Write under the specified project directory on the local filesystem",
    )
    cli.add_argument(
        "--check",
        action="store_true",
        help="Validate source, mount and program paths without writing or running replay",
    )
    process(cli.parse_args())
