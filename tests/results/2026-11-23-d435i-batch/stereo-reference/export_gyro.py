import struct
import sys

with open(sys.argv[1],"rb") as src,open(sys.argv[2],"wb") as out:
    while marker:=src.read(1):
        if marker==b"C":
            src.seek(8+614400,1)
        elif marker==b"I":
            out.write(src.read(32));src.seek(24,1)
        else:
            raise ValueError(marker)
