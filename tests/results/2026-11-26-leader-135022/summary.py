"""Summarize a timestamp-paced field replay without treating detector output as ground truth."""
import json
from collections import Counter
from itertools import groupby
from pathlib import Path

import numpy as np

rows=json.loads(Path('observations.json').read_text())
states=Counter(r['state'] for r in rows)
t=np.array([r['t'] for r in rows])
period=np.median(np.diff(t))
active=[r for r in rows if r['state']!='STANDBY']
ms=np.array([r['ms'] for r in active])
tracks=[r for r in rows if r['box']]
locations=[r for r in rows if 'world' in r]
segments=[]
for locked,group in groupby(rows,key=lambda r:bool(r['box'])):
    group=list(group)
    if locked:
        segments.append([group[0]['t'],group[-1]['t'],len(group)])
summary=dict(frames=len(rows),states=dict(states),first_s=t[0],last_s=t[-1],period_ms=1000*period,
             detection_frames_with_people=sum(bool(r['det']) for r in rows),tracked=len(tracks),
             first_lock_s=tracks[0]['t'] if tracks else None,last_lock_s=tracks[-1]['t'] if tracks else None,
             track_intervals=segments,metric_samples=len(locations),waypoints=sum('knot' in r for r in rows),
             active_frames=len(active),coverage_while_enabled=len(tracks)/len(active),
             coverage_of_recording=len(tracks)/len(rows),processing_mean_ms=ms.mean(),processing_p95_ms=np.percentile(ms,95),
             compute_within_100ms=int((ms<=100).sum()))
timed=active
if Path('paced60.json').exists():
    timed=json.loads(Path('paced60.json').read_text())
timed=[r for r in timed if 'latency_ms' in r]
if timed:
    latency=np.array([r['latency_ms'] for r in timed])
    summary['paced']=dict(frames=len(timed),first_s=timed[0]['t'],last_s=timed[-1]['t'],
                          latency_p50_ms=np.median(latency),latency_p95_ms=np.percentile(latency,95),
                          latency_max_ms=latency.max(),within_100ms=int((latency<=100).sum()))
Path('summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps({k:v for k,v in summary.items() if k!='track_intervals'},indent=2))
