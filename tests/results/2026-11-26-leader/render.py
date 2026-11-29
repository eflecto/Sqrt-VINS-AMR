"""Render measured leader observations and a causal trail in the fixed local frame."""
import csv
import json
import subprocess
import argparse
from pathlib import Path

import cv2
import numpy as np

rows=json.loads(Path('observations.json').read_text())
parser=argparse.ArgumentParser()
parser.add_argument('--follow-map',type=Path,metavar='POSE_CSV')
opt=parser.parse_args()
follow_map=None
if opt.follow_map:
    from follow_map import FollowMap
    follow_map=FollowMap(rows,opt.follow_map)
pairs=np.memmap('pairs.raw','uint8','r').reshape(-1,2,480,640)
fps=round(1/np.median(np.diff([r['t'] for r in rows])))
cv2.setNumThreads(1)
size=(1080,560)
encoder=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgr24',
    '-s','1080x560','-r',str(fps),'-i','-','-c:v','libx264','-threads','2','-preset','veryfast',
    '-crf','19','-pix_fmt','yuv420p','-movflags','+faststart','leader.mp4'],stdin=subprocess.PIPE)
bg=(33,29,24)
ink=(242,241,233)
muted=(178,172,156)
green=(147,234,87)
blue=(239,178,65)
def label(im,text,xy,scale=.52,color=ink):
    cv2.putText(im,text,xy,cv2.FONT_HERSHEY_SIMPLEX,scale,color,1,cv2.LINE_AA)
def stamp(t):
    return f'{int(t)//60:02d}:{t%60:04.1f}'
positions=np.array([r['robot'] for r in rows if 'robot' in r]+[r['world'] for r in rows if 'world' in r])
mid=(positions.min(axis=0)+positions.max(axis=0))/2
scale=min(365/max(4,np.ptp(positions[:,1])+2),345/max(4,np.ptp(positions[:,0])+2))
def pixel(point):
    f,l=np.array(point)-mid
    return (int(857-l*scale),int(274-f*scale))
def path(im,points,color):
    if len(points)>1:
        cv2.polylines(im,[np.array([pixel(p) for p in points],np.int32)],False,color,2,cv2.LINE_AA)
trace=np.zeros((560,1080,3),np.uint8)
previous_robot=previous_knot=None
segment=0
csvfile=open('leader.csv','w',newline='')
writer=csv.writer(csvfile)
writer.writerow('video_s stamp_ns state source camera_forward_m camera_left_m map_forward_m map_left_m segment waypoint_forward_m waypoint_left_m processing_ms'.split())
shown=0
for i,row in enumerate(rows):
    t=row['t']
    im=np.full((560,1080,3),bg,'uint8')
    frame=pairs[row['index'],0]
    if row.get('rotate180'):
        frame=cv2.rotate(frame,cv2.ROTATE_180)
    im[46:526,:640]=cv2.cvtColor(frame,cv2.COLOR_GRAY2BGR)
    label(im,'SIRIUS   /   LEADER TRACK', (16,30),.62)
    label(im,stamp(t),(541,30),.62)
    for box,conf in row['det']:
        x,y,w,h=box
        cv2.rectangle(im,(x,y+46),(x+w,y+h+46),muted,1)
    if row['box']:
        x,y,w,h=row['box']
        cv2.rectangle(im,(x,y+46),(x+w,y+h+46),green,2)
        label(im,'LEADER',(x,max(64,y+41)),.52,green)
    label(im,'LOCAL MAP   /   metres',(662,30),.61)
    knot=row.get('knot',[])
    new_segment=row.get('segment',segment)
    if new_segment!=segment:
        segment=new_segment
        previous_knot=None
    if follow_map is not None:
        follow_map.draw(im,i,row)
    else:
        for g in range(-100,101,2):
            x=pixel((0,g))[0]
            y=pixel((g,0))[1]
            if 665<x<1060: cv2.line(im,(x,65),(x,466),(57,53,49))
            if 65<y<466: cv2.line(im,(665,y),(1060,y),(57,53,49))
        label(im,'Grid 2 m   |   up: initial forward',(668,57),.44,muted)
        if knot:
            if previous_knot is not None:
                cv2.line(trace,pixel(previous_knot),pixel(knot),green,2,cv2.LINE_AA)
            previous_knot=knot
        if 'robot' in row:
            if previous_robot is not None:
                cv2.line(trace,pixel(previous_robot),pixel(row['robot']),blue,2,cv2.LINE_AA)
            previous_robot=row['robot']
            tip=np.array(previous_robot)+np.array(row['heading'])*.8
            cv2.arrowedLine(im,pixel(previous_robot),pixel(tip),blue,2)
        cv2.max(im,trace,dst=im)
        if 'world' in row: cv2.circle(im,pixel(row['world']),4,green,-1)
    label(im,'Robot',(676,493),.56,blue)
    label(im,'Leader trail',(780,493),.56,green)
    loc=row.get('local')
    status=f"{loc[0]:.2f} m forward    {loc[1]:+.2f} m left" if loc else 'No verified metric position'
    label(im,status,(675,540),.52,green if loc else muted)
    label(im,row['state']+'   /   '+row['source'],(16,548),.55,green if row['box'] else muted)
    writer.writerow([round(t,4),row['stamp'],row['state'],row['source'],*(loc or ['','']),
                     *row.get('world',['','']),segment if loc else '',*(knot or ['','']),row['ms']])
    until=round((rows[i+1]['t']-rows[0]['t'])*fps) if i+1<len(rows) else round((t-rows[0]['t'])*fps)+1
    for _ in range(until-shown):
        encoder.stdin.write(im.tobytes())
    shown=until
    if abs(t-163.3)<.035: cv2.imwrite('example.jpg',im)
csvfile.close()
encoder.stdin.close()
if encoder.wait(): raise SystemExit('ffmpeg failed')
