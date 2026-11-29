import struct
from pathlib import Path
with Path('fixed40.bin').open('rb') as src, Path('cut12.bin').open('wb') as out:
    t0=None
    while k:=src.read(1):
        tbuf=src.read(8)
        t=struct.unpack('<d',tbuf)[0]
        if t0 is None:t0=t
        size=640*480*2 if k==b'C' else 48
        if t>=t0+12:
            data=src.read(size);assert len(data)==size
            out.write(k+tbuf+data)
        else:src.seek(size,1)
