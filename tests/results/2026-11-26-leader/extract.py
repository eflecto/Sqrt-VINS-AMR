"""Extract synchronized left/right mono8 pairs for the requested field-movie interval."""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

base = Path.home() / 'sqrtvins_ws/recordings/2026-11-23'
run = 'pi-d435i-195051-643277'
bag = base / run / 'stereo-imu-recovered'
result = base / 'field-static-4s-last/project-results' / run
sys.path.insert(0, str(base / 'field-static-4s-last/video-inputs'))
from export_field import records, header, left_image

rows = list(csv.DictReader((result / 'images/left.csv').open()))
origin = int(rows[0]['stamp_ns'])
selected = {int(r['stamp_ns']): r for r in rows if 158 <= (int(r['stamp_ns'])-origin)/1e9 < 202}
logtimes = [int(r['log_time_ns']) for r in selected.values()]
files = sorted(bag.glob('*.mcap'), key=lambda p: int(p.stem.rsplit('_', 1)[1]))
pending = {}
with open('pairs.raw','wb') as raw, open('time.csv','w') as times:
    tiles = []
    for f in files:
        for topic, data, log_ns in records(f,set()):
            if log_ns < logtimes[0]-2_000_000_000:
                continue
            if 'image_rect_raw' not in topic:
                continue
            stamp, buf, off = header(data)
            if stamp not in selected:
                continue
            pair = pending.setdefault(stamp,{})
            pair['left' if '/infra1/' in topic else 'right'] = left_image(buf,off)
            if len(pair)==2:
                position = raw.tell()//(2*480*640)
                raw.write(pair['left'].tobytes())
                raw.write(pair['right'].tobytes())
                times.write(f'{stamp},{position}\n')
                if position % 120 == 0:
                    tiles.append(cv2.resize(pair['left'],(224,168)))
                del pending[stamp]
        if raw.tell()//614400 == len(selected):
            break
    while len(tiles)%3:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite('preview.jpg',np.vstack([np.hstack(tiles[i:i+3]) for i in range(0,len(tiles),3)]))
    assert raw.tell()//614400 == len(selected), (raw.tell(),len(selected))
print(len(selected),'pairs extracted')
