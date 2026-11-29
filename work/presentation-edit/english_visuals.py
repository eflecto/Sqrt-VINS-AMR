from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
FIG=ROOT/'docs/architecture/figures'
def translated(src,out,replacements):
    s=(FIG/src).read_text(encoding='utf8')
    for a,b in replacements:
        if a not in s: raise ValueError(a)
        s=s.replace(a,b)
    (FIG/out).write_text(s,encoding='utf8')

translated('sirius-ros-current.tex','sirius-ros-current-en.tex',[
 ('Сенсорная система и обработка на Raspberry Pi 5','Sensor system and processing on Raspberry Pi 5'),
 ('Оборудование','Hardware'),('Источники и узлы','Sources and nodes'),('Обработка','Processing'),('Результат','Output'),
 ('стерео 30 Гц','stereo 30 Hz'),('стерео · IMU · глубина','stereo · IMU · depth'),
 ('поза камеры · стерео + IMU','camera pose · stereo + IMU'),('Поза камеры','Camera pose'),('расчёт по записи','offline estimate'),
 ('YOLO / 3 обраб. кадра · KCF · OSNet','YOLO / 3 frames · KCF · OSNet'),
 ('Цель и глубина','Target and depth'),('стерео / глубина','stereo / depth'),('Путь проводника','Leader path'),
 ('offline-прототип','offline prototype'),('RC → команды бортам','RC → left/right commands'),
 ('Платы G2 / G3','G2 / G3 boards'),('USB–UART · моторы','USB–UART · motors'),
 ('GNSS + компас','GNSS + compass'),('данные датчиков для навигации и визуализации','sensor data for navigation and visualisation'),
 ('Следование: координаты и путь проверены на записи. Исполнение пути и выбор режима требуют интеграции.','Following: target path tested offline. Path execution and mode selection require integration.'),
 ('Фото приёмника и GNSS — примеры модулей; фактическая маркировка не подтверждена.','Receiver and GNSS photos are illustrative; exact board markings are unconfirmed.')
])
translated('sirius-sqrtvins-path-bv.tex','sirius-sqrtvins-path-bv-en.tex',[
 ('(а)','(a)'),('(б)','(b)'),('(в)','(c)'),('Сенсор','Sensor'),('Сопровождение и локализация','Tracking and localisation'),
 ('Путь в системе odom','Path in odom'),('Глубина, совмещённая с RGB','Depth aligned to RGB'),
 ('Глубина','Depth'),('Кадр RGB','RGB frame'),('Измерения IMU','IMU measurements'),
 ('Выбор проводника','Leader selection'),('3D-точка проводника','Leader 3D point'),
 ('Обратная проекция','Back-projection'),('Маскирование людей','Person masking'),
 ('проектируется','proposed'),('Оценка позы камеры','Camera pose estimation'),
 ('QR/FP64: локальный тест','QR/FP64: local test'),('Рамка цели','Target box'),
 ('Области всех людей','Person regions'),('Признаки','Features'),
 ('Угловая скорость и ускорение','Angular rate and acceleration'),
 ('Преобразование координат','Coordinate transform'),('Камера','Camera'),
 ('в момент','at time'),('Точка','Point'),('Путь проводника','Leader path'),
 ('Последовательность точек в odom','Sequence of points in odom')
])

im=Image.open(HERE/'image10.png').convert('RGB');d=ImageDraw.Draw(im)
ft=ImageFont.truetype(str(FIG/'fonts/montserrat/Montserrat-SemiBold.ttf'),26)
ftsmall=ImageFont.truetype(str(FIG/'fonts/montserrat/Montserrat-SemiBold.ttf'),22)
def replace(rect,s,xy,f=ft,bg='white'):
    d.rectangle(rect,fill=bg); d.text(xy,s,fill='#11181b',font=f)
replace((625,94,890,119),'Active cooling',(655,96),ftsmall)
replace((325,152,480,210),'FPV transmitter',(329,169),ftsmall,bg='#edf6f5')
replace((1119,203,1285,228),'I²C · compass',(1125,204),ftsmall,bg='#edf6f5')
replace((1582,174,1840,212),'GNSS + compass',(1585,179))
replace((1078,362,1220,398),'USB hub',(1081,368),ft,bg='#edf6f5')
replace((405,427,495,460),'Video',(410,431),ftsmall,bg='#edf6f5')
replace((83,489,275,531),'FPV camera',(86,496))
replace((43,786,350,830),'Layout is schematic',(47,794),ftsmall)
replace((1070,793,1570,835),'BLDC: 3 phases + Hall sensors',(1078,799),ftsmall)
im.save(HERE/'hardware-en.png')

out=Image.open(HERE/'our-frame.png').convert('RGB');d=ImageDraw.Draw(out)
d.rectangle((10,640,1190,860),fill='white')
for xy,s,size,c in [((32,665),'Our field recording  ·  03:20',32,'#00a99d'),((32,722),'D435i  ·  leader detection and reconstructed path',25,'#162e36'),((32,775),'Offline evaluation with precomputed √VINS poses',20,'#4b6770')]:
 d.text(xy,s,font=ImageFont.truetype(str(FIG/'fonts/montserrat/Montserrat-SemiBold.ttf'),size),fill=c)
out.save(HERE/'our-frame-en.png')
