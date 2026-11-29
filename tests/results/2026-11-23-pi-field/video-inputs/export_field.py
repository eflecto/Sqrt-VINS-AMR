"""Export the original left IR images and sensor header stamps from closed ROS 2 MCAPs.

Usage: python3 export_field.py PATH_TO_BAG OUTPUT_DIRECTORY
Dependencies: Python, OpenCV, numpy and either ROS 2 rosbag2_py or Python mcap.
"""
import argparse
import csv
import heapq
import json
import struct
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import cv2
import numpy as np


TOPICS = {
    "infra1/image_rect_raw": "left", "infra2/image_rect_raw": "right",
    "imu": "imu", "gyro/sample": "gyro", "accel/sample": "accel",
    "color/image_raw": "color", "color/image_rect_raw": "color",
}


def stream_type(name):
    return next((value for suffix, value in TOPICS.items() if name.endswith("/" + suffix)), None)


def records(file, available):
    try:
        from mcap.reader import make_reader
    except ImportError:
        import rosbag2_py as bag
        reader = bag.SequentialReader()
        reader.open(bag.StorageOptions(uri=str(file), storage_id="mcap"), bag.ConverterOptions("cdr", "cdr"))
        channels = [topic.name for topic in reader.get_all_topics_and_types()]
        available.update(channels)
        wanted = [name for name in channels if stream_type(name)]
        if not wanted:
            return
        reader.set_filter(bag.StorageFilter(topics=wanted))
        while reader.has_next():
            yield reader.read_next()
    else:
        with file.open("rb") as f:
            reader = make_reader(f)
            summary = reader.get_summary()
            channels = [c.topic for c in summary.channels.values()] if summary else []
            available.update(channels)
            wanted = [name for name in channels if stream_type(name)] if channels else None
            for _, channel, msg in reader.iter_messages(topics=wanted, log_time_order=False):
                available.add(channel.topic)
                if stream_type(channel.topic):
                    yield channel.topic, msg.data, msg.log_time


def header(payload):
    if payload[0:2] != b"\x00\x01":
        raise ValueError("Expected ROS 2 little-endian CDR")
    buf = memoryview(payload)[4:]
    sec, ns, string_length = struct.unpack_from("<iII", buf, 0)
    if ns >= 1_000_000_000 or not (0 < string_length <= 1024):
        raise ValueError("Invalid ROS header")
    return sec * 1_000_000_000 + ns, buf, 12 + string_length


def left_image(buf, off):
    off = (off + 3) & ~3
    height, width, n = struct.unpack_from("<III", buf, off)
    off += 12
    encoding = bytes(buf[off:off+n]).rstrip(b"\0").decode()
    if encoding not in {"mono8", "8UC1"}:
        raise ValueError(f"Unsupported IR encoding {encoding}")
    off = (off + n + 1 + 3) & ~3
    step, length = struct.unpack_from("<II", buf, off)
    if step < width or length != step*height:
        raise ValueError("Image dimensions do not agree with payload")
    return np.frombuffer(buf[off+8:off+8+length], dtype=np.uint8).reshape(height, step)[:, :width]


