from pathlib import Path
from functools import lru_cache
import json, subprocess
import numpy as np, cv2
from PIL import Image,ImageDraw,ImageFont
root=Path.cwd()
rows=json.loads((root/'observations.json').read_text())
raw=np.memmap(root/'pairs.raw',np.uint8,'r').reshape(-1,2,480,640)
plans=json.loads((root/'path-following/planned_routes.json').read_text())['plans']
fontfile=root/'path-following/Montserrat-SemiBold.ttf'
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
 d.line((x,192,x+20,192),fill=c,width=4)
 d.text((x+27,181),word,font=font(16),fill=ink)
rows=[r for r in rows if 129.7<=r['t']<=632.64 and 'robot' in r]
ts=np.array([r['t'] for r in rows]); pos=np.array([r['robot'] for r in rows]); start=pos[0]
cam_dist=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pos,axis=0),axis=1))]
knots={}; guide_dist=0; totals=[]; last=None
for i,r in enumerate(rows):
 if 'knot' in r:
  p=np.array(r['knot']); seg=r['segment']; pts=knots.setdefault(seg,[])
  if pts: guide_dist+=np.linalg.norm(p-pts[-1][1])
  pts.append((i,p))
 totals.append(guide_dist)
groups=[(np.array([i for i,_ in group]),np.array([p for _,p in group])) for group in knots.values()]
routes=[(p['starts_at'],np.array(p['points'])) for p in plans if p['points']]
allpts=np.vstack([pos]+[g[1] for g in groups]+[g[1] for g in routes]); middle=(allpts.min(0)+allpts.max(0))/2
W,H=546,376
wide=max(15,1.15*np.ptp(allpts[:,1]),1.15*np.ptp(allpts[:,0])*W/H)
out=root/'path-following/follow-bv-final.mp4'
proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pixel_format','rgb24','-video_size','1280x720','-framerate','30','-i','-','-an','-c:v','libx264','-threads','3','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
def num(x): return ('%.1f'%x).replace('.',',')
for n,t in enumerate(np.linspace(ts[0],ts[-1],1800)):
 i=min(np.searchsorted(ts,t),len(rows)-1); r=rows[i]; canvas=base.copy()
 frame=raw[r['index'],0]; frame=frame[::-1,::-1] if r.get('rotate180') else frame
 v=cv2.cvtColor(frame,cv2.COLOR_GRAY2RGB)
 if r['box']:
  x,y,w,h=r['box']; cv2.rectangle(v,(x,y),(x+w,y+h),guide,3,cv2.LINE_AA)
 canvas.paste(Image.fromarray(v),(32,189))
 view=np.full((H,W,3),(242,250,249),np.uint8)
 zoom=np.clip(min((n-35)/100,(1764-n)/100),0,1);zoom=zoom**2*(3-2*zoom)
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
 line(pos[:i+1],cam,2)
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
 d.text((704,605),f'От начала фрагмента · камера {num(cam_dist[i])} м',font=font(18),fill=ink)
 d.text((704,633),f'По видимым участкам · проводник {num(totals[i])} м',font=font(18),fill=ink)
 s=num(np.linalg.norm(r['local']))+' м' if 'local' in r else '—'
 d.text((704,661),'От камеры до проводника  '+s,font=font(18),fill=ink)
 proc.stdin.write(canvas.tobytes())
proc.stdin.close();assert proc.wait()==0
print('DONE',len(rows),cam_dist[-1],totals[-1],flush=True)

