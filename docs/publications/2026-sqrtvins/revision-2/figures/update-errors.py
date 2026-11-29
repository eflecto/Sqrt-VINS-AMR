"""Draw the four first-step discrepancies reported in the original numerical audit."""
import csv
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
root=Path(__file__).resolve().parent
evidence=root.parents[1]/'evidence'
with (evidence/'solution-audit.csv').open() as f:
    entry=next(r for r in csv.DictReader(f) if r['architecture']=='arm64')
stable=dict(line.split('=',1) for line in (evidence/'stable-first-step-check.txt').read_text().splitlines())
rows=[('Исходная, FP32',float(entry['recorded_dx_relative_qr'])),
      ('QR, FP64 → FP32',float(stable['stable_recorded_relative_qr'])),
      ('Холецкий, FP64',float(entry['double_llt_relative_qr'])),
      ('SVD, FP64',float(entry['double_svd_relative_qr']))]
k=4
im=Image.new('RGB',(580*k,185*k),'white')
draw=ImageDraw.Draw(im)
def line(x,y,X,Y,fill='#333333',width=1):
    draw.line((x*k,y*k,X*k,Y*k),fill=fill,width=round(width*k))
def label(x,y,text,anchor='mm',size=16):
    draw.text((x*k,y*k),text,font=ImageFont.truetype('C:/Windows/Fonts/times.ttf',size*k),fill='black',anchor=anchor)
def xpos(v): return 161+(math.log10(v)+14)*27.5
for exp in range(-14,1,2):
    x=xpos(10**exp)
    line(x,10,x,120,'#cccccc',0.6)
    label(x,137,'1' if exp==0 else '10'+str(exp).translate(str.maketrans('-0123456789','⁻⁰¹²³⁴⁵⁶⁷⁸⁹')))
for i,(name,v) in enumerate(rows):
    y=16+i*30
    label(147,y,name,'rm')
    line(xpos(1e-14),y,xpos(v),y,'#6b6b6b')
    x=xpos(v)
    draw.ellipse(((x-4)*k,(y-4)*k,(x+4)*k,(y+4)*k),fill='black')
line(xpos(1e-14),120,xpos(1),120)
label(332,168,'Относительное отклонение поправки от QR в FP64')
im.save(root/'update-errors.png',dpi=(480,480))

