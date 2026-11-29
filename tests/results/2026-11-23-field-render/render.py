"""Render timestamped RealSense recordings and independent VIO sessions as one H.264 film."""

import argparse
import csv
import gzip
import json
import math
import os
import shutil
import subprocess
import time
from decimal import Decimal
from itertools import groupby
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, FPS = 1280, 720, 30
SECOND = 1_000_000_000
PAPER = "#f6f6f0"
INK = "#18312f"
MUTED = "#516561"
TEAL = (114, 114, 0)  # BGR
ORANGE = (39, 93, 222)
MAP = (763, 136, 1238, 601)
CAM = (32, 117, 688, 516)
ROOT = Path(__file__).resolve().parent


def ns(row):
    if "stamp_ns" in row:
        return int(row["stamp_ns"])
    return int(Decimal(row["stamp_s"]) * SECOND)


def datafile(path):
    return (
        gzip.open(path, "rt", encoding="utf-8-sig", newline="")
        if path.suffix == ".gz"
        else path.open(encoding="utf-8-sig", newline="")
    )


def timestamp(seconds):
    tenths = max(0, int(seconds * 10 + 1e-7))
    return f"{tenths // 600:02d}:{(tenths // 10) % 60:02d}.{tenths % 10}"


def font(size, bold=False):
    choices = (
        [
            ROOT.parents[2]
            / "docs/architecture/figures/fonts/montserrat/Montserrat-SemiBold.ttf"
        ]
        if bold
        else []
    )
    choices += [
        Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu")
        / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
    ]
    return ImageFont.truetype(str(next(f for f in choices if f.is_file())), size)


def text(draw, xy, string, size=18, color=INK, bold=False, anchor=None):
    draw.text(xy, string, font=font(size, bold), fill=color, anchor=anchor)


def ffmpeg(program):
    if program:
        return str(program)
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    if os.name == "nt":
        tools = (
            Path(os.environ.get("LOCALAPPDATA", "."))
            / "SiriusRobot/render-tools/imageio_ffmpeg/binaries"
        )
        binaries = sorted(tools.glob("ffmpeg*.exe"))
        if binaries:
            return str(binaries[-1])
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise SystemExit("Install ffmpeg with libx264 or pass --ffmpeg PATH.")


def number(canvas, string, xy, color=(69, 83, 78), size=0.59):
    cv2.putText(
        canvas, string, xy, cv2.FONT_HERSHEY_SIMPLEX, size, color, 1, cv2.LINE_AA
    )


def nice_step(target):
    base = 10 ** math.floor(math.log10(max(target, 1e-9)))
    return min(
        (base * x for x in (1, 2, 5, 10)), key=lambda x: abs(math.log(x / target))
    )


class Frames:
    def __init__(self, root, cfg):
        with datafile(root / cfg["frames_csv"]) as f:
            rows = list(csv.DictReader(f))
        self.t = np.array([ns(r) for r in rows], dtype=np.int64)
        if len(rows) < 2 or self.t[-1] == self.t[0] or np.any(np.diff(self.t) < 0):
            raise ValueError("Camera timestamps must not regress within a session")
        self.ids = [int(r["frame_index"]) for r in rows]
        if self.ids != list(range(len(rows))):
            raise ValueError("frames_csv must enumerate all input images starting at 0")
        self.video = None
        self.files = None
        if cfg.get("video"):
            self.video = cv2.VideoCapture(str(root / cfg["video"]))
            if not self.video.isOpened():
                raise ValueError(f"Cannot open video {cfg['video']}")
        else:
            base = root / cfg.get("frames_dir", ".")
            self.files = [base / r["path"] for r in rows]
        self.index = -1
        self.img = None

    def fetch(self, i):
        if self.index == i:
            return self.img
        if self.video is None:
            self.img = cv2.imread(str(self.files[i]), cv2.IMREAD_COLOR)
        else:
            if self.index == -1 and i > 0:
                if not self.video.set(cv2.CAP_PROP_POS_FRAMES, i):
                    raise ValueError(f"Cannot seek in source video to frame {i}")
            else:
                for _ in range(self.index + 1, i):
                    if not self.video.grab():
                        raise ValueError("Source video shorter than timestamps")
            valid, self.img = self.video.read()
            if not valid:
                raise ValueError(f"Source video unavailable at frame {i}")
        if self.img is None:
            raise ValueError(f"Missing source frame {i}")
        self.index = i
        return self.img

    def close(self):
        if self.video is not None:
            self.video.release()


