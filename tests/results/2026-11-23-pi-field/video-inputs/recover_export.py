"""Join a verified unindexed MJPEG prefix to an overlapping fresh export of the bag tail."""
import csv
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

import cv2
import numpy as np
import yaml

from export_field import still_summary, stream_type


def jpeg_packets(path):
    # OpenCV writes a RIFF AVI with a LIST/movi followed by 00dc, length, JPEG, pad.
    with path.open("rb") as f:
        header=f.read(65536)
        off=header.find(b"movi00dc")
        if not header.startswith(b"RIFF") or off<0:
            raise ValueError(f"Unsupported AVI header in {path}")
        f.seek(off+4)
        while True:
            entry=f.read(8)
            if len(entry)<8:
                return
            tag,n=struct.unpack("<4sI",entry)
            if tag != b"00dc" or not 4<=n<=3_000_000:
                return
            image=f.read(n)
            if not image.startswith(b"\xff\xd8") or not image.endswith(b"\xff\xd9"):
                return
            yield image
            if n&1:
                f.read(1)


def valid_rows(path):
    with path.open(newline="") as f:
        reader=csv.DictReader(f)
        for i,row in enumerate(reader):
            if any(value is None or value=="" for value in row.values()):
                return  # interruption can leave a partial final row
            if int(row["frame_index"])!=i:
                raise ValueError(f"Unexpected index at {path}:{i}")
            yield row


def merge_stream(kind, before, tail, out, expected):
    first=next(valid_rows(tail/(kind+".csv")))
    key=lambda row:(row["stamp_ns"],row["log_time_ns"])
    old=iter(valid_rows(before/(kind+".csv")))
    leading=0
    t0=None; tlast=None; gaps=[]; early=[]
    def record(w,row,idx):
        nonlocal t0,tlast
        stamp=int(row["stamp_ns"])
        if t0 is None:
            t0=stamp
        if kind=="left" and tlast is not None:
            if stamp<tlast: raise ValueError("Image timestamps regressed")
            gaps.append(stamp-tlast)
        tlast=stamp
        if kind=="imu" and stamp-t0<=4_100_000_000:
            early.append((stamp,*[float(row[k]) for k in ["wx","wy","wz","ax","ay","az"]]))
        w.writerow(dict(row,frame_index=idx))
    with (out/(kind+".csv")).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(first)); w.writeheader()
        for row in old:
            if key(row)==key(first): break
            record(w,row,leading);leading+=1
        else: raise ValueError(f"No common {kind} boundary")
        match=row; overlap=0; count=leading
        for row in valid_rows(tail/(kind+".csv")):
            if match is not None:
                if any(row[k]!=match[k] for k in first if k!="frame_index"):
                    raise ValueError(f"Mismatch in {kind} overlap {overlap}")
                overlap+=1
                match=next(old,None)
            record(w,row,count);count+=1
        if overlap<3 or match is not None or count!=expected:
            raise ValueError(f"Incomplete {kind}: count={count}/{expected}, overlap={overlap}")
    return leading,overlap,count,t0,tlast,gaps,early


