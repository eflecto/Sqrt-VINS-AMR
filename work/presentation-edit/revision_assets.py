from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
FIG=ROOT/'docs/architecture/figures'
FONT=FIG/'fonts/montserrat/Montserrat-SemiBold.ttf'
font_manager.fontManager.addfont(FONT)
F=lambda n:ImageFont.truetype(str(FONT),n)
INK='#1a343b';TEAL='#00a99e';MUTED='#4d6970'

frame=Image.open(HERE/'bv-20.png').convert('RGB')
data=np.asarray(frame).copy();yellow=(data[:,:,0]>200)&(data[:,:,1]>180)&(data[:,:,2]<80)
data[yellow]=[0,169,158];frame=Image.fromarray(data)
camera=frame.crop((32,190,672,669))
mapimg=frame.crop((704,241,1250,594))
for lang in ('ru','en'):
    canvas=Image.new('RGB',(1200,1165),'white');d=ImageDraw.Draw(canvas)
    d.rounded_rectangle((14,18,1186,1148),radius=22,fill='#eaf6f4')
    d.text((34,40),'ВИД С КАМЕРЫ' if lang=='ru' else 'CAMERA VIEW',font=F(30),fill=INK)
    canvas.paste(ImageOps.fit(camera,(1132,580)),(34,85))
    d.text((34,696),'ТРАЕКТОРИЯ' if lang=='ru' else 'TRAJECTORY',font=F(30),fill=INK)
    canvas.paste(ImageOps.fit(mapimg,(640,368)),(34,750))
    d.text((708,755),'D435i',font=F(34),fill=TEAL)
    d.text((708,820),'√VINS',font=F(34),fill=TEAL)
    d.text((708,885),'YOLO / KCF',font=F(30),fill=INK)
    d.text((708,960),'Сетка 2 м' if lang=='ru' else 'Grid 2 m',font=F(24),fill=MUTED)
    d.text((708,1010),'Sirius · 26.11.2026',font=F(21),fill=MUTED)
    canvas.save(HERE/f'objective-frame-{lang}.png')

# Redraw the single legend entry and overlaid reference markers in the existing
# image. The remaining relative-error formula keeps the comparison defined.
for lang in ('ru','en'):
    path=HERE/('graph-bright.png' if lang=='ru' else 'sirius-chart-bv-15.png')
    im=Image.open(path).convert('RGB');d=ImageDraw.Draw(im)
    if lang=='ru':
        d.rectangle((1544,554,1900,594),fill='white')
        d.rectangle((108,1107,1945,1144),fill='white')
        d.text((112,1110),'δx_ref — независимое QR-решение на тех же входах; поправка ARM64 сохранена после округления в FP32.',font=F(21),fill=MUTED)
        # Black reference dashes sit on top of the QR bars.
        regions=[(1348,650,1392,659),(1586,805,1633,814),(1825,654,1870,664)]
    else:
        d.rectangle((1481,609,1780,644),fill='white')
        d.rectangle((215,1094,1845,1133),fill='white')
        d.text((220,1098),'δx_ref: independent QR solution for the same inputs; ARM64 QR correction recorded after rounding to FP32.',font=F(19),fill=MUTED)
        regions=[(1308,694,1350,704),(1517,830,1560,840),(1727,699,1770,709)]
    arr=np.asarray(im).copy()
    for x0,y0,x1,y1 in regions:
        region=arr[y0:y1,x0:x1]; dark=(region[:,:,0]<65)&(region[:,:,1]<80)&(region[:,:,2]<85)
        region[dark]=[0,169,158]
    im=Image.fromarray(arr)
    im.save(HERE/f'g105-no-reference-{lang}.png')

# A compact mathematical companion for the specialist English deck.
plt.rcParams.update({'font.family':'Montserrat','font.weight':'semibold','font.size':13,'text.color':INK,'mathtext.fontset':'dejavusans'})
fig=plt.figure(figsize=(16,7),facecolor='white')
fig.text(.035,.90,'Stereo geometry',size=20,weight='semibold')
fig.text(.04,.78,r'$Z_k=f_x b / d_k$',size=25)
fig.text(.04,.68,r'$\mathbf{p}_k^{C}=Z_kK^{-1}[u_k,v_k,1]^\top$',size=21)
fig.text(.04,.58,r'$f_x$: focal length (px)   $b$: stereo baseline',size=12,color=MUTED)
fig.text(.04,.52,r'$d_k$: median disparity inside the target region',size=12,color=MUTED)
fig.text(.035,.37,'Pose-compensated position',size=20,weight='semibold')
fig.text(.04,.25,r'$\mathbf{p}_k^{O}=R_k^{OC}\mathbf{p}_k^{C}+\mathbf{t}_k^{OC}$',size=24)
fig.text(.04,.16,r'$C$: camera frame   $O$: local frame',size=12,color=MUTED)
fig.text(.55,.90,'Identity association',size=20,weight='semibold')
fig.text(.56,.78,r'$s_j=\max_{g\in G}\,g^{\top} e_j,\quad s_j\geq0.72$',size=22)
fig.text(.56,.68,'G: fixed gallery of appearance embeddings',size=12,color=MUTED)
fig.text(.56,.62,'Two detections; margin ≥ 0.065 if multiple candidates',size=12,color=MUTED)
fig.text(.55,.47,'Experimental protocol',size=20,weight='semibold')
fig.text(.56,.37,'D435i recording · stereo and IMU',size=13,color=MUTED)
fig.text(.56,.30,'10 Hz input · precomputed VIO poses',size=13,color=MUTED)
fig.text(.56,.23,'Arm Runtime YOLO · KCF · OSNet ReID',size=13,color=MUTED)
fig.savefig(HERE/'formal-en.png',dpi=160,facecolor='white')
plt.close(fig)

