from pathlib import Path
import struct, hashlib,json
def read_meta(path):
    imgs=[];imu=hashlib.sha256();times=[]
    with path.open('rb') as f:
        while k:=f.read(1):
            t=f.read(8)
            if k==b'C':
                data=f.read(640*480*2);imgs.append(hashlib.sha256(data).digest());times.append(struct.unpack('<d',t)[0])
            else:
                assert k==b'I';imu.update(t+f.read(48))
    return imgs,imu.hexdigest(),times
old,io,ot=read_meta(Path('raw_all.bin'))
new,ic,nt=read_meta(Path('fixed40.bin'))
assert io==ic
assert len(old)+1==len(new) and old==new[:-1]
idx=0
with open('fixed40.bin','rb') as f, open('fixedcommon.bin','wb') as out:
    while k:=f.read(1):
        data=f.read(8+(640*480*2 if k==b'C' else 48))
        if k!=b'C' or idx<len(old):out.write(k+data)
        if k==b'C':idx+=1
r={'identical_pairs_in_original_order':len(old),'corrected_last_only_s':nt[-1],'imu_shared_sha256':ic,'reason':'Raw last image stamp exceeds the last IMU stamp; discard just that exposure in both controls.'}
Path('paired-inputs.json').write_text(json.dumps(r,indent=2)+'\n');print(r)

