"""Apply the measured IR time model to an existing D435i ROS 2 MCAP copy."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import heapq
import json
from pathlib import Path
import sqlite3
import struct

from rosbag2_py import ConverterOptions, SequentialReader, SequentialWriter, StorageOptions


def metadata_map(db3, offset_ms):
    conn = sqlite3.connect(db3.resolve().as_uri() + "?mode=ro", uri=True)
    transforms = []
    for sensor in ("Infrared_1", "Infrared_2"):
        result = {}
        table = conn.execute("select id from topics where name like ?", ("%/"+sensor+"/image/metadata",)).fetchone()[0]
        rows = conn.execute("select data from messages where topic_id=? order by id", (table,))
        for blob, in rows:
            fields = dict(k.split("=",1) for k in blob[8:].strip(b"\0").decode().split(";") if "=" in k)
            if fields["timestamp_domain"] != "System Time":
                raise ValueError("This clock model is for Windows IR System Time")
            old = int(Decimal(fields["timestamp"].replace(",","."))*1_000_000)
            new = int((Decimal(fields["Backend Timestamp"])+offset_ms)*1_000_000)
            if result and (old <= previous_old or new <= previous_new):
                raise ValueError("Repeated or decreasing camera timestamp")
            result[old] = new
            previous_old, previous_new = old, new
        transforms.append(result)
    conn.close()
    assert transforms[0] == transforms[1]
    return transforms[0]


def open_reader(path):
    reader = SequentialReader()
    reader.open(StorageOptions(uri=str(path),storage_id="mcap"),ConverterOptions("",""))
    return reader


def add_hash(hashes, topic, stamp, payload, is_image):
    h=hashes.setdefault(topic,hashlib.sha256())
    h.update(struct.pack("<Q",stamp))
    h.update(memoryview(payload)[12:] if is_image else payload)


def convert(raw_db, source, target, offset_ms):
    if target.exists():
        raise FileExistsError(target)
    changes=metadata_map(raw_db,offset_ms)
    largest_backward=max(old-new for old,new in changes.items())
    if largest_backward<0:
        raise ValueError("Unexpected time model")
    reader=open_reader(source)
    writer=SequentialWriter()
    writer.open(StorageOptions(uri=str(target),storage_id="mcap"),ConverterOptions("",""))
    for descriptor in reader.get_all_topics_and_types():
        writer.create_topic(descriptor)
    hashes,counts,queue={},Counter(),[]
    last_input=-1
    while reader.has_next():
        topic,data,stamp=reader.read_next()
        assert stamp>=last_input
        last_input=stamp
        is_image=topic.endswith("/image_rect_raw")
        if is_image:
            sec,nano=struct.unpack_from("<iI",data,4)
            assert data[:2]==b"\0\x01" and stamp == sec*10**9+nano
            corrected=changes[stamp]
            data=data[:4]+struct.pack("<iI",*divmod(corrected,10**9))+data[12:]
        else:
            corrected=stamp
        add_hash(hashes,topic,corrected,data,is_image)
        counts[topic]+=1
        heapq.heappush(queue,(corrected, sum(counts.values()), topic,data))
        while queue and queue[0][0]<=stamp-largest_backward:
            t,_,n,p=heapq.heappop(queue)
            writer.write(n,p,t)
    while queue:
        t,_,n,p=heapq.heappop(queue)
        writer.write(n,p,t)
    del writer,reader
    after=open_reader(target)
    check,counts_after={},Counter()
    previous=-1
    while after.has_next():
        topic,data,stamp=after.read_next()
        assert stamp>=previous
        previous=stamp
        is_image=topic.endswith("/image_rect_raw")
        if is_image:
            sec,nano=struct.unpack_from("<iI",data,4)
            assert stamp==sec*10**9+nano
        add_hash(check,topic,stamp,data,is_image)
        counts_after[topic]+=1
    assert counts_after==counts and all(check[k].digest()==v.digest() for k,v in hashes.items())
    assert all(n==len(changes) for k,n in counts.items() if k.endswith("/image_rect_raw"))
    return {"formula":"IR image stamp = Windows Backend Timestamp + empirical offset",
            "offset_ms":str(offset_ms),"source":str(source),"output":str(target),
            "max_correction_earlier_ms":largest_backward/1e6,"counts":dict(counts),
            "verified_reopen_order_headers_counts_and_per_topic_sha256":{k:v.hexdigest() for k,v in check.items()}}


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("sdk_db3",type=Path)
    args.add_argument("source_mcap",type=Path)
    args.add_argument("output_mcap",type=Path)
    args.add_argument("--backend-offset-ms",type=Decimal,required=True)
    opt=args.parse_args()
    print(json.dumps(convert(opt.sdk_db3,opt.source_mcap,opt.output_mcap,opt.backend_offset_ms),indent=2))