fig=plt.figure(figsize=(16,7),facecolor='white')
fig.text(.04,.90,'Identity tracking on the recorded D435i sequence',size=20,weight='semibold')
fig.text(.04,.77,'Metric',size=13,color=MUTED)
fig.text(.58,.77,'Baseline',size=13,color=MUTED)
fig.text(.80,.77,'ReID + KCF',size=13,color=TEAL)
rows=[
 ('Frames with a target box / 5,584 active frames','29.9%','73.2%'),
 ('Correct identity on 25 sampled frames','8 / 25','19 / 25'),
 ('Median latency at 10 Hz','106.5 ms','24.1 ms'),
 ('95th percentile latency at 10 Hz','2,331 ms','99.5 ms'),
 ('Results received within 100 ms','282 / 600','572 / 600'),
]
for i,(label,old,new) in enumerate(rows):
    y=.66-i*.12
    fig.text(.04,y,label,size=14,color=INK)
    fig.text(.58,y,old,size=15,color=INK)
    fig.text(.80,y,new,size=15,color=TEAL)
    fig.add_artist(plt.Line2D([.04,.95],[y-.038,y-.038],transform=fig.transFigure,color='#c9dfdd',lw=.7))
fig.text(.04,.055,'Same recording and timestamps · identity assessed on a 25-frame sample · VIO poses precomputed',size=11,color=MUTED)
fig.text(.04,.015,'ReID threshold selected on this sequence; generalisation requires an independent recording',size=11,color=MUTED)
fig.savefig(HERE/'evaluation-en.png',dpi=160,facecolor='white')
plt.close(fig)

# Reuse the project's TikZ design with English terminology.
ru=(FIG/'sirius-follow-observed.tex').read_text(encoding='utf8')
replacements=[('(а)','(a)'),('(б)','(b)'),('(в)','(c)'),('Сенсор','Sensor'),('Восприятие и локализация','Perception and localisation'),
 ('Путь проводника','Leader path'),('ИК-стереопара','IR stereo'),('30 кадров/с','30 frames/s'),('Гц','Hz'),
 ('выбор и сопровождение','selection and tracking'),('повторный захват ID','identity reacquisition'),
 ('Стереоглубина','Stereo depth'),('диспаратность в рамке','disparity in target box'),
 ('поза камеры · стерео + IMU','camera pose · stereo + IMU'),('3D-положение цели','Target 3D position'),
 ('камера','camera'),('локальная система','local frame'),('Траектория проводника','Leader trajectory'),
 ('последовательность точек','sequence of points'),('с сохранением разрывов','with segment breaks')]
for a,b in replacements:ru=ru.replace(a,b)
(FIG/'sirius-follow-observed-en.tex').write_text(ru,encoding='utf8')

source=(FIG/'sirius-ros-current.tex').read_text(encoding='utf8')
for a,b in [
 ('Сенсорная система и обработка на Raspberry Pi 5','Sensor system and processing on Raspberry Pi 5'),
 ('Оборудование','Hardware'),('Источники и узлы','Sources and nodes'),('Обработка','Processing'),('Результат','Output'),
 ('стерео 30 Гц','stereo 30 Hz'),('стерео · IMU · глубина','stereo · IMU · depth'),
 ('поза камеры · стерео + IMU','camera pose · stereo + IMU'),('Поза камеры','Camera pose'),
 ('YOLO / 3 обраб. кадра · KCF · OSNet','YOLO / 3 frames · KCF · OSNet'),
 ('Цель и глубина','Target and depth'),('стерео / глубина','stereo / depth'),('Путь проводника','Leader path'),
 ('локальная система','local frame'),('RC → команды бортам','RC → left/right commands'),
 ('Платы G2 / G3','G2 / G3 boards'),('USB–UART · моторы','USB–UART · motors'),('GNSS + компас','GNSS + compass'),
 ('данные датчиков для навигации и визуализации','sensor data for navigation and visualisation'),
 ('D435i · стереопара и IMU · сопровождение проводника и локальная траектория','D435i · stereo and IMU · leader tracking and local trajectory'),
 ('Raspberry Pi 5 · ROS 2 Jazzy · сенсорные и исполнительные интерфейсы','Raspberry Pi 5 · ROS 2 Jazzy · sensor and actuator interfaces')
]:source=source.replace(a,b)
(FIG/'sirius-ros-current-en2.tex').write_text(source,encoding='utf8')
