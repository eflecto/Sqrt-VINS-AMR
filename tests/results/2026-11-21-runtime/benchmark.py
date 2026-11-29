"""Compare the same YOLO26n weights and identical RGB inputs on the Pi."""
import csv,json,sqlite3,struct,time,gc
from pathlib import Path
import cv2,numpy as np,ncnn,onnxruntime as ort

ROOT=Path(__file__).resolve().parent
BAG=Path("/home/sirius_robot/sirius_ws/recordings/msmpt-16418518/sequences-test/s2/out_0.db3")
cv2.setNumThreads(1)

def frames():
    with sqlite3.connect(f"{BAG.as_uri()}?mode=ro",uri=True) as db:
        rows=db.execute("select data from messages join topics on topics.id=messages.topic_id where topics.name='/camera_1/color/image_raw' order by messages.timestamp").fetchall()
    out=[]
    for index in range(0,len(rows),6):
        m=rows[index][0];length=struct.unpack_from("<I",m,12)[0]
        offset=(16+length+3)//4*4
        h,w,encoding_length=struct.unpack_from("<III",m,offset)
        offset=(offset+12+encoding_length+1+3)//4*4
        step,count=struct.unpack_from("<II",m,offset)
        image=np.frombuffer(m,np.uint8,count=count,offset=offset+8).reshape(h,step)[:,:w*3].reshape(h,w,3)
        tensor=np.ascontiguousarray(cv2.resize(image,(640,640)).transpose(2,0,1)[None],dtype=np.float32)/255
        out.append((index,tensor))
    return out

class Ort:
    def __init__(self,threads,dense=False):
        options=ort.SessionOptions()
        options.intra_op_num_threads=threads; options.inter_op_num_threads=1; options.log_severity_level=3
        self.net=ort.InferenceSession(str(ROOT/("dense.onnx" if dense else "hf-model.onnx")),sess_options=options,providers=["CPUExecutionProvider"])
    def run(self,x):
        return self.net.run(None,{"pixel_values":x})

class Ncnn:
    def __init__(self,threads,fp16):
        self.net=ncnn.Net()
        self.net.opt.num_threads=threads
        self.net.opt.use_vulkan_compute=False
        self.net.opt.use_fp16_packed=fp16
        self.net.opt.use_fp16_storage=fp16
        self.net.opt.use_fp16_arithmetic=fp16
        self.net.opt.use_bf16_storage=False
        assert self.net.load_param(str(ROOT/"dense.ncnn.param"))==0
        assert self.net.load_model(str(ROOT/"dense.ncnn.bin"))==0
    def raw(self,x):
        with self.net.create_extractor() as ex:
            assert ex.input(self.net.input_names()[0],ncnn.Mat(x[0]).clone())==0
            outputs=[]
            for name in self.net.output_names():
                status,value=ex.extract(name)
                if status: raise RuntimeError((name,status))
                outputs.append(np.array(value,copy=True))
        outputs.sort(key=lambda a:-a.shape[0])
        if [a.shape for a in outputs]!=[(80,8400),(4,8400)]:
            raise RuntimeError([a.shape for a in outputs])
        return outputs
    def run(self,x):
        logits,xyxy=self.raw(x)
        indexes=np.argsort(-logits.max(axis=0),kind="stable")[:300]
        logits=logits[:,indexes].T[None]
        xyxy=xyxy[:,indexes].T
        wh=xyxy[:,2:]-xyxy[:,:2]
        xywh=np.concatenate((xyxy[:,:2]+wh/2,wh),axis=1)/640
        return logits,xywh[None]

def people(outputs):
    logits,boxes=outputs
    scores=1/(1+np.exp(-np.clip(logits[0,:,0],-45,45)))
    ids=np.flatnonzero((scores>=.5)&(logits[0].argmax(axis=1)==0))
    return [(boxes[0,i].astype(float).tolist(),float(scores[i])) for i in ids]

def iou(a,b):
    a=np.array(a);b=np.array(b)
    low=np.maximum(a[:2]-a[2:]/2,b[:2]-b[2:]/2)
    high=np.minimum(a[:2]+a[2:]/2,b[:2]+b[2:]/2)
    area=np.maximum(high-low,0).prod()
    return float(area/(a[2:].prod()+b[2:].prod()-area))

def main():
    inputs=frames();summaries=[];predictions={}
    reference=Ort(2)
    reference_people=[people(reference.run(x)) for _,x in inputs]
    del reference;gc.collect()
    variants=[("ort",t,False) for t in (1,2,3,4)]
    variants += [("ncnn",t,h) for h in (False,True) for t in (2,4)]
    rows=[]
    for backend,threads,half in variants:
        name=f"{backend}-t{threads}-"+("fp16" if half else "fp32")
        detector=Ort(threads) if backend=="ort" else Ncnn(threads,half)
        for _ in range(3): detector.run(inputs[0][1])
        predictions[name]=[]
        for rep in range(2):
            for k,(index,x) in enumerate(inputs):
                start=time.perf_counter(); outputs=detector.run(x);elapsed=(time.perf_counter()-start)*1000
                detections=people(outputs)
                rows.append({"variant":name,"rep":rep,"frame":index,"ms":elapsed,"people":len(detections),
                "temperature":int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())/1000})
                if rep==0: predictions[name].append({"frame":index,"people":detections})
        latency=[r["ms"] for r in rows if r["variant"]==name]
        matches=[];count_mismatches=[]
        for k,(ref,pred) in enumerate(zip(reference_people,predictions[name])):
            people_pred=pred["people"]
            if len(ref)!=len(people_pred):count_mismatches.append(inputs[k][0])
            for box,score in ref:
                matches.append(max((iou(box,b) for b,s in people_pred),default=0))
        summary={"variant":name,"median_ms":float(np.median(latency)),"p95_ms":float(np.percentile(latency,95)),
                 "samples":len(latency),"count_mismatch_frames":count_mismatches,
                 "min_matched_iou":min(matches,default=None),
                 "median_matched_iou":float(np.median(matches)) if matches else None,
                 "peak_temperature":max(r["temperature"] for r in rows if r["variant"]==name)}
        summaries.append(summary)
        print(json.dumps(summary),flush=True)
        (ROOT/"runtime-summary.json").write_text(json.dumps(summaries,indent=2))
        (ROOT/"runtime-predictions.json").write_text(json.dumps(predictions))
        with (ROOT/"runtime-times.csv").open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader();writer.writerows(rows)
        del detector;gc.collect()
    (ROOT/"BENCHMARK_COMPLETE").write_text("OK\n")
if __name__=="__main__":main()

