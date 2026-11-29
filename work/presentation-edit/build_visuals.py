from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FONT = ROOT / 'docs/architecture/figures/fonts/montserrat/Montserrat-SemiBold.ttf'
def font(n): return ImageFont.truetype(str(FONT), n)
TEAL='#00a99d'; DARK='#162e36'; MUTED='#4b6770'; LINE='#8cb9b8'; LIGHT='#e8f6f4'
def text(d,xy,s,n=26,c=DARK): d.text(xy,s,font=font(n),fill=c,spacing=8)
def box(d,xy,title,sub='',fill='white'):
    d.rounded_rectangle(xy,18,fill=fill,outline=LINE,width=3)
    x,y=xy[:2]; text(d,(x+20,y+13),title,25)
    if sub: text(d,(x+20,y+52),sub,19,MUTED)
def arrow(d,a,b):
    d.line((a,b),fill=TEAL,width=4)
    x,y=b; d.polygon([(x,y),(x-13,y-7),(x-13,y+7)],fill=TEAL)

im=Image.new('RGB',(1800,1075),'white'); d=ImageDraw.Draw(im)
text(d,(28,16),'ROS 2 Jazzy  ·  Raspberry Pi 5',32,TEAL)
text(d,(30,72),'ДАТЧИКИ И УЗЛЫ',21,MUTED); text(d,(555,72),'ОБРАБОТКА ДАННЫХ',21,MUTED); text(d,(1280,72),'ВЫХОД / ПОТРЕБИТЕЛЬ',21,MUTED)
box(d,(25,115,420,215),'RealSense D435i','ИК-стерео 30 Гц + IMU',LIGHT)
box(d,(545,115,1060,215),'√VINS  ·  локализация','стерео + IMU → поза камеры')
box(d,(1260,115,1770,215),'Поза в локальной системе','расчёт на записи')
arrow(d,(420,165),(545,165)); arrow(d,(1060,165),(1260,165))
box(d,(25,260,420,360),'Камера D435i','изображение + глубина',LIGHT)
box(d,(545,260,1060,360),'Выбор и трекинг человека','KCF · YOLO раз в 3 кадра · OSNet')
box(d,(1260,260,1770,360),'Цель и её ID','/perception/target_2d')
arrow(d,(420,310),(545,310)); arrow(d,(1060,310),(1260,310))
box(d,(545,403,1060,503),'Глубина + поза камеры','координаты цели и след')
box(d,(1260,403,1770,503),'Путь проводника','проверено на записи')
arrow(d,(1060,453),(1260,453))
d.line((800,360,800,403),fill=TEAL,width=4); d.polygon([(800,403),(793,390),(807,390)],fill=TEAL)
d.line((1110,165,1170,165,1170,453,1060,453),fill=TEAL,width=3)
d.polygon([(1060,453),(1073,446),(1073,460)],fill=TEAL)
box(d,(25,570,420,670),'Приёмник ELRS','CRSF / UART0',LIGHT)
box(d,(545,570,1060,670),'crsf_reader_node','/rc/state')
box(d,(1260,570,1770,670),'motor_uart_node','ручное управление')
arrow(d,(420,620),(545,620)); arrow(d,(1060,620),(1260,620))
box(d,(25,715,420,815),'GNSS + компас','UART4 / I²C',LIGHT)
box(d,(545,715,1060,815),'gnss_node  ·  qmc5883l_node','/sensors/gnss/fix  ·  /sensors/mag')
box(d,(1260,715,1770,815),'Данные датчиков','навигация / RViz')
arrow(d,(420,765),(545,765)); arrow(d,(1060,765),(1260,765))
d.rounded_rectangle((25,882,1770,1025),16,fill='#f3f7f7')
text(d,(48,900),'СТАТУС ПРОЕКТА',21,TEAL)
text(d,(48,936),'Сенсоры и RC — ROS 2  ·  след человека — offline-прототип',24)
text(d,(48,974),'Режим следования: путь → регулятор → привод  ·  интеграция впереди',22,MUTED)
im.save(HERE/'ros-architecture.png')

