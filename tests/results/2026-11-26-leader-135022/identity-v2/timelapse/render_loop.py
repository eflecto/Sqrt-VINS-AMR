from pathlib import Path
from functools import lru_cache
import json, subprocess
import numpy as np, cv2
from PIL import Image,ImageDraw,ImageFont
import argparse
from scipy.spatial.transform import Rotation
parser=argparse.ArgumentParser(description='Минутный ролик слежения на данных стереокамеры D435i.')
parser.add_argument('root',type=Path,help='Каталог с observations.json и pairs.raw')
parser.add_argument('--poses',type=Path,required=True)
parser.add_argument('--font',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--closed-loop',action='store_true',help='Оператор подтвердил возврат камеры в точку старта')
args=parser.parse_args()
root=args.root
rows=json.loads((root/'observations.json').read_text())
raw=np.memmap(root/'pairs.raw',np.uint8,'r').reshape(-1,2,480,640)
planfile=root/'path-following/planned_routes.json'
plans=json.loads(planfile.read_text())['plans'] if planfile.exists() else []
fontfile=args.font
@lru_cache(None)
def font(size): return ImageFont.truetype(str(fontfile),size)
teal='#00A99D'; ink='#173E3D'; guide=(0,140,131); cam=(27,66,72); plan=(97,157,160)
base=Image.new('RGB',(1280,720),'white')
d=ImageDraw.Draw(base)
d.rectangle((0,0,1280,108),fill=teal)
d.text((32,27),'Следование по траектории проводника',font=font(38),fill='white')
d.text((32,129),'Камера',font=font(26),fill=ink)
d.text((704,129),'Траектория',font=font(26),fill=ink)
for x,word,c in [(705,'Камера',cam),(850,'Проводник',guide),(1035,'Расчётный путь',plan)]:
 if c==plan and not plans: continue
 d.line((x,192,x+20,192),fill=c,width=4)
 d.text((x+27,181),word,font=font(16),fill=ink)
poses=np.genfromtxt(args.poses,names=True,delimiter=',')
pose_time=poses['stamp_s']
rotation=Rotation.from_quat(np.column_stack([poses[k] for k in ('qx','qy','qz','qw')]))
camera=np.column_stack([poses[k] for k in 'xyz'])+rotation.apply([-.00552000012249,.00510000018403,.0117399999872])
anchor=next(r for r in rows if 'robot' in r)
j=np.argmin(abs(pose_time-anchor['stamp']*1e-9))
forward=rotation[j].as_matrix()[:2,2].copy()
forward/=np.linalg.norm(forward)
axes=np.array([forward,[-forward[1],forward[0]]])
xy_full=(camera[:,:2]-camera[j,:2])@axes.T
length=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy_full,axis=0),axis=1))]
gap=np.linalg.norm(xy_full[-1]-xy_full[0])
if length[-1]<=0: raise ValueError('Пустая траектория')
error_pct=100*gap/length[-1]
rows=[r for r in rows if 'robot' in r]
ts=np.array([r['t'] for r in rows]); pos=np.array([r['robot'] for r in rows])
pose_index=np.searchsorted(pose_time,[r['stamp']*1e-9 for r in rows],side='right').clip(1,len(length))-1
first=next(r['t'] for r in rows if r.get('box'))
last=next(r['t'] for r in reversed(rows) if r.get('box'))
timeline=np.r_[np.linspace(first,last,1620,endpoint=False),np.linspace(last,ts[-1],90,endpoint=False),np.full(90,ts[-1])]
knots={}
for i,r in enumerate(rows):
 if 'knot' in r:
  p=np.array(r['knot']); seg=r['segment']; pts=knots.setdefault(seg,[])
  pts.append((i,p))
