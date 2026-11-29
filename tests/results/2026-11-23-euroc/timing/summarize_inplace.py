"""Check warmed real-view benchmarks against the original native FP32 outputs."""
import csv, json, zipfile
from io import BytesIO
import numpy as np
from pathlib import Path
from statistics import median
root=Path(__file__).resolve().parent
with (root/'inplace.csv').open() as f:rows=list(csv.DictReader(f))
report={}
for seq in ('V1_01_easy','V1_02_medium','V1_03_difficult'):
    r={}
    for mode in ['LLT32','QR64']:
        groups=[]
        for rep in [1,2]:
            sample=[v for v in rows if v['sequence']==seq and v['method']==mode and int(v['repeat'])==rep]
            assert len(sample)==24 and all(int(v['exact_components'])==45 for v in sample)
            groups.append(median(float(v['ns_per_call'])/1000 for v in sample))
        r[mode]={'repeats_median_us':groups,'us':median(groups)}
    r['ratio']=r['QR64']['us']/r['LLT32']['us'];report[seq]=r
assert len(rows)==288
with zipfile.ZipFile(root/'profiling.zip') as saved, zipfile.ZipFile(root.parent/'evidence.zip') as original:
    assert saved.testzip() is None and saved.read('inplace.csv')==(root/'inplace.csv').read_bytes()
    for seq in report:
        for mode in ('baseline','qr'):
            ref=np.loadtxt(BytesIO(original.read(f'runs/{seq}-{mode}/dx.txt')),dtype=np.float32)
            for rep in (1,2):
                raw=saved.read(f'inplace/{seq}.{mode}.{rep}/dx.bin')
                assert raw==ref.astype('<f4').tobytes()
(root/'inplace-summary.json').write_text(json.dumps(report,indent=2)+'\n')
for seq,r in report.items():print(seq,r['LLT32']['us'],r['QR64']['us'],r['ratio'])

