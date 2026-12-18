"""Read only the unmodified ROS bag. Feature proxy is independent of √VINS internals."""
import argparse
import bisect
from collections import defaultdict
import json
from pathlib import Path
import struct
import cv2
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo,Image,Imu


def nanoseconds(s):
    return s.sec*1000000000+s.nanosec


def read_header(data):
    if len(data)<12 or data[0]!=0 or data[1] not in (0,1):raise ValueError("unexpected CDR representation")
    sec,nsec=struct.unpack_from("<iI" if data[1] else ">iI",data,4)
    if not 0<=nsec<1000000000:raise ValueError("invalid ROS stamp")
    return sec*1000000000+nsec


def summary(x,scale=1.):
    if not len(x):return None
    return dict(zip(("min","p05","p50","p95","p99","max"),[float(t)*scale for t in np.quantile(x,[0,.05,.5,.95,.99,1])]))


def nearest(sorted_values,t):
    i=bisect.bisect_left(sorted_values,t)
    return min(sorted_values[max(i-1,0):i+1],key=lambda v:abs(v-t))


def video_proxy(pairs,fx,baseline):
    orb=cv2.ORB_create(nfeatures=420,fastThreshold=14,edgeThreshold=20)
    match=cv2.BFMatcher(cv2.NORM_HAMMING,crossCheck=True)
    feature_count=[];cell_count=[];nmatch=[];depth=[];disparity=[];tracks=[];past=None;stamp_past=None
    for stamp,l,r in pairs:
        kl,dl=orb.detectAndCompute(l,None);kr,dr=orb.detectAndCompute(r,None)
        feature_count.append(len(kl))
        cell_count.append(len({(int(k.pt[0]/80),int(k.pt[1]/80)) for k in kl}))
        found=[]
        if dl is not None and dr is not None:
            for m in match.match(dl,dr):
                left,right=kl[m.queryIdx].pt,kr[m.trainIdx].pt
                d=left[0]-right[0]
                if m.distance<54 and abs(left[1]-right[1])<=1.5 and 1.5<d<145:
                    found.append(d);depth.append(fx*baseline/d)
        nmatch.append(len(found));disparity.extend(found)
        if past is not None and 0.<(stamp-stamp_past)/1e9<.45:
            seeds=cv2.goodFeaturesToTrack(past,240,.015,6.)
            if seeds is not None:
                new,status,_=cv2.calcOpticalFlowPyrLK(past,l,seeds,None)
                if new is not None and status is not None:
                    v=np.linalg.norm(new-seeds,axis=-1).reshape(-1)
                    tracks.extend(v[status.reshape(-1)>0].tolist())
        past=l;stamp_past=stamp
    return dict(independent_not_native_sqrtvins=True,sampled_stereo_pairs=len(pairs),
       orb_left_features=summary(feature_count),occupied_80px_tiles_of_48=summary(cell_count),
       screened_stereo_matches_per_pair=summary(nmatch),screened_disparity_px=summary(disparity),
       nominal_rectified_depth_m=summary(depth),sample_to_sample_lk_flow_px=summary(tracks))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bag",type=Path);ap.add_argument("out",type=Path);a=ap.parse_args()
    reader=rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(a.bag),storage_id="mcap"),rosbag2_py.ConverterOptions("cdr","cdr"))
    target="/sirius_gz/sensors/"
    left=target+"nav_left/image";right=target+"nav_right/image";imu=target+"imu";filt="/sirius_gz/nav/imu_filtered"
    clock=[];seen=defaultdict(list);arrival=defaultdict(list);cal={};measure={imu:{},filt:{}};imgs={left:{},right:{}}
    while reader.has_next():
        k,data,recv=reader.read_next()
        if k=="/clock":
            clock.append(nanoseconds(deserialize_message(data,Clock).clock));continue
        s=read_header(data)
        seen[k].append(s)
        arrival[k].append(recv-s)
        if k.endswith("camera_info") and k not in cal:
            inf=deserialize_message(data,CameraInfo)
            cal[k]=dict(width=inf.width,height=inf.height,k=list(inf.k),d=list(inf.d),p=list(inf.p),frame=inf.header.frame_id)
        if k in measure:
            msg=deserialize_message(data,Imu)
            gyro=msg.angular_velocity;acc=msg.linear_acceleration
            measure[k][s]=(gyro.x,gyro.y,gyro.z,acc.x,acc.y,acc.z)
        if k in imgs:
            key=s//300000000
            if key not in imgs[k]:
                msg=deserialize_message(data,Image)
                if msg.encoding not in ("mono8","8UC1"):raise ValueError("expected raw mono8 stereo")
                arr=np.frombuffer(bytes(msg.data),dtype=np.uint8).reshape(msg.height,msg.step)[:,:msg.width].copy()
                imgs[k][key]=(s,arr)
    L=sorted(seen[left]);R=sorted(seen[right]);I=sorted(seen[imu]);F=sorted(seen[filt])
    if min(len(L),len(R),len(I),len(F),len(clock))<20:raise ValueError("missing raw bag streams")
    rj=0; li=0;skews=[]
    while li<len(L) and rj<len(R):
        delta=R[rj]-L[li]
        if abs(delta)<=15000000:skews.append(delta);li+=1;rj+=1
        elif delta<0:rj+=1
        else:li+=1
    rawmeasure=measure[imu]
    quiet=np.array([v for t,v in rawmeasure.items() if .7e9<=t<=4.7e9])
    if quiet.shape[0]<500:raise ValueError("stationary window not recorded")
    slots=sorted(set(imgs[left])&set(imgs[right]))
    pairs=[(imgs[left][k][0],imgs[left][k][1],imgs[right][k][1]) for k in slots
           if abs(imgs[left][k][0]-imgs[right][k][0])<=2000000]
    intr=cal[target+"nav_left/camera_info"]
    common=set(rawmeasure)&set(measure[filt])
    result={"source":"exact recorded sim messages, only written samples; not hardware-calibration data",
      "clock":{"count":len(clock),"first_s":clock[0]/1e9,"last_s":clock[-1]/1e9,
               "backwards":sum(x>y for x,y in zip(clock,clock[1:]))},
      "topic_stats":{k:{"count":len(ts),"duplicate_stamps":sum(y==x for x,y in zip(ts,ts[1:])),
        "backwards_stamps":sum(y<x for x,y in zip(ts,ts[1:])),
        "first_s":ts[0]/1e9,"last_s":ts[-1]/1e9,
        "mean_rate_hz":(len(ts)-1)*1e9/(max(ts)-min(ts)) if max(ts)>min(ts) else 0,
        "spacing_ms":summary(np.diff(ts),1e-6),"record_clock_minus_header_ms":summary(arrival[k],1e-6)}
        for k,ts in seen.items()},
      "camera_info":cal,"one_to_one_stereo_pairs_within_15ms":len(skews),
      "unpaired_left_within_15ms":len(L)-len(skews),"unpaired_right_within_15ms":len(R)-len(skews),
      "right_minus_left_ms":summary(skews,1e-6),"abs_stereo_skew_ms":summary(np.abs(skews),1e-6),
      "pairs_over_2ms":sum(abs(s)>2000000 for s in skews),
      "left_to_nearest_raw_imu_abs_ms":summary([abs(nearest(I,t)-t) for t in L],1e-6),
      "quiet_imu_0p7_to_4p7s":{"n":len(quiet),"gyro_mean_rad_s":quiet.mean(axis=0)[:3].tolist(),
        "gyro_std_rad_s":quiet.std(axis=0,ddof=1)[:3].tolist(),"accel_mean_m_s2":quiet.mean(axis=0)[3:].tolist(),
        "accel_std_m_s2":quiet.std(axis=0,ddof=1)[3:].tolist()},
      "raw_vs_filtered_exact_same_header_and_six_components":sum(rawmeasure[t]==measure[filt][t] for t in common),
      "raw_vs_filtered_matching_headers":len(common),
      "image_proxy_all":video_proxy(pairs,intr["k"][0],.095),
      "image_proxy_final_40s":video_proxy([a for a in pairs if a[0]>=L[-1]-40000000000],intr["k"][0],.095)}
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print("Stored audit",a.out,"raw stereo pairs",len(skews),"p95 absolute skew ms",result["abs_stereo_skew_ms"]["p95"])

if __name__=="__main__":main()
