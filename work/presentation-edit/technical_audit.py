from pathlib import Path
from PIL import Image
import json,re
HERE=Path(__file__).resolve().parent
p=HERE/'technical-previews'
bad=[]
for lang in ['RU','EN']:
    m=json.loads((HERE/f'technical-{lang}-manifest.json').read_text(encoding='utf-8'))
    new=[v['slide'] for v in m if int(re.search(r'slide(\d+)',v['part']).group(1))>100]
    for k in new:
        im=Image.open(p/f'{lang}-{k:02}.png').convert('RGB')
        n=sum(min(im.getpixel((x,538)))<235 for x in range(40,920))
        if n>15:bad.append((lang,k,n))
    for b in range(0,len(new),6):
        sheet=Image.new('RGB',(1920,1620),'#cccccc')
        for j,k in enumerate(new[b:b+6]):
            im=Image.open(p/f'{lang}-{k:02}.png')
            sheet.paste(im,((j%2)*960,(j//2)*540))
        sheet.save(p/f'audit-{lang}-{b//6+1}.png')
print('Bottom-edge candidates:',bad)
