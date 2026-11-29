"""Read only selected original stereo frames and nearby IMU samples from MCAP."""
import json
import struct
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
from rclpy.serialization import deserialize_message
from rosbag2_py import ConverterOptions, SequentialReader, StorageFilter, StorageOptions
from sensor_msgs.msg import Image, Imu


def file_interval(path):
    with path.open("rb") as f:
        f.seek(-37,2)
        opcode,length = struct.unpack("<BQ",f.read(9))
        if opcode != 2 or length != 20:
            raise ValueError(f"Missing MCAP footer: {path}")
        start,offsets,_ = struct.unpack("<QQI",f.read(20))
        f.seek(start)
        chunks = []
        while f.tell()<offsets:
            opcode,size = struct.unpack("<BQ",f.read(9))
            if opcode == 8:
                chunks.append(struct.unpack("<QQ",f.read(16)))
                size -= 16
            f.seek(size,1)
        if not chunks:
            raise ValueError(f"Missing chunk index: {path}")
        return min(x[0] for x in chunks),max(x[1] for x in chunks)


def main():
    folder,request,out = map(Path,sys.argv[1:4])
    targets = json.loads(request.read_text())
    topics = ["/camera/camera/"+x for x in ("infra1/image_rect_raw","infra2/image_rect_raw","imu")]
    files = [(file_interval(path),path) for path in folder.glob("*.mcap")]
    index = {}
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as archive:
        for target in sorted({t for item in targets for t in item["pair"]}):
            t_ns = round(target*1e9)
            candidates = {}; samples = []
            margin = 500_000_000
            for (lo,hi),path in files:
                if hi<t_ns-margin or lo>t_ns+margin:
                    continue
                reader=SequentialReader()
                reader.open(StorageOptions(uri=str(path),storage_id="mcap"),ConverterOptions("cdr","cdr"))
                reader.set_filter(StorageFilter(topics=topics))
                reader.seek(t_ns-margin)
                while reader.has_next():
                    topic,data,stored = reader.read_next()
                    if stored>t_ns+margin:break
                    kind=topics.index(topic)
                    msg=deserialize_message(data,Imu if kind==2 else Image)
                    stamp=msg.header.stamp.sec*1_000_000_000+msg.header.stamp.nanosec
                    if kind==2:
                        if abs(stamp-t_ns)<=150_000_000:
                            a=msg.linear_acceleration;w=msg.angular_velocity
                            samples.append([stamp,a.x,a.y,a.z,w.x,w.y,w.z])
                    elif abs(stamp-t_ns)<=50_000_000:
                        candidates.setdefault(stamp,{})[kind]=msg.data.tobytes()
            possible=[stamp for stamp in candidates if len(candidates[stamp])==2]
            if not possible:
                index[str(target)]=dict(error="no stereo bracket")
                continue
            stamp=min(possible,key=lambda x: abs(x-t_ns))
            for side in (0,1):
                pix=np.frombuffer(candidates[stamp][side],np.uint8).reshape(480,640)
                ok,image=cv2.imencode(".png",pix,[cv2.IMWRITE_PNG_COMPRESSION,1])
                if not ok: raise ValueError("Could not encode image")
                archive.writestr(f"{stamp}_{side}.png",image.tobytes())
            index[str(target)]={"stamp":stamp,"imu":sorted(samples)}
        archive.writestr("frames.json",json.dumps(index))
        archive.writestr("windows.json",json.dumps(targets))


if __name__=="__main__":
    main()