def still_summary(imu, samples):
    result = {}
    if len(imu) > 1:
        t0 = imu[0][0]
        early = np.array([row for row in imu if row[0]-t0 <= 4_000_000_000])
        gyro = np.linalg.norm(early[:, 1:4], axis=1)
        accel = early[:, 4:7]
        result.update(n_imu=len(early), span_s=(early[-1,0]-early[0,0])*1e-9,
                      max_gap_s=float(np.max(np.diff(early[:,0]))*1e-9) if len(early)>1 else None,
                      gyro_norm_p95_rad_s=float(np.percentile(gyro,95)),
                      gyro_norm_max_rad_s=float(gyro.max()),
                      accel_rms_about_mean_m_s2=float(np.sqrt(np.mean(np.sum((accel-accel.mean(0))**2,axis=1)))),
                      accel_norm_median_m_s2=float(np.median(np.linalg.norm(accel,axis=1))))
    pairs=[]
    for (ta,a),(tb,b) in zip(samples,samples[1:]):
        points=cv2.goodFeaturesToTrack(a,140,.01,7)
        if points is None or len(points)<8:
            continue
        next_points,status,_=cv2.calcOpticalFlowPyrLK(a,b,points,None)
        back,status_back,_=cv2.calcOpticalFlowPyrLK(b,a,next_points,None)
        ok=(status.ravel()>0)&(status_back.ravel()>0)&(np.linalg.norm(points-back,axis=2).ravel()<.65)
        if np.count_nonzero(ok)<8:
            continue
        # Report displacement in native pixels. KLT operates on a half-resolution copy.
        flow_px=2*np.linalg.norm(next_points[ok]-points[ok],axis=2).ravel()
        pairs.append(dict(from_ns=ta,to_ns=tb,inliers=int(ok.sum()),median_flow_px=float(np.median(flow_px))))
    result["visual_flow"]=pairs
    if pairs:
        result["visual_median_flow_p90_px"]=float(np.percentile([p["median_flow_px"] for p in pairs],90))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bag",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--first-part", type=int, default=0)
    args=parser.parse_args()
    source=args.bag
    if source.is_dir() and not (source/"metadata.yaml").is_file():
        raise ValueError(f"Closed bag directory with metadata.yaml required: {source}")
    if source.is_file():
        files=[source]
    else:
        import yaml
        info=yaml.safe_load((source/"metadata.yaml").read_text())["rosbag2_bagfile_information"]
        files=[source/p for p in info["relative_file_paths"]]
        if len(set(p.resolve() for p in files))!=len(files):
            raise ValueError("Duplicate MCAP entries in metadata")
        if any(not p.resolve().is_relative_to(source.resolve()) or p.suffix!=".mcap" for p in files):
            raise ValueError("Invalid MCAP path in bag metadata")
    if args.first_part < 0 or args.first_part >= len(files):
        raise ValueError("Selected MCAP part is outside the bag")
    files=files[args.first_part:]
    if not files:
        raise FileNotFoundError(source)
    for file in files:
        with file.open("rb") as f:
            f.seek(-8,2)
            if f.read()!=b"\x89MCAP0\r\n":
                raise ValueError(f"MCAP without closing magic: {file}")
    out=args.output
    if (out/"summary.json").exists():
        raise FileExistsError(f"Export already completed in {out}")
    out.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1)
    counts=Counter(); available=set(); first={}; last={}; imu=[]; samples=[]
    fields=["frame_index","stamp_ns","log_time_ns"]
    writers={}; pending=[]; video=None; first_left=None; previous=None; intervals=[]
    with ExitStack() as stack:
        def emit(stamp,order,log,frame):
            nonlocal video,first_left,previous
            if previous is not None and stamp<previous:
                raise ValueError(f"Left IR source clock regressed beyond buffer at index {order}")
            if previous is not None:
                intervals.append(stamp-previous)
            if video is None:
                video=cv2.VideoWriter(str(out/"left.avi"),cv2.VideoWriter_fourcc(*"MJPG"),30,
                                      (frame.shape[1],frame.shape[0]),False)
                if not video.isOpened():
                    raise RuntimeError("OpenCV has no MJPEG AVI writer")
                stack.callback(video.release)
                first_left=stamp
            if stamp-first_left<=4_000_000_000 and (not samples or stamp-samples[-1][0]>=240_000_000):
                samples.append((stamp,cv2.pyrDown(frame)))
            video.write(frame)
            writers["left"].writerow([counts["left"],stamp,log])
            counts["left"]+=1; previous=stamp
        seq=0
        for file in files:
            for name,payload,log in records(file,available):
                kind=stream_type(name)
                stamp,buf,off=header(payload)
                first.setdefault(kind,stamp); last[kind]=stamp
                if kind not in writers:
                    handle=stack.enter_context((out/(kind+".csv")).open("w",newline=""))
                    writers[kind]=csv.writer(handle)
                    writers[kind].writerow(fields + (["wx","wy","wz","ax","ay","az"] if kind in {"imu","gyro","accel"} else []))
                if kind=="left":
                    frame=left_image(buf,off)
                    heapq.heappush(pending,(stamp,seq,log,frame))
                    seq+=1
                    if len(pending)>9:
                        emit(*heapq.heappop(pending))
                else:
                    values=[]
                    if kind in {"imu","gyro","accel"}:
                        values_all=struct.unpack_from("<37d",buf,(off+7)&~7)
                        values=list(values_all[13:16]+values_all[25:28])
                        if kind=="imu" and stamp-first[kind]<=4_100_000_000:
                            imu.append((stamp,*values))
                    writers[kind].writerow([counts[kind],stamp,log,*values])
                    counts[kind]+=1
        while pending:
            emit(*heapq.heappop(pending))
    if not counts["left"]:
        raise RuntimeError("No left IR frames in bag")
    first["left"]=first_left; last["left"]=previous
    result=dict(source_uri=str(source.resolve()),source_files=[f.name for f in files],topics=sorted(available),counts=dict(counts),
                first_stamp_ns=first,last_stamp_ns=last,codec="MJPG",avi_nominal_fps=30,
                left_stamp_duplicate_count=intervals.count(0),
                left_max_gap_s=max(intervals,default=0)*1e-9,
                left_median_frame_interval_s=float(np.median(intervals))*1e-9 if intervals else None,
                first_four_seconds=still_summary(imu,samples))
    pending_summary=out/"summary.json.part"
    pending_summary.write_text(json.dumps(result,indent=2))
    pending_summary.replace(out/"summary.json")
    print(json.dumps(dict(counts=result["counts"],span_s=(previous-first_left)*1e-9)),flush=True)


if __name__=="__main__":
    main()