class RecordedTracks:
    def __init__(self, filename):
        self.handle = datafile(filename)
        self.groups = groupby(csv.DictReader(self.handle), key=ns)
        self.next = self.read()

    def read(self):
        item = next(self.groups, None)
        if item is None:
            return None
        stamp, entries = item
        points = np.array(
            [[float(r["u"]), float(r["v"])] for r in entries], np.float32
        ).reshape(-1, 2)
        return stamp, points

    def points(self, stamp):
        while self.next and self.next[0] < stamp - 1_000_000:
            self.next = self.read()
        if self.next and abs(self.next[0] - stamp) <= 1_000_000:
            return self.next[1]
        return np.empty((0, 2), dtype=np.float32)


class ImageTracks:
    def __init__(self):
        self.gray, self.pts = None, None

    def points(self, frame, reset):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        p = np.empty((0, 2), dtype=np.float32)
        if not reset and self.gray is not None and len(self.pts):
            fwd, ok, _ = cv2.calcOpticalFlowPyrLK(
                self.gray, gray, self.pts, None, winSize=(21, 21), maxLevel=2
            )
            back, ok2, _ = cv2.calcOpticalFlowPyrLK(
                gray, self.gray, fwd, None, winSize=(21, 21), maxLevel=2
            )
            back, fwd = back.reshape(-1, 2), fwd.reshape(-1, 2)
            good = (
                ok.ravel().astype(bool)
                & ok2.ravel().astype(bool)
                & (np.linalg.norm(back - self.pts, axis=1) < 1.0)
            )
            p = fwd[good]
        height, width = gray.shape
        p = p[
            (p[:, 0] >= 3)
            & (p[:, 0] < width - 3)
            & (p[:, 1] >= 3)
            & (p[:, 1] < height - 3)
        ]
        if len(p) < 95:
            mask = np.full(gray.shape, 255, dtype=np.uint8)
            for x, y in p:
                cv2.circle(mask, (round(x), round(y)), 9, 0, -1)
            extra = cv2.goodFeaturesToTrack(gray, 125 - len(p), 0.014, 10, mask=mask)
            if extra is not None:
                p = np.vstack([p, extra.reshape(-1, 2)])
        self.gray, self.pts = gray, p
        return p


def panel(title, name, missing_pose):
    pix = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(pix)
    text(draw, (32, 16), title, 31, bold=True)
    text(
        draw,
        (1244, 24),
        name,
        17,
        anchor="ra",
    )
    draw.line((32, 71, 1248, 71), fill="#c4ceca")
    text(draw, (32, 83), "Левая ИК-камера", 21, bold=True)
    text(draw, (746, 83), "Траектория в плане", 21, bold=True)
    text(draw, (1246, 89), "X / Y, м", 15, color=MUTED, anchor="ra")
    draw.rectangle((746, 117, 1247, 632), fill="#edf1ed")
    if missing_pose:
        text(draw, (997, 358), "Поза не рассчитана", 21, color=MUTED, anchor="mm")
    draw.line((32, 649, 1248, 649), fill="#c4ceca")
    text(draw, (32, 665), "Время", 15, color=MUTED)
    return cv2.cvtColor(np.asarray(pix), cv2.COLOR_RGB2BGR)


def load_poses(root, cfg, low, high):
    if not cfg.get("poses"):
        return np.array([], dtype=np.int64), np.empty((0, 3))
    with datafile(root / cfg["poses"]) as f:
        rows = csv.DictReader(f)
        keys = (
            ("x", "y", "z") if "x" in (rows.fieldnames or ()) else ("x_m", "y_m", "z_m")
        )
        data = [(ns(r), [float(r[k]) for k in keys]) for r in rows]
    if not data:
        return np.array([], dtype=np.int64), np.empty((0, 3))
    t = np.array([a for a, _ in data], dtype=np.int64)
    p = np.array([b for _, b in data])
    if not np.isfinite(p).all() or np.any(np.diff(t) <= 0):
        raise ValueError(
            "Pose timestamps must increase and all positions must be finite"
        )
    keep = (t >= low) & (t <= high)
    t, p = t[keep], p[keep]
    if len(t):
        p -= p[0]
    return t, p


