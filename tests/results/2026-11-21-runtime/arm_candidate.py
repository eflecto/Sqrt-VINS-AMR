"""Arm's standard checkpoint/head: a separate candidate, not an equivalent export."""
import csv,json,sys,time
from pathlib import Path
import numpy as np
import benchmark as b

sys.path.insert(0,str(b.ROOT/'arm-python'))
from arm_yolo26n import Yolo26Detector,DetectorConfig

class Arm:
    def __init__(self):
        self.detector=Yolo26Detector(runtime=b.ROOT/'arm-runtime/lib/libarm-yolo26n.so.0.1.0',
            model=b.ROOT/'arm-model',config=DetectorConfig(confidence=.25,iou=.45,multi_label=False))
    def run(self,x):
        start=time.perf_counter()
        raw=self.detector._session.execute(x)
        self.inference_ms=(time.perf_counter()-start)*1000
        # Keep exactly the same stretched RGB input as ORT, with Arm's own NMS.
        detections=self.detector._postprocess(raw,(640,640))
        logits=np.full((1,len(detections),80),-45,dtype=np.float32)
        boxes=np.empty((1,len(detections),4),np.float32)
        for i,d in enumerate(detections):
            p=np.clip(d.confidence,1e-7,1-1e-7)
            logits[0,i,d.class_id]=np.log(p/(1-p))
            x1,y1,x2,y2=d.box
            boxes[0,i]=np.array([(x1+x2)/2,(y1+y2)/2,x2-x1,y2-y1])/640
        return logits,boxes
    def close(self): self.detector.close()

def main():
    arm=Arm();inputs=b.frames()
    for _ in range(3):arm.run(inputs[0][1])
    rows=[];predictions=[]
    for rep in range(2):
        for index,x in inputs:
            start=time.perf_counter();outputs=arm.run(x);elapsed=(time.perf_counter()-start)*1000
            rows.append({'rep':rep,'frame':index,'total_ms':elapsed,'inference_ms':arm.inference_ms,
                'temperature_c':int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000})
            if rep==0:predictions.append({'frame':index,'people':b.people(outputs)})
    arm.close()
    reference=json.loads((b.ROOT/'runtime-predictions.json').read_text())['ort-t2-fp32']
    matches=[];mismatches=[]
    for ref,pred in zip(reference,predictions):
        if len(ref['people'])!=len(pred['people']):mismatches.append(ref['frame'])
        for box,score in ref['people']:
            matches.append(max((b.iou(box,c) for c,s in pred['people']),default=0))
    summary={'candidate':'arm-v0.1.0-standard-yolo26n-with-nms','samples':len(rows),
        'median_ms':float(np.median([r['total_ms'] for r in rows])),
        'p95_ms':float(np.percentile([r['total_ms'] for r in rows],95)),
        'median_inference_ms':float(np.median([r['inference_ms'] for r in rows])),
        'peak_temperature_c':max(r['temperature_c'] for r in rows),
        'count_mismatch_frames':mismatches,'min_matched_iou':min(matches),
        'median_matched_iou':float(np.median(matches))}
    with (b.ROOT/'arm-times.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (b.ROOT/'arm-summary.json').write_text(json.dumps(summary,indent=2))
    (b.ROOT/'arm-predictions.json').write_text(json.dumps(predictions))
    print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
