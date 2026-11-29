"""Typeset the print preview from the data underlying the editable Excel scatter plot."""
from pathlib import Path
from math import log10
import csv
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parent
with (root / "paired-data.csv").open(encoding="utf-8-sig") as stream:
    runs = list(csv.DictReader(stream))
k = 4
im = Image.new("RGB", (460*k,282*k), "white")
draw = ImageDraw.Draw(im)
def label(x,y,t,size=13,anchor="mm"):
    f=ImageFont.truetype("C:/Windows/Fonts/times.ttf",size*k)
    draw.text((x*k,y*k),t,font=f,anchor=anchor,fill="black")
def line(x1,y1,x2,y2,col="black",w=1):
    draw.line((k*x1,k*y1,k*x2,k*y2),fill=col,width=max(1,round(w*k)))
def xx(v): return 60 + (log10(v)+1)*72
def yy(v): return 215 - (log10(v)+1)*35
for ex in range(-1,5):
    v=10**ex
    t=str(v).replace(".",",")
    line(xx(v),215,xx(v),219)
    label(xx(v),231,t)
    line(55,yy(v),60,yy(v))
    label(50,yy(v),t,anchor="rm")
line(60,40,60,215)
line(60,215,420,215)
for j in range(34):
    a=j/34;b=(j+0.55)/34
    line(60+360*a,215-175*a,60+360*b,215-175*b,"#666666")
for r in runs:
    x=xx(float(r["original_m"]));y=yy(float(r["qr_m"]))
    draw.ellipse(((x-3.2)*k,(y-3.2)*k,(x+3.2)*k,(y+3.2)*k),fill="white",outline="black",width=k)
    if r["series"] in ("X10","Free2"):
        label(x+7,y-2,r["series"],anchor="lm")
label(62,14,"Максимальный сдвиг при QR в FP64, м",15,"lm")
label(240,263,"Максимальный сдвиг исходного варианта, м",15)
im.save(root/"paired-print.png",dpi=(480,480))

