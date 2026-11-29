from pathlib import Path
import hashlib,os,shutil,subprocess,tempfile,sys,json,yaml
lab=Path.cwd()
ws=Path.home()/'sqrtvins_ws'
src=ws/'src/sqrtVINS'
run=ws/'build/ov_srvins'
profile=ws/'profiles/d435i-947122071240'
back=Path(tempfile.mkdtemp(prefix='before-stereo-4s-',dir=ws))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()
def content(p):
    return yaml.safe_load('\n'.join(p.read_text().splitlines()[1:]))
yamls=['estimator_config.yaml','kalibr_imu_chain.yaml','kalibr_imucam_chain.yaml']
replacements={}
for n in yamls:
    target=lab/'validated-profile'/n
    assert content(target)==content(lab/'synchronous4'/n),n
    assert sha(profile/n)==sha(lab.parent/'noise-study-pJWJ'/'base'/n),('stale baseline',n)
    if sha(profile/n)!=sha(target):replacements[profile/n]=target
for n in ['libov_srvins_lib.so','run_subscribe_msckf']: replacements[run/n]=lab/'transport'/n
patch=lab/'transport/ros-input.patch'
subprocess.run(['git','apply','--check',str(patch)],cwd=src,check=True)
src_files=[src/'ov_srvins/src/run_subscribe_msckf.cpp',src/'ov_srvins/src/ros/ROS2Visualizer.cpp']
for p in list(replacements)+src_files:
    dst=back/p.relative_to(ws);dst.parent.mkdir(parents=True,exist_ok=True)
    if p in src_files:shutil.copy2(p,dst)
    else:os.link(p,dst)
staged={}
applied=[]
try:
    for dst,source in replacements.items():
        fd,tmp=tempfile.mkstemp(prefix='.'+dst.name+'-',dir=dst.parent);os.close(fd)
        item=Path(tmp);staged[dst]=item
        shutil.copy2(source,item)
        assert sha(source)==sha(item)
    subprocess.run(['git','apply',str(patch)],cwd=src,check=True)
    applied.extend(src_files)
    for dst,item in staged.items():
        os.replace(item,dst);applied.append(dst)
    assert all(sha(k)==sha(v) for k,v in replacements.items())
except BaseException:
    for dst in reversed(applied):
        old=back/dst.relative_to(ws);shutil.copy2(old,str(dst)+'.restore');os.replace(str(dst)+'.restore',dst)
    raise
finally:
    for item in staged.values():item.unlink(missing_ok=True)
metadata={'backup':str(back),'release':{str(p.relative_to(ws)):sha(p) for p in list(replacements)+src_files+[profile/'kalibr_imucam_chain.yaml']}}
(lab/'deployment.json').write_text(json.dumps(metadata,indent=2)+'\n'); print(json.dumps(metadata))