im=Image.new('RGB',(2000,790),'white');d=ImageDraw.Draw(im)
text(d,(25,14),'ПРЕДЛОЖЕННОЕ РЕШЕНИЕ',23,TEAL)
box(d,(30,70,395,182),'D435i','стерео + IMU',LIGHT)
box(d,(455,70,880,182),'√VINS','поза камеры')
box(d,(940,70,1380,182),'Перенос координат','цель в локальной системе')
box(d,(1440,70,1970,182),'Путь проводника','последовательность точек')
for a,b in [((395,126),(455,126)),((880,126),(940,126)),((1380,126),(1440,126))]:arrow(d,a,b)
box(d,(30,230,395,342),'Кадр камеры','обнаружение людей',LIGHT)
box(d,(455,230,880,342),'YOLO26n + KCF','автоматический захват')
box(d,(940,230,1380,342),'OSNet','повторный захват ID')
box(d,(1440,230,1970,342),'Глубина / стерео','расстояние до цели')
for a,b in [((395,286),(455,286)),((880,286),(940,286)),((1380,286),(1440,286))]:arrow(d,a,b)
d.line((1700,230,1700,206,1160,206,1160,182),fill=TEAL,width=4)
d.polygon([(1160,182),(1153,195),(1167,195)],fill=TEAL)
d.rounded_rectangle((30,405,1970,750),20,fill='#e8f6f4')
text(d,(60,425),'ТРЕБОВАНИЯ К СИСТЕМЕ',25,TEAL)
for y,s in [(463,'Работа на Raspberry Pi 5 с ограниченными вычислительными ресурсами'),(510,'Удержание проводника и повторный захват после перекрытия'),(557,'Исключение признаков на людях из оценки движения камеры'),(604,'Восстановление пути с учётом движения камеры'),(651,'Численно устойчивый первый шаг инициализации')]:
 d.ellipse((65,y+9,75,y+19),fill=TEAL);text(d,(95,y),s,24)
text(d,(60,710),'Маскирование людей и интеграция полного контура управления требуют проверки',19,MUTED)
im.save(HERE/'proposed.png')

frame=Image.open(HERE/'frame200.png').convert('RGB')
# Convert the tracker overlay accents to the presentation's turquoise palette.
arr=np.asarray(frame).copy(); r,g,b=(arr[:,:,i].astype(int) for i in range(3))
green=(g>100)&(g>r*1.25)&(g>b*1.08)
blue=(b>100)&(b>r*1.3)&(b>g*1.12)
arr[green]=[0,200,176]; arr[blue]=[95,182,195]
frame=Image.fromarray(arr)
out=Image.new('RGB',(1200,875),'white'); out.paste(ImageOps.fit(frame,(1180,612)),(10,18));d=ImageDraw.Draw(out)
text(d,(32,665),'Кадр нашего испытания  ·  03:20',32,TEAL)
text(d,(32,722),'D435i  ·  обнаружение проводника и его путь',25)
text(d,(32,775),'Оценка по записи, поза √VINS рассчитана заранее',20,MUTED)
out.save(HERE/'our-frame.png')

# Increase contrast of light neutral chart rules only; preserve markers and values.
chart=Image.open(HERE/'image12.png').convert('RGB'); a=np.array(chart)
r,g,b=(a[:,:,i] for i in range(3)); gray=(abs(r.astype(int)-g.astype(int))<8)&(abs(g.astype(int)-b.astype(int))<8)&(r>170)&(r<225)
region=np.zeros(gray.shape,bool);region[590:840,220:1950]=True
mask=gray & region;a[mask]=[110,157,157]
red=(abs(r-157)<45)&(abs(g-64)<35)&(abs(b-39)<35)
darkteal=(r<30)&(abs(g-111)<35)&(abs(b-115)<35)
a[red]=[28,62,72];a[darkteal]=[0,169,158]
Image.fromarray(a).save(HERE/'graph-bright.png')
