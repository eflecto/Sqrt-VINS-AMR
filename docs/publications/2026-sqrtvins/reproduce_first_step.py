"""Read-only verification of exported G105 matrices; this is not a new VIO run."""
from pathlib import Path
import argparse, hashlib, json, sys
import numpy as np

HERE=Path(__file__).resolve().parent
DATA=HERE/'evidence'
def read_matrix(folder,name):return np.loadtxt(folder/f'0-{name}.txt',skiprows=1)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_manifest():
    manifest=json.loads((DATA/'manifest.sha256.json').read_text(encoding='utf-8'))
    actual={str(p.relative_to(DATA)).replace('\\','/') for p in DATA.rglob('*')
            if p.is_file() and p.name!='manifest.sha256.json'}
    if actual != set(manifest):
        raise ValueError('Evidence file list does not match the retained manifest')
    for name,digest in manifest.items():
        path=(DATA/name).resolve()
        if not path.is_relative_to(DATA.resolve()) or sha(path)!=digest:
            raise ValueError('Evidence checksum mismatch: '+name)
    return len(manifest)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=HERE/'reproduction-output')
    args=parser.parse_args()
    output_dir=args.output_dir.resolve()
    output_file=(output_dir/'verification-first-step.json').resolve()
    if output_dir.is_relative_to(DATA.resolve()):
        raise ValueError('Output directory must not be inside retained evidence')
    if output_file==(HERE/'verification-first-step.json').resolve():
        raise ValueError('Output must not overwrite the retained historical report')
    verified_files=verify_manifest()
    original=DATA/'arm-original';candidate=DATA/'arm-qr'
    input_files=['-1-initializer_seed.txt','0-H_input.txt','0-H.txt','0-r_input.txt','0-r.txt','0-S.txt','0-U.txt','0-UH.txt','0-x.txt','selected-observations.csv']
    matched={n:sha(original/n)==sha(candidate/n) for n in input_files}
    assert all(matched.values()),matched
    U=read_matrix(original,'U');H=np.tril(read_matrix(original,'H'));r=read_matrix(original,'r')
    A=H@U.T;n=A.shape[1];S=np.eye(A.shape[0])+A@A.T
    saved=read_matrix(original,'S');B=np.vstack([A,np.eye(n)]);c=np.r_[r,np.zeros(n)]
    Q,R=np.linalg.qr(B,mode='reduced');dx=U.T@np.linalg.solve(R,Q.T@c)
    dx_svd=U.T@np.linalg.lstsq(B,c,rcond=None)[0]
    L=np.linalg.cholesky(S);dx_llt=U.T@A.T@np.linalg.solve(L.T,np.linalg.solve(L,r))
    refnorm=np.linalg.norm(dx)
    values={
        'verification':'Offline matrix analysis only; original hardware measurements remain unchanged',
        'verified_manifest_files':verified_files,
        'n':n,'matched_input_hashes':matched,
        'lambda_min_saved_S':float(np.linalg.eigvalsh(saved)[0]),
        'lambda_min_recomputed_S64':float(np.linalg.eigvalsh(S)[0]),
        'condition_S64':float(np.linalg.cond(S)),'condition_augmented':float(np.linalg.cond(B)),
        'relative_S_formation':float(np.linalg.norm(saved-S,'fro')/np.linalg.norm(S,'fro')),
        'relative_original_dx':float(np.linalg.norm(read_matrix(original,'dx')-dx)/refnorm),
        'relative_recorded_qr_dx':float(np.linalg.norm(read_matrix(candidate,'dx')-dx)/refnorm),
        'relative_local_SVD64_QR64':float(np.linalg.norm(dx_svd-dx)/refnorm),
        'relative_local_LLT64_QR64':float(np.linalg.norm(dx_llt-dx)/refnorm),
        'numpy_version':np.__version__,'python_version':sys.version.split()[0],
    }
    assert values['lambda_min_saved_S']<0
    assert abs(values['lambda_min_recomputed_S64']-1)<1e-6
    assert abs(values['relative_original_dx']-.8307609833)<1e-7
    assert values['relative_recorded_qr_dx']<2e-8
    assert values['relative_local_SVD64_QR64']<1e-10
    assert values['relative_local_LLT64_QR64']<1e-7
    expected={'StateHelper-original.cpp':'e056482086c88492efa21e565ab518ffba4756d21095734f7d78bbd683360f0b',
              'StateHelper-stable.cpp':'6d66c846d97149bc94b05d516d9987a8a18c61fc4a726bc2f5b1b13218aba16a'}
    for filename,digest in expected.items():assert sha(DATA/'source'/filename)==digest
    values['source_hashes']=expected
    output_dir.mkdir(parents=True,exist_ok=True)
    output_file.write_text(json.dumps(values,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(values,indent=2))

if __name__=='__main__':main()
