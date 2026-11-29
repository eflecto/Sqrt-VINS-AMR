"""Check whether recomputed FP64 Cholesky yields the same FP32 output on the three saved EuRoC inputs."""
from io import BytesIO
from pathlib import Path
import zipfile
import numpy as np

with zipfile.ZipFile(Path(__file__).resolve().parents[1]/'evidence.zip') as archive:
    for sequence in ('V1_01_easy','V1_02_medium','V1_03_difficult'):
        def read(mode, field):
            contents=archive.read(f'runs/{sequence}-{mode}/{field}.txt')
            return np.loadtxt(BytesIO(contents),dtype=np.float32)
        h,u,r=[read('baseline',f).astype(np.float64) for f in ('H','U','r')]
        a=h@u.T
        chol=np.linalg.cholesky(np.eye(len(r))+a@a.T)
        v=np.linalg.solve(chol.T,np.linalg.solve(chol,r))
        dx=(u.T@(a.T@v)).astype(np.float32)
        target=read('qr','dx')
        matched=np.count_nonzero(dx.view(np.uint32)==target.view(np.uint32))
        print(f'{sequence}: {matched}/{len(dx)} FP32 components bitwise identical')

