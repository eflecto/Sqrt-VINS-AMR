"""Fetch three nested EuRoC ASL ZIPs using byte ranges, validate both ZIP levels."""
import binascii, io, os, pathlib, struct, sys, zipfile, zlib, hashlib, time
import requests
from concurrent.futures import ThreadPoolExecutor
root=pathlib.Path(sys.argv[1]); root.mkdir(exist_ok=True,parents=True)
repo='GlowBond/EuRoC_MAV_Dataset'
rev='29d08aeb1c8d9dc5c30497cc538d9cc61f872bb7'
url=f'https://huggingface.co/datasets/{repo}/resolve/{rev}/vicon_room1.zip'
size=6042263426
def block(a,b):
    for k in range(4):
        try:
            resp=requests.get(url+f'?r={a}-{b}&v={k}',headers={'Range':f'bytes={a}-{b}','Accept-Encoding':'identity'},timeout=(16,55))
            if resp.status_code!=206 or not resp.headers.get('Content-Range','').startswith(f'bytes {a}-{b}/') or len(resp.content)!=b-a+1:raise ValueError((resp.status_code,resp.headers.get('Content-Range'),len(resp.content)))
            return resp.content
        except Exception:
            if k==3:raise
            time.sleep(1+k)
class RemoteZip(io.RawIOBase):
    def __init__(self): self.pos=0
    def tell(self): return self.pos
    def seek(self,off,whence=0):
        self.pos=(0,self.pos,size)[whence]+off;return self.pos
    def seekable(self):return True
    def read(self,n=-1):
        end=size if n<0 else min(size,self.pos+n)
        if end<=self.pos:return b''
        data=block(self.pos,end-1);self.pos=end;return data
with zipfile.ZipFile(RemoteZip()) as outer:
    entries=[v for v in outer.infolist() if v.filename.endswith('.zip') and 'V1_' in v.filename]
assert len(entries)==3,[(e.filename,e.file_size) for e in entries]
(root/'source.txt').write_text(url+'\n')
def fetch(e):
    name=pathlib.Path(e.filename).stem; directory=root/name; done=directory/'checked.txt'
    if done.exists():return
    directory.mkdir(exist_ok=True); header=block(e.header_offset,e.header_offset+29)
    assert header[:4]==b'PK\x03\x04'
    nam,extra=struct.unpack_from('<HH',header,26);start=e.header_offset+30+nam+extra
    path=directory/'archive.zip';tmp=directory/'archive.part'
    crc=0;h=hashlib.sha256();dec=zlib.decompressobj(-15) if e.compress_type==8 else None
    assert e.compress_type in (0,8)
    with tmp.open('wb') as f:
        span=8*1024**2
        for pos in range(0,e.compress_size,span):
            raw=block(start+pos,start+min(e.compress_size,pos+span)-1)
            data=dec.decompress(raw) if dec else raw
            f.write(data);h.update(data);crc=binascii.crc32(data,crc)
            if pos%(8*span)==0:print(name,pos,e.compress_size,flush=True)
    assert (dec is None or dec.eof) and tmp.stat().st_size==e.file_size and crc==e.CRC
    tmp.replace(path)
    with zipfile.ZipFile(path) as z:
        for m in z.infolist():
            target=(directory/m.filename).resolve()
            if not target.is_relative_to(directory.resolve()):raise ValueError(m.filename)
            z.extract(m,directory)
    done.write_text(f'{h.hexdigest()} {e.CRC:08x} {e.file_size}\n')
    print('READY',name,flush=True)
with ThreadPoolExecutor(3) as pool:list(pool.map(fetch,entries))

