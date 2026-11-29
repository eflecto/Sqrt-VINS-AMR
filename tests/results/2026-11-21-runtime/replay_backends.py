"""Isolated backend substitution; imports the unchanged production tracker."""
import csv, gc, hashlib, json, os, sys, threading, time
from pathlib import Path
import numpy as np
import benchmark as bench
import sirius_perception.tracker as tracker

ROOT = Path(__file__).resolve().parent
WS = ROOT.parent.parent
SOURCE = WS / "benchmarks/autolock_ws/msmpt_autolock_replay.py"
ORIGINAL_SESSION = tracker.ort.InferenceSession
RESULTS = ROOT / "replay"
RESULTS.mkdir(exist_ok=True)

def main():
    source = SOURCE.read_text()
    source_full = source.replace("colors = images(db, '/camera_1/color/image_raw')[:35]", "colors = images(db, '/camera_1/color/image_raw')")
    assert source_full != source
    summaries=[]
    stop = threading.Event()
    def thermal():
        with (RESULTS/'thermal.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['unix','temperature_c','frequency_khz','throttled'])
            while not stop.is_set():
                w.writerow([time.time(),int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000,
                    Path('/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq').read_text().strip(),
                    Path('/sys/devices/platform/soc/soc:firmware/get_throttled').read_text().strip()])
                f.flush();stop.wait(.2)
    monitor=threading.Thread(target=thermal,daemon=True);monitor.start()
    try:
        for backend,threads in [('ort',2),('ort',3),('ncnn',2),('arm',None)]:
            def session(model,sess_options=None,providers=None):
                if backend=='ort':
                    sess_options.intra_op_num_threads=threads
                    return ORIGINAL_SESSION(model,sess_options=sess_options,providers=providers)
                class Adapter:
                    def __init__(self):
                        if backend=='arm':
                            from arm_candidate import Arm
                            self.net=Arm()
                        else: self.net=bench.Ncnn(threads,True)
                    def run(self,names,inputs): return self.net.run(inputs['pixel_values'])
                    def __del__(self):
                        if hasattr(self,'net') and hasattr(self.net,'close'): self.net.close()
                return Adapter()
            tracker.ort.InferenceSession=session
            for full in (False,True):
                for rep in range(2):
                    name=f'{backend}-t{threads}-'+('full' if full else 'short')+f'-{rep+1}'
                    output=RESULTS/(name+'.csv')
                    sys.argv=[str(SOURCE),str(bench.BAG),str(ROOT/'hf-model.onnx'),str(output)]
                    namespace={'__name__':'isolated_replay','__file__':str(SOURCE)}
                    exec(compile(source_full if full else source,str(SOURCE),'exec'),namespace)
                    with (RESULTS/(name+'.log')).open('w') as log:
                        old=sys.stdout;sys.stdout=log
                        try: namespace['main']()
                        finally: sys.stdout=old
                    rows=list(csv.DictReader(output.open()))
                    assert len(rows)==(183 if full else 35)
                    active=[r for r in rows if r['state']=='TRACKING']
                    elapsed=sum(float(r['processing_ms']) for r in active)/1000
                    transitions=[]
                    for row in rows:
                        if not transitions or transitions[-1][1]!=row['state']:
                            transitions.append([int(row['frame']),row['state']])
                    summary={'name':name,'frames':len(rows),'processing_s':sum(float(r['processing_ms']) for r in rows)/1000,
                        'tracking_frames':len(active),'tracking_s':elapsed,'tracking_fps':len(active)/elapsed,
                        'transitions':transitions,'peak_temperature':max(float(r['temperature_c']) for r in rows),
                        'median_ms':{s:float(np.median([float(r['processing_ms']) for r in rows if r['source']==s])) for s in ('YOLO','KCF')}}
                    summaries.append(summary);print(json.dumps(summary),flush=True)
                    (RESULTS/'summary.json').write_text(json.dumps(summaries,indent=2))
                    del namespace;gc.collect()
    finally:
        tracker.ort.InferenceSession=ORIGINAL_SESSION;stop.set();monitor.join()
    (RESULTS/'metadata.json').write_text(json.dumps({'tracker':str(tracker.__file__),
        'tracker_sha256':hashlib.sha256(Path(tracker.__file__).read_bytes()).hexdigest(),
        'model_sha256':hashlib.sha256((ROOT/'hf-model.onnx').read_bytes()).hexdigest(),
        'governor':Path('/sys/devices/system/cpu/cpufreq/policy0/scaling_governor').read_text().strip(),
        'environment':{k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS')}},indent=2))
    (RESULTS/'COMPLETE').write_text('OK\n')

if __name__=='__main__':main()
