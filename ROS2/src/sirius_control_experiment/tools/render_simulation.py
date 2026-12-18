#!/usr/bin/env python3
"""Render measured output of this branch's ideal no-slip software model (Pillow + FFmpeg)."""
import argparse
import csv
import json
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
from sirius_control_experiment.model import Route, propagate

W, H, FPS, DT = 1280, 720, 30, .033
BG, PANEL, BORDER = "#0b111c", "#111c2b", "#26364a"
WHITE, MUTED, GRID = "#f1f5fb", "#9cb0c8", "#223044"
TEAL, BLUE, AMBER, GREEN = "#51e8d6", "#a0b8f9", "#ffbf71", "#73e0a3"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SOURCE = "0d88f3b449fdde0252746b0da1203243ca57c606"


def run(label, rows):
    route = Route(rows)
    pose = (0., .08, 0.)
    samples = []
    for i in range(2000):
        cmd = route.command(pose)
        distance = min(segment_distance(pose, a, b) for a,b in zip(rows,rows[1:]))
        samples.append(dict(t_s=i*DT, x_m=pose[0], y_m=pose[1], yaw_deg=math.degrees(pose[2]),
                            left_rad_s=cmd.left, right_rad_s=cmd.right, min_path_distance_m=distance,
                            status=cmd.status, segment=route.i))
        if cmd.status != "tracking":
            if cmd.status != "goal":
                raise RuntimeError((label, cmd.status))
            break
        pose = propagate(pose,cmd,DT)
    if samples[-1]["status"] != "goal":
        raise RuntimeError("goal not reached")
    return samples


def segment_distance(point,a,b):
    dx,dy = b[0]-a[0],b[1]-a[1]
    u = ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)
    u = max(0.,min(1.,u))
    return math.hypot(point[0]-a[0]-u*dx,point[1]-a[1]-u*dy)