def restore(bag,before,output):
    meta=yaml.safe_load((bag/"metadata.yaml").read_text())["rosbag2_bagfile_information"]
    files=meta["relative_file_paths"]
    info={x["path"]: x for x in meta["files"]}
    if (before/"source.path").read_text().strip()!=str(bag.resolve()):
        raise ValueError("Prefix and bag paths differ")
    last=next(reversed(list(valid_rows(before/"left.csv"))))
    cutoff=int(last["log_time_ns"])-12_000_000_000
    candidates=[i for i,f in enumerate(files) if info[f]["starting_time"]["nanoseconds_since_epoch"]<=cutoff]
    part=max(candidates)
    if part<1:
        raise ValueError("Insufficient prefix to skip any whole MCAP")
    expected={stream_type(x["topic_metadata"]["name"]):x["message_count"] for x in meta["topics_with_message_count"]
              if stream_type(x["topic_metadata"]["name"]) and x["message_count"]>0}
    with tempfile.TemporaryDirectory(prefix=".recover-",dir=output) as tmp:
        work=Path(tmp)
        tail=work/"tail"
        subprocess.run([sys.executable,str(Path(__file__).with_name("export_field.py")),str(bag),str(tail),"--first-part",str(part)],check=True)
        result=json.loads((tail/"summary.json").read_text())
        if set(expected)!=set(result["counts"]): raise ValueError("Missing tail topics")
        cut={}; overlaps={}; early=[]; gaps=[]
        for kind,count in expected.items():
            leading,overlap,num,start,end,delta,imu=merge_stream(kind,before,tail,work,count)
            cut[kind]=leading;overlaps[kind]=overlap
            result["counts"][kind]=num;result["first_stamp_ns"][kind]=start;result["last_stamp_ns"][kind]=end
            if kind=="left": gaps=delta
            if kind=="imu": early=imu
        native=iter(jpeg_packets(before/"left.avi"))
        suffix=iter(jpeg_packets(tail/"left.avi"))
        left_times=valid_rows(work/"left.csv")
        samples=[]; emitted=0
        ffmpeg=shutil.which("ffmpeg") or os.environ.get("FFMPEG")
        if not ffmpeg: raise FileNotFoundError("ffmpeg")
        args=[ffmpeg,"-v","error","-f","image2pipe","-framerate","30","-c:v","mjpeg","-i","pipe:0","-c:v","copy","-f","avi",str(work/"left.avi")]
        proc=subprocess.Popen(args,stdin=subprocess.PIPE)
        try:
            for i in range(cut["left"]):
                packet=next(native);stamp=int(next(left_times)["stamp_ns"])
                proc.stdin.write(packet);emitted+=1
                if stamp-result["first_stamp_ns"]["left"]<=4_000_000_000 and (not samples or stamp-samples[-1][0]>=240_000_000):
                    im=cv2.imdecode(np.frombuffer(packet,np.uint8),cv2.IMREAD_GRAYSCALE)
                    samples.append((stamp,cv2.pyrDown(im)))
            matched=0; exact=0; differences=[]
            for packet in suffix:
                if matched<min(overlaps["left"],12):
                    earlier=next(native)
                    if earlier==packet:
                        exact+=1; differences.append(0.0)
                    else:
                        before_image=cv2.imdecode(np.frombuffer(earlier,np.uint8),0)
                        after_image=cv2.imdecode(np.frombuffer(packet,np.uint8),0)
                        if before_image is None or after_image is None or before_image.shape!=after_image.shape:
                            raise ValueError("Invalid paired JPEG dimensions")
                        error=cv2.absdiff(before_image,after_image)
                        differences.append(float(error.mean()))
                        if error.mean()>3 or np.percentile(error,99)>20:
                            raise ValueError(f"JPEG pixels disagree at overlap: mean={error.mean():.3f}")
                    matched+=1
                proc.stdin.write(packet);emitted+=1
            proc.stdin.close()
            if proc.wait()!=0 or emitted!=expected["left"] or matched<3:
                raise ValueError(f"Remux count={emitted}, agreed JPEGs={matched}")
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait()
            left_times.close(); native.close(); suffix.close()
        video=cv2.VideoCapture(str(work/"left.avi"))
        try:
            if round(video.get(cv2.CAP_PROP_FRAME_COUNT))!=expected["left"]: raise ValueError("Invalid remux frame index")
            for i in [0,cut["left"]-1,cut["left"],emitted-1]:
                if not video.set(cv2.CAP_PROP_POS_FRAMES,i) or not video.read()[0]:
                    raise ValueError(f"Undecodable frame {i}")
        finally: video.release()
        result.update(source_files=[Path(x).name for x in files],left_stamp_duplicate_count=gaps.count(0),
                      left_max_gap_s=max(gaps)*1e-9,left_median_frame_interval_s=float(np.median(gaps))*1e-9,
                      first_four_seconds=still_summary(early,samples),
                      recovery={"first_new_mcap_index":part,"prefix_rows":cut,"compared_rows":overlaps,
                                "matched_jpeg_packets":matched,"byte_identical_overlap":exact,"max_overlap_mean_abs_pixel_error":max(differences)})
        (work/"summary.json").write_text(json.dumps(result,indent=2))
        for name in ["left.avi",*[k+".csv" for k in expected],"summary.json"]:
            (work/name).replace(output/name)
        print("Recovered",emitted,"frames; preserved",cut["left"],"JPEG packets",flush=True)


if __name__=="__main__":
    restore(*map(Path,sys.argv[1:]))
