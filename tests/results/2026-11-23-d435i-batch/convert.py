"""Convert a D435i SDK SQLite capture with two rectified Y8 streams to ROS 2 VIO inputs."""
from bisect import bisect_left
from collections import Counter
from decimal import Decimal
import heapq
import json
from pathlib import Path
import sqlite3
import sys

import rosbag2_py as bag
from rclpy.serialization import deserialize_message, serialize_message
from sensor_msgs.msg import Image, Imu

path = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2])
db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
topic_ids = dict(db.execute("select name,id from topics"))
base = "/camera/camera/"
names = [base + "infra1/image_rect_raw", base + "infra2/image_rect_raw", base + "imu"]
counts = Counter()
def records(stream):
    prefix = next(name.rsplit("/", 1)[0] for name in topic_ids if ("/"+stream+"/") in name and name.endswith("/metadata"))
    data_id = topic_ids[prefix+"/data"]
    sql = "SELECT timestamp,data FROM messages WHERE topic_id=? ORDER BY id"
    stamps = {}
    for storage_stamp, payload in db.execute(sql,(topic_ids[prefix+"/metadata"],)):
        fields = dict(item.split("=",1) for item in payload[8:].strip(b"\0").decode().split(";") if "=" in item)
        if fields["timestamp_domain"] in {"System Time", "Global Time"}:
            if stream.startswith("Infrared"):
                if fields["timestamp_domain"] != "System Time":
                    raise ValueError("unsupported infrared clock domain")
                ns = int((Decimal(fields["Backend Timestamp"])+Decimal(sys.argv[3]))*1000000)
            else:
                ns = int(Decimal(fields["timestamp"].replace(",","."))*1000000)
            stamps[storage_stamp] = (int(fields["Frame number"]),ns)
    prior = -1
    for storage_stamp,payload in db.execute(sql,(data_id,)):
        if storage_stamp in stamps:
            counter,stamp = stamps[storage_stamp]
            if stamp<=prior: 
                counts[stream+"_nonincreasing"]+=1
                continue
            prior=stamp
            yield counter,stamp,payload
def header(message,stamp,frame):
    message.header.stamp.sec,message.header.stamp.nanosec = divmod(stamp,10**9)
    message.header.frame_id=frame
def stereo():
    left=records('Infrared_1'); right=records('Infrared_2')
    a=next(left,None); b=next(right,None)
    while a is not None and b is not None:
        if a[0]<b[0]: a=next(left,None); continue
        if b[0]<a[0]: b=next(right,None); continue
        if a[1]!=b[1]: raise ValueError("Stereo capture timestamps differ")
        for i,(_,stamp,raw) in enumerate((a,b)):
            image=deserialize_message(raw,Image)
            if (image.encoding.lower(),image.width,image.height,image.step) not in [('8uc1',640,480,640),('mono8',640,480,640)]:
                raise ValueError("Unexpected image profile")
            image.encoding="mono8"
            header(image,stamp,"camera_infra%d_optical_frame"%(i+1))
            yield stamp,names[i],serialize_message(image)
        a=next(left,None); b=next(right,None)
def combined_imu():
    accelerations=[]
    for _,stamp,raw in records("Accel_0"):
        a=deserialize_message(raw,Imu).linear_acceleration
        accelerations.append((stamp,(a.x,a.y,a.z)))
    stamps=[s for s,_ in accelerations]
    for _,s,raw in records("Gyro_0"):
        j=bisect_left(stamps,s)
        if j==len(stamps) or j==0: continue
        s0,a0=accelerations[j-1]; s1,a1=accelerations[j]
        if s1-s0>50_000_000:
            counts["gyro_without_nearby_accel"]+=1
            continue
        frac=(s-s0)/(s1-s0)
        m=deserialize_message(raw,Imu)
        m.linear_acceleration.x,m.linear_acceleration.y,m.linear_acceleration.z = (x+(y-x)*frac for x,y in zip(a0,a1))
        m.orientation_covariance[0]=-1.
        header(m,s,"camera_imu_optical_frame")
        yield s,names[2],serialize_message(m)
writer=bag.SequentialWriter()
writer.open(bag.StorageOptions(uri=str(output),storage_id="mcap"),bag.ConverterOptions("cdr","cdr"))
for i,name in enumerate(names):
    writer.create_topic(bag.TopicMetadata(id=0,name=name,type="sensor_msgs/msg/"+("Imu" if i==2 else "Image"),serialization_format="cdr"))
for stamp,topic,data in heapq.merge(stereo(),combined_imu(),key=lambda row:row[0]):
    writer.write(topic,data,stamp)
    counts[topic]+=1
del writer
db.close()
if not all(counts[n] for n in names): raise ValueError("missing VIO stream")
(Path(sys.argv[2]).parent / "conversion.json").write_text(json.dumps(counts,indent=2))
print(json.dumps(counts,indent=2))