def export(out, scenarios):
    keys = list(scenarios[0][2][0])
    with (out/"Sirius-simulation-telemetry.csv").open("w",encoding="utf-8",newline="") as f:
        cols = ["scenario",*keys]
        for ch in (0,2,3):
            cols += [f"uart{ch}_preview_left_rad_s", f"uart{ch}_preview_right_rad_s"]
        cw = csv.DictWriter(f,fieldnames=cols)
        cw.writeheader()
        for label,_,samples in scenarios:
            for row in samples:
                x = {"scenario":label,**row}
                for ch in (0,2,3):
                    for side in ("left","right"):
                        x[f"uart{ch}_preview_{side}_rad_s"] = row[f"{side}_rad_s"]
                cw.writerow(x)
    summary = []
    for label,rows,samples in scenarios:
        final = samples[-1]
        summary.append(dict(scenario=label, reference_points=[list(r) for r in rows],
            n_samples=len(samples), scenario_time_s=final["t_s"],
            final_x_m=final["x_m"],final_y_m=final["y_m"],final_yaw_deg=final["yaw_deg"],
            goal_distance_m=math.dist((final["x_m"],final["y_m"]),rows[-1][:2]),
            peak_wheel_rad_s=max(abs(x[k]) for x in samples for k in ("left_rad_s","right_rad_s")),
            final_left_rad_s=final["left_rad_s"],final_right_rad_s=final["right_rad_s"]))
    (out/"Sirius-simulation-summary.json").write_text(json.dumps(dict(
        control_commit=SOURCE, dt_s=DT, plant="ideal planar differential-drive, no slip",
        pose="simulated", uart="mirrored logical values, no serial writes or real feedback",
        scenarios=summary),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return summary


_fonts = {}
def typeface(n,bold):
    key = (n,bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REG,n)
    return _fonts[key]


def text(d, xy, value, n=18, color=WHITE, bold=False, anchor=None):
    d.text(xy,value,font=typeface(n,bold),fill=color,anchor=anchor)


def box(d,xy,r=14,fill=PANEL,outline=BORDER):
    d.rounded_rectangle(xy,radius=r,fill=fill,outline=outline,width=1)


def dash(d,a,b,fill,width=2):
    dist=math.dist(a,b)
    if dist<.01: return
    dx,dy=(b[0]-a[0])/dist,(b[1]-a[1])/dist
    for i in range(0,math.ceil(dist),13):
        j=min(dist,i+6)
        d.line((a[0]+i*dx,a[1]+i*dy,a[0]+j*dx,a[1]+j*dy),fill=fill,width=width)


def wheel_model(d,center,heading):
    ct,st=math.cos(heading),math.sin(heading)
    def p(u,v):
        return center[0]+u*ct-v*st,center[1]-(u*st+v*ct)
    def polygon(vertices,fill,outline):
        d.polygon([p(u,v) for u,v in vertices],fill=fill,outline=outline,width=1)
    for side,color in ((1,TEAL),(-1,AMBER)):
        for u in (-23,0,23):
            v=side*20
            polygon([(u-8,v-6),(u+8,v-6),(u+8,v+6),(u-8,v+6)],color,WHITE)
            d.line([p(u-5,v),p(u+5,v)],fill=BG,width=2)
    polygon([(-30,-12),(22,-12),(32,-7),(32,7),(22,12),(-30,12)],"#294a60",TEAL)
    polygon([(10,0),(-7,-7),(-3,0),(-7,7)],WHITE,WHITE)
    d.line([p(33,0),p(49,0)],fill=WHITE,width=2)
    d.ellipse((center[0]-2,center[1]-2,center[0]+2,center[1]+2),fill=WHITE)


def frame(k,samples,rows,t,gt,duration,switch):
    sample=samples[min(len(samples)-1,math.floor(t/DT + 1e-7))]
    stopped=sample["status"]=="goal"
    arc=k==1
    img=Image.new("RGB",(W,H),BG)
    d=ImageDraw.Draw(img)
    text(d,(34,23),"SIRIUS  /  ИССЛЕДОВАТЕЛЬСКИЙ СТЕНД",16,TEAL,True)
    text(d,(34,53),"Слежение за маршрутом",34,WHITE,True)
    box(d,(964,32,1246,68),18,"#142740",None)
    text(d,(1105,50),"ОФЛАЙН • БЕЗ ЖЕЛЕЗА",14,BLUE,True,"mm")
    box(d,(34,111,824,643))
    box(d,(844,111,1246,357))
    box(d,(844,374,1246,643))
    text(d,(54,128),f"0{k+1}   "+("Поворот по дуге" if arc else "Выход на прямую"),22,WHITE,True)
    text(d,(54,161),("Опорный радиус 2 м  ·  начало +8 см" if arc else "Старт с боковым смещением +8 см  ·  цель: 3 м"),16,MUTED)
    text(d,(798,139),"%05.2f с"%sample['t_s'],21,WHITE,True,"rm")
    text(d,(798,164),"время модели",13,MUTED,False,"rm")
    lm,tm,rm,bm=61,198,794,547
    x0,y0,scl=(241,504,151) if arc else (128,381,191)
    proj=lambda x,y:(x0+scl*x,y0-scl*y)
    for m in range(-20,21):
        q=m/2
        xx,yy=proj(q,q)
        if lm+13<xx<rm-6:
            d.line((xx,tm,xx,bm),fill=GRID,width=1)
            text(d,(xx,bm+8),f"{q:g}",12,MUTED,False,"mt")
        if tm+8<yy<bm-8:
            d.line((lm,yy,rm,yy),fill=GRID,width=1)
            text(d,(lm+4,yy-3),f"{q:g}",12,MUTED)
    text(d,(lm,tm-7),"Y, м",13,MUTED,False,"lb")
    text(d,(rm,bm+25),"X, м",13,MUTED,False,"rt")
    for a,b in zip(rows,rows[1:]): dash(d,proj(*a[:2]),proj(*b[:2]),BLUE,3)
    target=proj(*rows[-1][:2])
    p0=proj(*rows[0][:2])
    d.ellipse((p0[0]-5,p0[1]-5,p0[0]+5,p0[1]+5),fill=BLUE)
    d.ellipse((target[0]-11,target[1]-11,target[0]+11,target[1]+11),outline=GREEN,width=2)
    d.ellipse((target[0]-4,target[1]-4,target[0]+4,target[1]+4),fill=GREEN)
    text(d,(target[0]+16,target[1]-16),"ЦЕЛЬ",13,GREEN,True)
    idx=min(len(samples)-1,math.floor(t/DT + 1e-7))
    trail=[proj(x["x_m"],x["y_m"]) for x in samples[:idx+1]]
    if len(trail)>1:
        d.line(trail,fill=TEAL,width=3)
    pos=proj(sample["x_m"],sample["y_m"])
    wheel_model(d,pos,math.radians(sample["yaw_deg"]))
    dash(d,(55,583),(83,583),BLUE,2)
    text(d,(91,584),"задано",14,MUTED,False,"lm")
    d.line((171,583,200,583),fill=TEAL,width=3)
    text(d,(209,584),"расчёт",14,MUTED,False,"lm")
    d.line((281,583,310,583),fill=WHITE,width=2)
    text(d,(319,584),"нос",14,MUTED,False,"lm")
    text(d,(54,616),f"Поза: x {sample['x_m']:.2f} м   y {sample['y_m']:.2f} м   курс {sample['yaw_deg']:+.1f}°",
         17,WHITE)
    state="ЦЕЛЬ ДОСТИГНУТА" if stopped else "СЛЕЖЕНИЕ"
    box(d,(620,600,804,630),11,"#173731" if stopped else "#193046",None)
    text(d,(712,615),state,13,GREEN if stopped else TEAL,True,"mm")
    text(d,(866,128),"Команды колёсам",21,WHITE,True)
    text(d,(1224,138),"рад/с",14,MUTED,False,"rm")
    for j,(name,key,color) in enumerate((("ЛЕВО","left_rad_s",TEAL),("ПРАВО","right_rad_s",AMBER))):
        yy=168+j*42
        text(d,(866,yy+7),name,13,color,True)
        text(d,(1224,yy+5),f"{sample[key]:+.2f}" if sample[key] else "0.00",22,color,True,"rm")
        d.line((939,yy+12,1135,yy+12),fill=GRID,width=6)
        d.line((1037,yy+7,1037,yy+17),fill=MUTED,width=1)
        xend=1037+sample[key]*8
        d.line((1037,yy+12,xend,yy+12),fill=color,width=6)
    xa,xb,ya,yb=866,1224,267,334
    cy=(ya+yb)/2
    d.line((xa,cy,xb,cy),fill=GRID,width=1)
    tx=max(samples[-1]["t_s"],1)
    for key,color in (("left_rad_s",TEAL),("right_rad_s",AMBER)):
        line=[(xa+min(r["t_s"]/tx,1)*(xb-xa),cy-r[key]*(yb-ya)/24) for r in samples[:idx+1]]
        if len(line)>1: d.line(line,fill=color,width=2)
    text(d,(xa,338),"0 с",12,MUTED)
    text(d,(xb,346),f"{tx:.1f} с",12,MUTED,False,"rb")
    text(d,(864,391),"Три UART · предпросмотр",20,WHITE,True)
    for j,ch in enumerate((0,2,3)):
        y=432+j*43
        box(d,(863,y,1226,y+35),9,"#18263a",None)
        text(d,(879,y+18),f"UART{ch}",15,WHITE,True,"lm")
        text(d,(1016,y+18),f"Л {sample['left_rad_s']:+.2f}",14,TEAL,True,"lm")
        text(d,(1111,y+18),f"П {sample['right_rad_s']:+.2f}",14,AMBER,True,"lm")
    d.line((864,572,1226,572),fill=BORDER,width=1)
    metric = math.dist((sample['x_m'],sample['y_m']), rows[-1][:2]) if stopped else sample['min_path_distance_m']
    text(d,(865,584),"Расстояние до цели" if stopped else "Расстояние до линии",14,MUTED)
    text(d,(1224,595),f"{metric*100:.1f} см",18,BLUE,True,"rm")
    text(d,(865,614),"Проскальзывание: 0 · порты не открыты",13,MUTED)
    text(d,(34,665),"ИДЕАЛЬНАЯ МОДЕЛЬ ШАССИ, НЕ СЪЁМКА И НЕ ИСПЫТАНИЕ ROS 2",14,MUTED,True)
    text(d,(1246,674),"Ветка эксперимента · "+SOURCE[:7],14,MUTED,False,"rm")
    d.rounded_rectangle((34,694,1246,699),radius=3,fill=GRID)
    d.rounded_rectangle((34,694,max(39,34+1212*gt/duration),699),radius=3,fill=TEAL)
    d.line((34+1212*switch/duration,691,34+1212*switch/duration,702),fill=MUTED,width=2)
    return img


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--straight",type=Path,required=True)
    p.add_argument("--check-frames",action="store_true")
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    straight=Route.from_csv(args.straight).points
    radians=[1.5*i/7 for i in range(8)]
    arc=[(2*math.sin(a),2*(1-math.cos(a)),.5,.24) for a in radians]
    scenarios=[(name,rows,run(name,rows)) for name,rows in [("straight",straight),("left_arc",arc)]]
    summary=export(args.output,scenarios)
    print(json.dumps(summary,ensure_ascii=False))
    holds=[2.4,3.3]
    durations=[x["scenario_time_s"]+h for x,h in zip(summary,holds)]
    duration=sum(durations)
    enc=subprocess.Popen(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
                          "-r",str(FPS),"-i","-","-an","-c:v","libx264","-crf","19","-preset","fast",
                          "-pix_fmt","yuv420p","-movflags","+faststart",
                          str(args.output/"Sirius-offline-simulation.mp4")], stdin=subprocess.PIPE)
    stops={0:"start", round((durations[0]+3)*FPS):"turn",
           math.ceil(duration*FPS)-1:"stop"}
    try:
        for i in range(math.ceil(duration*FPS)):
            gt=i/FPS
            k=int(gt>=durations[0])
            label,rows,samples=scenarios[k]
            t=gt-(durations[0] if k else 0)
            image=frame(k,samples,rows,t,gt,duration,durations[0])
            if args.check_frames and i in stops:
                image.save(args.output/(stops[i]+".png"))
            enc.stdin.write(image.tobytes())
    finally:
        enc.stdin.close()
    if enc.wait():
        raise RuntimeError("FFmpeg encoding failed")


if __name__=="__main__":
    main()
