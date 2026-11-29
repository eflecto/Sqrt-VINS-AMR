"""Independent ATE check using a proper 2D Procrustes rotation, without importing evaluate.py.

Usage: python verify_archive.py evidence.zip reference.zip
The reference ZIP holds V1_*/mav0/state_groundtruth_estimate0/data.csv.
"""
import csv, hashlib, io, json, sys, zipfile
import numpy as np

def points(blob):
    rows=csv.reader(io.StringIO(blob.decode()))
    next(rows)
    return {int(v[0]):list(map(float,v[1:4])) for v in rows}

with zipfile.ZipFile(sys.argv[1]) as results, zipfile.ZipFile(sys.argv[2]) as reference:
    assert results.testzip() is None and reference.testzip() is None
    scores=json.loads(results.read('results.json'))
    for seq,score in scores.items():
        blob=reference.read(f'{seq}/mav0/state_groundtruth_estimate0/data.csv')
        expected=results.read(f'datasets/{seq}/reference-sha256.txt').split()[0].decode()
        assert hashlib.sha256(blob).hexdigest()==expected
        truth=points(blob)
        modes=['baseline','qr']
        raw=[points(results.read(f'runs/{seq}-{m}/poses.csv')) for m in modes]
        gt=np.array(sorted(truth))
        common=sorted(set(raw[0]).intersection(raw[1]))
        t=[]; ref=[]
        for k in common:
            ix=gt.searchsorted(k)
            if ix<len(gt) and gt[ix]==k:xyz=truth[k]
            elif 0<ix<len(gt) and gt[ix]-gt[ix-1]<=20_000_000:
                left,right=gt[ix-1],gt[ix]
                xyz=(np.array(truth[left])*(right-k)+np.array(truth[right])*(k-left))/(right-left)
            else:continue
            ref.append(xyz);t.append(k)
        assert len(t)==score['common_with_reference']
        y=np.asarray(ref);y-=y.mean(axis=0)
        for mode,p in zip(modes,raw):
            x=np.asarray([p[k] for k in t]);x-=x.mean(axis=0)
            u,_,vt=np.linalg.svd(x[:,:2].T@y[:,:2])
            corr=np.diag([1,np.linalg.det(u@vt)])
            x[:,:2]=x[:,:2]@u@corr@vt
            rmse=float(np.sqrt(np.sum((x-y)**2)/len(t)))
            assert abs(rmse-score[mode]['ate_m'])<1e-8,(seq,mode,rmse)
            print(seq,mode,len(t),f'{rmse:.9f} m')