def prepare_map(canvas, positions):
    x0, y0, x1, y1 = MAP
    low, high = positions[:, :2].min(axis=0), positions[:, :2].max(axis=0)
    scale = min(
        (x1 - x0 - 68) / max(0.50, high[0] - low[0]),
        (y1 - y0 - 64) / max(0.50, high[1] - low[1]),
    )
    center = (low + high) * 0.5
    pixel_center = np.array([(x0 + x1) / 2, (y0 + y1) / 2])

    def project(xy):
        return np.round(pixel_center + (xy - center) * [scale, -scale]).astype(int)

    step = nice_step(83 / scale)
    for axis in range(2):
        size = (x1 - x0 if axis == 0 else y1 - y0) / scale
        lo, hi = center[axis] - size / 2, center[axis] + size / 2
        for real in np.arange(math.ceil(lo / step), math.floor(hi / step) + 1) * step:
            world = center.copy()
            world[axis] = real
            x, y = project(world)
            if axis == 0:
                cv2.line(canvas, (x, y0), (x, y1), (214, 222, 215), 1, cv2.LINE_AA)
            else:
                cv2.line(canvas, (x0, y), (x1, y), (214, 222, 215), 1, cv2.LINE_AA)
    bar = max(
        s
        for s in (step * 0.1, step * 0.2, step * 0.5, step, step * 2)
        if s * scale <= 70
    )
    start = (x0 + 4, 620)
    end = (start[0] + int(round(scale * bar)), 620)
    cv2.line(canvas, start, end, (96, 109, 95), 2, cv2.LINE_AA)
    number(canvas, f"{bar:g} m", (end[0] + 8, 625), size=0.46)
    number(canvas, "X", (x1 - 24, y1), size=0.43)
    cv2.arrowedLine(
        canvas,
        (x1 - 19, y1 - 18),
        (x1 - 1, y1 - 18),
        (93, 111, 100),
        1,
        cv2.LINE_AA,
        tipLength=0.27,
    )
    number(canvas, "Y", (x1 - 35, y1 - 35), size=0.43)
    cv2.arrowedLine(
        canvas,
        (x1 - 19, y1 - 18),
        (x1 - 19, y1 - 46),
        (93, 111, 100),
        1,
        cv2.LINE_AA,
        tipLength=0.22,
    )
    return project(positions[:, :2])


def image_tile(frame, points):
    _, _, w, h = CAM
    k = min(w / frame.shape[1], h / frame.shape[0])
    shown = cv2.resize(
        frame,
        (round(frame.shape[1] * k), round(frame.shape[0] * k)),
        interpolation=cv2.INTER_LINEAR,
    )
    for x, y in points:
        if np.isfinite(x) and np.isfinite(y):
            center = (round(float(x) * k), round(float(y) * k))
            cv2.circle(shown, center, 3, (20, 42, 34), 2, cv2.LINE_AA)
            cv2.circle(shown, center, 2, (156, 237, 107), 1, cv2.LINE_AA)
    tile = np.full((h, w, 3), (38, 44, 40), np.uint8)
    left = (w - shown.shape[1]) // 2
    top = (h - shown.shape[0]) // 2
    tile[top : top + shown.shape[0], left : left + shown.shape[1]] = shown
    return tile