groups=[(np.array([i for i,_ in group]),np.array([p for _,p in group])) for group in knots.values()]
routes=[(p['starts_at'],np.array(p['points'])) for p in plans if p['points']]
allpts=np.vstack([xy_full]+[g[1] for g in groups]+[g[1] for g in routes]); middle=(allpts.min(0)+allpts.max(0))/2
W,H=546,376
wide=max(15,1.15*np.ptp(allpts[:,1]),1.15*np.ptp(allpts[:,0])*W/H)
out=args.output
out.parent.mkdir(parents=True,exist_ok=True)
proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pixel_format','rgb24','-video_size','1280x720','-framerate','30','-i','-','-an','-c:v','libx264','-threads','3','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
def num(x): return ('%.1f'%x).replace('.',',')
for n,t in enumerate(timeline):
 i=min(np.searchsorted(ts,t),len(rows)-1); r=rows[i]; canvas=base.copy()
 frame=raw[r['index'],0]; frame=frame[::-1,::-1] if r.get('rotate180') else frame
 v=cv2.cvtColor(frame,cv2.COLOR_GRAY2RGB)
 if r['box']:
  x,y,w,h=r['box']; cv2.rectangle(v,(x,y),(x+w,y+h),(62,51,0),6,cv2.LINE_AA)
  cv2.rectangle(v,(x,y),(x+w,y+h),(255,237,0),4,cv2.LINE_AA)
 canvas.paste(Image.fromarray(v),(32,189))
 view=np.full((H,W,3),(242,250,249),np.uint8)
 zoom=np.clip(min((n-35)/100,(1709-n)/100),0,1);zoom=zoom**2*(3-2*zoom)
 focus=pos[i]; center=(1-zoom)*middle+zoom*focus
 span=np.exp((1-zoom)*np.log(wide)+zoom*np.log(16)); scale=W/span
 def xy(p):
  return np.rint(np.array([W/2,H/2])-(np.asarray(p)-center)[...,::-1]*scale).astype('int32')
 step=2 if span<35 else (5 if span<80 else 10)
 for axis in [0,1]:
  for val in np.arange(np.floor((center[axis]-span)/step)*step,center[axis]+span,step):
   pp=center.copy();pp[axis]=val; x,y=xy(pp)
   if axis==0:cv2.line(view,(0,y),(W,y),(196,226,222),1)
   else:cv2.line(view,(x,0),(x,H),(196,226,222),1)
 def line(ps,color,thick):
  if len(ps)>1:cv2.polylines(view,[xy(ps)],False,color,thick,cv2.LINE_AA)
 for st,ps in routes:
  if st<=t: line(ps,plan,1)
 jpose=len(length)-1 if n>=1710 else pose_index[i]
 line(xy_full[:jpose+1:3],cam,2)
 if n>=1710:
  cv2.circle(view,xy(xy_full[0]),8,cam,2,cv2.LINE_AA)
  cv2.circle(view,xy(xy_full[-1]),3,cam,-1,cv2.LINE_AA)
 for inds,ps in groups:line(ps[:np.searchsorted(inds,i,side='right')],guide,3)
 tip=xy(pos[i]); u=np.asarray(r.get('heading',[1.,0.])); cv2.arrowedLine(view,tip,tuple(np.rint(tip-18*u[::-1]).astype(int)),cam,3,cv2.LINE_AA,tipLength=.48)
 if 'world' in r:
  marker=xy(r['world']); cv2.circle(view,marker,5,guide,-1,cv2.LINE_AA)
  points=knots.get(r.get('segment'),[])
  j=np.searchsorted([a for a,_ in points],i,side='right')-1
  if j>=1 and ts[i]-ts[points[j][0]]<0.65:
   delta=points[j][1]-points[j-1][1]
   if np.linalg.norm(delta)>0.05:
    end=np.rint(marker-18*delta[::-1]/np.linalg.norm(delta)).astype(int)
    cv2.arrowedLine(view,marker,end,guide,3,cv2.LINE_AA,tipLength=.5)
 canvas.paste(Image.fromarray(view),(704,216));d=ImageDraw.Draw(canvas)
 d.text((714,222),f'Шаг сетки {step} м',font=font(14),fill=ink,stroke_width=2,stroke_fill='#F2FAF9')
 d.text((704,605),'Общий путь  '+num(length[jpose])+' м',font=font(18),fill=ink)
 s=num(np.linalg.norm(r['local']))+' м' if 'local' in r else '—'
 d.text((704,634),'От камеры до проводника  '+s,font=font(18),fill=ink)
 if n>=1710 and args.closed_loop:
  label=f'Ошибка замыкания  {gap:.2f} м / {length[-1]:.2f} м = {error_pct:.2f} %'.replace('.',',')
  d.text((704,666),label,font=font(18),fill=ink)
 proc.stdin.write(canvas.tobytes())
proc.stdin.close();assert proc.wait()==0
print('Путь, замыкание, процент:',length[-1],gap,error_pct,flush=True)
