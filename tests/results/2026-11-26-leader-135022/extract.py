"""Extract every third complete stereo pair by camera header time from a closed bag."""
import csv
import json
import sys
from pathlib import Path
from collections import Counter
import rosbag2_py as bag
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import CameraInfo
import numpy as np

source=Path(sys.argv[1]).resolve()
reader=bag.SequentialReader()
reader.open(bag.StorageOptions(uri=str(source),storage_id='mcap'),bag.ConverterOptions('cdr','cdr'))
prefix='/camera/camera/'
names=[prefix+f'infra{i}/image_rect_raw' for i in (1,2)]
infos=[prefix+f'infra{i}/camera_info' for i in (1,2)]
reader.set_filter(bag.StorageFilter(topics=names+infos))
sys.path.insert(0,str(Path.home()/'sqrtvins_ws/recordings/2026-11-23/field-static-4s-last/video-inputs'))
from export_field import header,left_image
pending={}
cal={}
counts=Counter()
complete=0
stride=3
with open('pairs.raw','wb') as raw,open('time.csv','w',newline='') as tf:
    writer=csv.writer(tf)
    while reader.has_next():
        name,data,_=reader.read_next()
        if name in infos:
            if name not in cal:
                msg=deserialize_message(data,CameraInfo)
                cal[name]=list(msg.p)
            continue
        stamp,buf,off=header(data)
        counts[name]+=1
        pair=pending.setdefault(stamp,{})
        pair[name]=left_image(buf,off)
        if len(pair)==2:
            if complete%stride==0:
                writer.writerow((stamp,raw.tell()//614400))
                for n in names:
                    assert pair[n].shape==(480,640)
                    raw.write(pair[n].tobytes())
            complete+=1
            del pending[stamp]
Path('extract.json').write_text(json.dumps(dict(bag=str(source),complete=complete,unpaired=len(pending),raw_counts=counts,calibration=cal,stride=stride),indent=2))
print(complete,len(pending),cal,flush=True)