def notice(string, size):
    image = Image.new("RGB", size, "#27332f")
    text(
        ImageDraw.Draw(image),
        (size[0] // 2, size[1] // 2),
        string,
        21,
        "#e3ede5",
        anchor="mm",
    )
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def slate(name, next_name):
    image = Image.new("RGB", (WIDTH, HEIGHT), "#173a36")
    d = ImageDraw.Draw(image)
    text(d, (85, 220), "Разрыв записи", 56, "#f8f8ed", True)
    text(d, (85, 319), f"{name}   →   {next_name}", 27, "#bce1ce")
    text(
        d,
        (85, 388),
        "В следующей сессии свои начало координат и ориентация.",
        22,
        "#e1e9dd",
    )
    d.line((85, 472, 360, 472), fill="#b5cfb3", width=2)
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def render(root, cfg, title, offset, total_frames, output):
    data = Frames(root, cfg)
    tracks = RecordedTracks(root / cfg["tracks"]) if cfg.get("tracks") else None
    tracker = ImageTracks()
    try:
        delta = int(round(cfg.get("camera_to_pose_offset_s", 0) * SECOND))
        lo, hi = bounds(data.t, cfg)
        count = frames_for(lo, hi)
        pt, xyz = load_poses(root, cfg, lo + delta, hi + delta)
        path = panel(title, cfg["name"], not len(pt))
        px = prepare_map(path, xyz) if len(pt) else []
        gap_cam = cfg.get("max_frame_age_s", 0.30) * SECOND
        gap_pose = cfg.get("max_pose_gap_s", 0.30) * SECOND
        missing_img = notice("Пропуск ИК-кадров", CAM[2:])
        states = {}
        for desc in (
            "Ожидание инициализации",
            "Нет свежей оценки",
            "Начало",
            "Текущая",
        ):
            w = Image.new("RGB", (210, 25), "#edf1ed")
            text(ImageDraw.Draw(w), (0, 1), desc, 15, MUTED)
            states[desc] = cv2.cvtColor(np.asarray(w), cv2.COLOR_RGB2BGR)
        # Built once. New confirmed poses extend this persistent raster incrementally.
        j = 0
        last = -1
        point_count = 0
        shown = None
        missing_cam_frames = 0
        missing_pose_frames = 0
        decoded_images = 0
        images_with_points = 0
        for k in range(count):
            stamp = min(hi, lo + (k * SECOND) // FPS)
            frame_id = int(np.searchsorted(data.t, stamp, side="right") - 1)
            if frame_id != last:
                raw = data.fetch(frame_id)
                reset = last < 0 or data.t[frame_id] - data.t[last] > gap_cam
                pts = (
                    tracks.points(
                        int(data.t[frame_id])
                        + int(round(cfg.get("camera_to_tracks_offset_s", 0) * SECOND))
                    )
                    if tracks
                    else tracker.points(raw, reset)
                )
                point_count = len(pts)
                shown = image_tile(raw, pts)
                last = frame_id
                decoded_images += 1
                images_with_points += int(point_count > 0)
            aligned = stamp + delta
            while j < len(pt) and pt[j] <= aligned:
                if j > 0 and pt[j] - pt[j - 1] <= gap_pose:
                    cv2.line(path, tuple(px[j - 1]), tuple(px[j]), TEAL, 3, cv2.LINE_AA)
                j += 1
            canvas = path.copy()
            x, y, w, h = CAM
            current = stamp - data.t[frame_id] <= gap_cam
            canvas[y : y + h, x : x + w] = shown if current else missing_img
            if not current:
                missing_cam_frames += 1
            if j:
                cv2.circle(canvas, tuple(px[0]), 6, (38, 84, 46), 2, cv2.LINE_AA)
            if j and aligned - pt[j - 1] <= gap_pose:
                cv2.circle(
                    canvas, tuple(px[j - 1]), 9, (247, 247, 242), -1, cv2.LINE_AA
                )
                cv2.circle(canvas, tuple(px[j - 1]), 6, ORANGE, -1, cv2.LINE_AA)
                cv2.circle(canvas, (993, 621), 4, ORANGE, -1, cv2.LINE_AA)
                canvas[608:633, 1003:1213] = states["Текущая"]
            else:
                missing_pose_frames += 1
                if len(pt):
                    canvas[608:633, 1003:1213] = states[
                        "Нет свежей оценки" if j else "Ожидание инициализации"
                    ]
            if j:
                cv2.circle(canvas, (898, 621), 4, (38, 84, 46), 1, cv2.LINE_AA)
                canvas[608:633, 909:981] = states["Начало"][:, :72]
            number(
                canvas,
                timestamp((stamp - lo) / SECOND)
                + " / "
                + timestamp((hi - lo) / SECOND),
                (99, 683),
                size=0.60,
            )
            cv2.line(canvas, (315, 675), (1247, 675), (208, 219, 209), 3)
            cv2.line(
                canvas,
                (315, 675),
                (315 + int(932 * (offset + k + 1) / total_frames), 675),
                TEAL,
                3,
            )
            output.write(canvas)
            if (k + 1) % (30 * FPS) == 0:
                print(f"Encoded input frames: {offset + k + 1}/{total_frames}", flush=True)
        return dict(
            name=cfg["name"],
            frames=count,
            source_range_ns=[int(lo), int(hi)],
            tracks="estimator frontend" if tracks else "independent Shi–Tomasi/KLT",
            poses=len(pt),
            images_decoded=decoded_images,
            images_with_points=images_with_points,
            without_fresh_image_frames=missing_cam_frames,
            without_fresh_pose_frames=missing_pose_frames,
        )
    finally:
        data.close()
        if tracks:
            tracks.handle.close()


def bounds(t, cfg):
    start = t[0] + int(round(cfg.get("clip_start_s", 0) * SECOND))
    end = (
        t[-1]
        if "clip_end_s" not in cfg
        else t[0] + int(round(cfg["clip_end_s"] * SECOND))
    )
    if not t[0] <= start < end <= t[-1] + 1000:
        raise ValueError(f"Requested clip outside camera time range for {cfg['name']}")
    return int(start), int(min(end, t[-1]))


def frames_for(start, end):
    return (int(end - start) * FPS + SECOND - 1) // SECOND + 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--ffmpeg")
    p.add_argument("--force", action="store_true")
    p.add_argument("--crf", type=int, default=19)
    p.add_argument("--preset", default="veryfast")
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    root = args.manifest.resolve().parent
    sessions = manifest["sessions"]
    if not sessions:
        raise ValueError("Manifest has no sessions")
    if args.output.exists() and not args.force:
        raise FileExistsError(args.output)
    if args.output.suffix.lower() != ".mp4":
        raise ValueError("Choose an .mp4 output")
    lengths = []
    for cfg in sessions:
        with datafile(root / cfg["frames_csv"]) as f:
            times = [ns(r) for r in csv.DictReader(f)]
        lengths.append(frames_for(*bounds(times, cfg)))
    inter = round(float(manifest.get("transition_s", 1.5)) * FPS)
    if len(sessions) > 1 and inter < 1:
        raise ValueError(
            "A visible transition is required between independent sessions"
        )
    total = sum(lengths) + inter * (len(sessions) - 1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_name(args.output.stem + f".{os.getpid()}.partial.mp4")
    command = [
        ffmpeg(args.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        args.preset,
        "-crf",
        str(args.crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-y",
        str(temp),
    ]
    cv2.setNumThreads(max(1, min(3, os.cpu_count() or 1)))
    started = time.monotonic()
    offset = 0
    details = []
    proc = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        with proc.stdin as output:
            for i, cfg in enumerate(sessions):
                if i:
                    card = slate(sessions[i - 1]["name"], cfg["name"])
                    for _ in range(inter):
                        output.write(card)
                    offset += inter
                details.append(
                    render(
                        root,
                        cfg,
                        manifest.get("title", "Визуально-инерциальная одометрия"),
                        offset,
                        total,
                        output,
                    )
                )
                offset += lengths[i]
                print(
                    f"{i + 1}/{len(sessions)}: {cfg['name']} ({lengths[i]} frames)",
                    flush=True,
                )
        if proc.wait():
            raise RuntimeError("ffmpeg exited with error")
        if offset != total:
            raise RuntimeError("Unexpected edit length")
        temp.replace(args.output)
    except BaseException:
        proc.kill()
        proc.wait()
        temp.unlink(missing_ok=True)
        raise
    witness = dict(
        output=str(args.output),
        width=WIDTH,
        height=HEIGHT,
        fps=FPS,
        frames=total,
        duration_s=total / FPS,
        transition_frames=inter * (len(sessions) - 1),
        wall_s=time.monotonic() - started,
        sessions=details,
    )
    args.output.with_suffix(".render.json").write_text(
        json.dumps(witness, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(f"{total / FPS:.2f} s video in {witness['wall_s']:.1f} s", flush=True)


if __name__ == "__main__":
    main()
