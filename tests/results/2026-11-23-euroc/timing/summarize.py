"""Paired wall-clock comparisons. Four blocks per sequence, each ordering twice."""
from pathlib import Path
import csv, json
from statistics import median
from collections import defaultdict
from io import StringIO
import zipfile

root=Path(__file__).resolve().parent
accuracy_file=root.parent/'results.json'
if not accuracy_file.exists():
    accuracy_file=root.parent/'bracketed/results.json'
accuracy=json.loads(accuracy_file.read_text())
with (root/'times.csv').open() as f: rows=list(csv.DictReader(f))
with (root/'frozen.csv').open() as f: micro=list(csv.DictReader(f))
def number(row,k):return float(row[k])
fields=['first_kernel_us','kernel_total_ms','first_pose_wall_s','replay_wall_s','process_wall_s','process_cpu_s']
seqs=['V1_01_easy','V1_02_medium','V1_03_difficult']
def bounds(v):return {'median':median(v),'min':min(v),'max':max(v)}
report={'sequences':{},'capture':{}}
all_pairs=[]
with zipfile.ZipFile(root/'profiling.zip') as profile:
    assert profile.testzip() is None
    for seq in seqs:
        rr=[r for r in rows if r['seq']==seq]
        assert len(rr)==8
        stats={'modes':{},'pair_percent':{},'micro_us':{}}
        for mode in ['baseline','qr']:
            batch=[r for r in rr if r['mode']==mode]
            assert len(batch)==4 and all(r['pose_hash_matches']=='True' for r in batch)
            assert all(int(r['frame_count'])==accuracy[seq][mode]['processed'] and
                       int(r['pose_count'])==accuracy[seq][mode]['poses'] and
                       int(r['solver_calls'])==accuracy[seq][mode]['step_calls'] for r in batch)
            assert sorted(int(r['order']) for r in batch)==[1,1,2,2]
            s={k:bounds([number(r,k) for r in batch]) for k in fields}
            s['kernel_calls']=sorted(set(int(r['solver_calls']) for r in batch))
            s['kernel_percent_replay']=median(number(r,'kernel_total_ms')/10/number(r,'replay_wall_s') for r in batch)
            s['kernel_percent_until_pose']=median(number(r,'kernel_total_ms')/10/number(r,'first_pose_wall_s') for r in batch)
            per_call=[]
            for r in batch:
                path=f"measurements/{seq}.{r['pair']}.{r['order']}.{mode}/steps.csv"
                v=[int(a['ns']) for a in csv.DictReader(StringIO(profile.read(path).decode()))]
                assert len(v)==int(r['solver_calls']) and abs(sum(v)/1e6-number(r,'kernel_total_ms'))<1e-9
                per_call.append(median(v)/1000)
            s['median_observed_call_us']=bounds(per_call)
            stats['modes'][mode]=s
        for metric in fields:
            diffs=[]
            for n in range(1,5):
                pairs={r['mode']:number(r,metric) for r in rr if int(r['pair'])==n}
                diffs.append(100*(pairs['qr']/pairs['baseline']-1))
            stats['pair_percent'][metric]={**bounds(diffs),'raw':diffs}
            if metric=='replay_wall_s':all_pairs.extend(diffs)
        for method in ['LLT32','QR64','LLT64']:
            g=[r for r in micro if r['sequence']==seq and r['method']==method]
            assert len(g)==24 and all(int(r['calls'])==32 for r in g)
            stats['micro_us'][method]={**bounds([number(r,'ns_per_call')/1000 for r in g]),
                                      'max_relative_to_saved':max(number(r,'relative_to_saved') for r in g),
                                      'exact_out_of_45':min(int(r['exact_components']) for r in g)}
        report['sequences'][seq]=stats
report['all_replay_pairs_pct']={**bounds(all_pairs),'positive':sum(d>0 for d in all_pairs),'total':len(all_pairs)}
report['capture']={'endpoint_temperature_c':bounds([number(r,k) for r in rows for k in ['temp_start_c','temp_end_c']]),
                   'endpoint_mhz':bounds([number(r,k) for r in rows for k in ['mhz_start','mhz_end']])}
(root/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
for seq,s in report['sequences'].items():
    print(seq,'frozen us',*[round(s['micro_us'][m]['median'],2) for m in ('LLT32','QR64','LLT64')])
    for mode,m in s['modes'].items():
        print(mode,'init/block/process',*[round(m[k]['median'],5) for k in ('first_pose_wall_s','kernel_total_ms','replay_wall_s')])
    for field in ('first_pose_wall_s','replay_wall_s'):
        print(field,'paired %',*[round(n,3) for n in s['pair_percent'][field]['raw']])
print(report['all_replay_pairs_pct'])

