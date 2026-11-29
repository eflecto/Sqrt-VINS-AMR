"""Compare the two trackers at identical input timestamps and the two paced repeats."""
import json
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_text())
old = read(root.parent/'observations.json')
new = read(root/'observations.json')
assert [r['stamp'] for r in old] == [r['stamp'] for r in new]
old_timed = read(root/'baseline-paced60.json')
new_timed = read(root/'paced60.json')
assert [r['stamp'] for r in old_timed] == [r['stamp'] for r in new_timed]

def metrics(rows, repeat):
    active = [r for r in rows if r['state']!='STANDBY']
    tracked = [r for r in active if r['box']]
    duration = np.array([r['ms'] for r in active])
    latency = np.array([r['latency_ms'] for r in repeat if 'latency_ms' in r])
    return dict(frames=len(active),tracked=len(tracked),metric=sum('world' in r for r in active),
                waypoints=sum('knot' in r for r in active),coverage_percent=100*len(tracked)/len(active),
                first_track_s=tracked[0]['t'],last_track_s=tracked[-1]['t'],
                processing_mean_ms=duration.mean(),processing_p95_ms=np.percentile(duration,95),
                repeat_n=len(latency),latency_median_ms=np.median(latency),latency_p95_ms=np.percentile(latency,95),
                within_100ms=int(np.sum(latency<=100)))
comparison = dict(baseline=metrics(old,old_timed),updated=metrics(new,new_timed))
(root/'comparison.json').write_text(json.dumps(comparison,indent=2))
print(json.dumps(comparison,indent=2))
