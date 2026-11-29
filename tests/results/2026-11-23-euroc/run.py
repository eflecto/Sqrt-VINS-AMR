"""Run two independent offline processes; report exit codes even on estimator failure."""
import os, subprocess, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
env=dict(os.environ,LD_LIBRARY_PATH=str(root)+':'+os.environ.get('LD_LIBRARY_PATH',''),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
runs=root/'runs';runs.mkdir(exist_ok=True)
def execute(item):
    seq,mode=item
    folder=runs/(seq+'-'+mode)
    folder.mkdir(exist_ok=False)
    candidates=list((root/'datasets'/seq).rglob('cam0/data.csv'))
    assert len(candidates)==1,candidates
    with (folder/'log.txt').open('w') as out:
        p=subprocess.run([root/'replay',root/'config/estimator_config.yaml',candidates[0].parents[1]],cwd=folder,env=dict(env,EUROC_SOLVER=mode),stdout=out,stderr=subprocess.STDOUT)
    (folder/'exit.txt').write_text(str(p.returncode)+'\n')
    print(seq,mode,p.returncode,flush=True)
pending={'V1_01_easy','V1_02_medium','V1_03_difficult'}
tasks=[]
with ThreadPoolExecutor(2) as pool:
    while pending:
        for seq in sorted(pending):
            if (root/'datasets'/seq/'checked.txt').exists():
                tasks += [pool.submit(execute,(seq,mode)) for mode in ['baseline','qr']]
                pending.remove(seq)
        if pending and (root/'download.exit').exists() and (root/'download.exit').read_text().strip()!='0':
            print('download failed for',pending,flush=True);break
        if pending:time.sleep(2)
    for t in tasks:t.result()

