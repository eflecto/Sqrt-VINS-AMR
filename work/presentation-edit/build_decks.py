from pathlib import Path
import copy, io, zipfile, xml.etree.ElementTree as E
from PIL import Image
import numpy as np

ROOT=Path(__file__).resolve().parent.parent.parent
HERE=Path(__file__).resolve().parent
SOURCE=Path(r'C:\Users\Sosun\Downloads\Sirius Project — правки.pptx')
P='http://schemas.openxmlformats.org/presentationml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
N={'p':P,'a':A,'r':R}
for k,v in [('p',P),('a',A),('r',R)]: E.register_namespace(k,v)
with zipfile.ZipFile(SOURCE) as z: BASE={x.filename:z.read(x.filename) for x in z.infolist()}

def read(d,n): return E.fromstring(d[n])
def put(d,n,x): d[n]=E.tostring(x,encoding='utf-8',xml_declaration=True)
def node(root,id):
    return next(x for x in root.findall('.//p:sp',N) if (x.find('p:nvSpPr/p:cNvPr',N) is not None and x.find('p:nvSpPr/p:cNvPr',N).get('id')==str(id)))
def set_text(root,id,value,size=None):
    s=node(root,id);body=s.find('p:txBody',N)
    paras=body.findall('a:p',N)
    first=paras[0];runs=first.findall('a:r',N)
    if not runs: raise ValueError(f'No text run {id}')
    run=runs[0]
    for e in list(first):
        if e.tag in (f'{{{A}}}r',f'{{{A}}}br',f'{{{A}}}fld') and e is not run: first.remove(e)
    for p in paras[1:]: body.remove(p)
    run.find('a:t',N).text=value
    if size is not None:
        pr=run.find('a:rPr',N)
        if pr is None: pr=E.Element(f'{{{A}}}rPr');run.insert(0,pr)
        pr.set('sz',str(size))

def add_image(d,slide,rid,file,name):
    relname=f'ppt/slides/_rels/slide{slide}.xml.rels'
    rel=read(d,relname)
    next(x for x in rel if x.get('Id')==rid).set('Target','../media/'+name)
    d['ppt/media/'+name]=Path(file).read_bytes()
    put(d,relname,rel)
def recolor_graph(d,slide,rid):
    relname=f'ppt/slides/_rels/slide{slide}.xml.rels'; rel=read(d,relname)
    item=next(x for x in rel if x.get('Id')==rid)
    src='ppt/'+item.get('Target').replace('../','')
    im=Image.open(io.BytesIO(d[src])).convert('RGB');arr=np.asarray(im).copy().astype(int)
    r,g,b=(arr[:,:,i] for i in range(3))
    rust=(abs(r-157)<45)&(abs(g-64)<35)&(abs(b-39)<35)
    darkteal=(r<30)&(abs(g-111)<35)&(abs(b-115)<35)
    arr[rust]=[28,62,72];arr[darkteal]=[0,169,158]
    out=io.BytesIO();Image.fromarray(arr.astype('uint8')).save(out,format='PNG')
    name=f'sirius-chart-bv-{slide}.png';d['ppt/media/'+name]=out.getvalue()
    item.set('Target','../media/'+name);put(d,relname,rel)
def replace_shape_text(d,slide,mapping):
    n=f'ppt/slides/slide{slide}.xml';r=read(d,n)
    for id,val in mapping.items():
        if isinstance(val,tuple):set_text(r,id,*val)
        else:set_text(r,id,val)
    put(d,n,r)

def shape(id,x,y,w,h,text='',font=1400,color='1C3941',bold=False,fill=None):
    sp=E.Element(f'{{{P}}}sp')
    nv=E.SubElement(sp,f'{{{P}}}nvSpPr')
    E.SubElement(nv,f'{{{P}}}cNvPr',id=str(id),name=f'Latency {id}')
    E.SubElement(nv,f'{{{P}}}cNvSpPr',txBox='1');E.SubElement(nv,f'{{{P}}}nvPr')
    sppr=E.SubElement(sp,f'{{{P}}}spPr');xfrm=E.SubElement(sppr,f'{{{A}}}xfrm')
    E.SubElement(xfrm,f'{{{A}}}off',x=str(x*9525),y=str(y*9525));E.SubElement(xfrm,f'{{{A}}}ext',cx=str(w*9525),cy=str(h*9525))
    geom=E.SubElement(sppr,f'{{{A}}}prstGeom',prst='roundRect' if fill else 'rect');E.SubElement(geom,f'{{{A}}}avLst')
    if fill:
        f=E.SubElement(sppr,f'{{{A}}}solidFill');E.SubElement(f,f'{{{A}}}srgbClr',val=fill)
    else:E.SubElement(sppr,f'{{{A}}}noFill')
    line=E.SubElement(sppr,f'{{{A}}}ln');E.SubElement(line,f'{{{A}}}noFill')
    body=E.SubElement(sp,f'{{{P}}}txBody');E.SubElement(body,f'{{{A}}}bodyPr',wrap='square',lIns='76200',rIns='76200',tIns='38100',bIns='38100')
    E.SubElement(body,f'{{{A}}}lstStyle');p=E.SubElement(body,f'{{{A}}}p');r=E.SubElement(p,f'{{{A}}}r')
    pr=E.SubElement(r,f'{{{A}}}rPr',lang='en-US',sz=str(font),b='1' if bold else '0')
    f=E.SubElement(pr,f'{{{A}}}solidFill');E.SubElement(f,f'{{{A}}}srgbClr',val=color);E.SubElement(pr,f'{{{A}}}latin',typeface='Montserrat')
    E.SubElement(r,f'{{{A}}}t').text=text;E.SubElement(p,f'{{{A}}}endParaRPr',lang='en-US')
    return sp

def latency(d,english):
    name='ppt/slides/slide11.xml';root=read(d,name);tree=root.find('.//p:spTree',N)
    keep={'256','257','258','259','260'}
    for x in list(tree):
        if x.tag in (f'{{{P}}}sp',f'{{{P}}}pic',f'{{{P}}}cxnSp'):
            nv=x.find('.//p:cNvPr',N)
            if nv is not None and nv.get('id') not in keep:tree.remove(x)
    if english:
        for number in (15,16,18): recolor_graph(d,number,'rId4')
        set_text(root,258,'Timing on Raspberry Pi 5')
        set_text(root,259,'Independent measurements on recorded data')
        strings=[
          ('DETECTOR','55.4 ms','YOLO26n · Arm Runtime','Median on 640 × 640 input','MSMPT S2 · 62 inferences'),
          ('LEADER TRACKING','24.1 ms','Median latency · 10 Hz replay','p95 99.5 ms · 572 / 600 < 100 ms','D435i recording · VIO precomputed'),
          ('CONTROL LINK','3.93 ms','Pi ↔ USB–UART loopback','Serial test from existing slide','End-to-end actuation not measured')]
        bottom='Camera: 30 Hz (33.3 ms/frame). Timings are from separate tests and must not be added as a single end-to-end result.'
    else:
        for number in (10,17): recolor_graph(d,number,'rId4')
        set_text(root,258,'Задержки на Raspberry Pi 5')
        set_text(root,259,'Отдельные измерения на записанных данных')
        strings=[
          ('ДЕТЕКТОР','55,4 мс','YOLO26n · Arm Runtime','Медиана на входе 640 × 640','MSMPT S2 · 62 запуска'),
          ('СЛЕЖЕНИЕ','24,1 мс','Медиана задержки · повтор 10 Гц','p95 99,5 мс · 572 / 600 < 100 мс','Запись D435i · VIO рассчитана заранее'),
          ('КАНАЛ УПРАВЛЕНИЯ','3,93 мс','Петлевой тест Pi ↔ USB–UART','Стендовый замер из исходного слайда','Общая задержка привода не измерена')]
        bottom='Камера: 30 Гц (33,3 мс/кадр). Значения получены в разных опытах и не являются суммарной задержкой контура.'
    for j,(tag,value,desc,detail,context) in enumerate(strings):
        x=30+j*307
        for spec in [(x,112,288,312,'',1400,'1C3941',False,'EEF8F6'),
                     (x+13,130,262,31,tag,1200,'008D84',True,None),
                     (x+13,177,262,62,value,2900,'008D84',True,None),
                     (x+13,245,262,36,desc,1300,'1C3941',True,None),
                     (x+13,300,262,47,detail,1120,'425D65',False,None),
                     (x+13,364,262,45,context,1050,'425D65',False,None)]:
            tree.append(shape(700+j*10+len(tree),*spec))
    tree.append(shape(900,32,454,892,54,bottom,1100,'425D65',False,'F3F7F7'))
    put(d,name,root)

def deck_order(d,indices,main_count):
    rels=read(d,'ppt/_rels/presentation.xml.rels')
    rid_for={}
    for rel in rels:
        target=rel.get('Target','')
        if target.startswith('slides/slide') and target.endswith('.xml'):
            rid_for[int(target[len('slides/slide'):-4])]=rel.get('Id')
    doc=read(d,'ppt/presentation.xml');lst=doc.find('p:sldIdLst',N)
    entries={int(k):next(e for e in list(lst) if e.get(f'{{{R}}}id')==rid) for k,rid in rid_for.items()}
    for e in list(lst):lst.remove(e)
    for n in indices:lst.append(entries[n])
    put(d,'ppt/presentation.xml',doc)
    for i,n in enumerate(indices):
        path=f'ppt/slides/slide{n}.xml';slide=read(d,path)
        if i<main_count:slide.attrib.pop('show',None)
        else:slide.set('show','0')
        put(d,path,slide)

def build(language):
    d=copy.copy(BASE);english=language=='en'
    latency(d,english)
    if english:
        replace_shape_text(d,2,{145:('PROJECT TEAM: Vladislav Rukavishnikov, Dmitry Kuznetsov, Ruslan Gubaidullin, Dinar Ibragimov',1100),
            146:('Autonomous mobile robot with √VINS++: path following in dynamic environments on an ARM64 single-board computer',1900),
            148:('MENTORS: Kirill Yakushkov, Anatoly Boyko',1100)})
        replace_shape_text(d,3,{157:'Aim and objectives',163:('Aim: develop a wheeled mobile robot capable of following a selected target’s path at high speeds.',1500),
          164:'Objectives',161:('1. Estimate robot motion reliably in dynamic environments under limited compute.',1400),
          162:('2. Reconstruct a leader’s path from visual and inertial observations.   3. Develop path execution and robot control.',1400)})
        replace_shape_text(d,4,{170:'Mobile platform architecture: onboard hardware'})
        add_image(d,4,'rId4',HERE/'hardware-en.png','sirius-hardware-en-new.png')
        replace_shape_text(d,5,{179:'Robot software architecture'})
        add_image(d,5,'rId4',ROOT/'docs/architecture/figures/sirius-ros-current-en.png','sirius-ros-en-new.png')
        add_image(d,8,'rId3',HERE/'our-frame-en.png','sirius-frame-en-new.png')
        n='ppt/slides/slide8.xml';x=read(d,n)
        pic=next(p for p in x.findall('.//p:pic',N) if p.find('p:nvPicPr/p:cNvPr',N).get('id')=='218')
        fill=pic.find('p:blipFill',N);crop=fill.find('a:srcRect',N)
        if crop is not None:fill.remove(crop)
        set_text(x,227,'We propose a √VINS++ architecture for following a leader’s path on ARM64. Excluding visual features in people regions is proposed for dynamic scenes. Camera poses are used to transform stereo observations into a common coordinate frame. A double-precision QR formulation improves the numerical robustness of the first initialization step. Masking and the complete control loop require further validation.',1050)
        put(d,n,x)
        replace_shape_text(d,24,{448:'√VINS++ architecture for leader-path reconstruction',650:('Requirements: ARM64 · target retention · path reconstruction · numerical stability',1050)})
        add_image(d,24,'rId4',ROOT/'docs/architecture/figures/sirius-sqrtvins-path-bv-en.png','sirius-solution-en-new.png')
        replace_shape_text(d,12,{309:'Mobile platform architecture: drive control'})
        replace_shape_text(d,13,{321:'3D modelling and mechanical components',323:'Adapter bushing',325:'Camera mount',327:'Phone mount',328:'GEP-M10Q enclosure',330:'Raspberry Pi 5 enclosure'})
        for n,title in [(9,'Legacy hardware diagram'),(14,'Robot sensor system (earlier version)'),(15,'Numerical stability of the first initialization step'),(16,'YOLO26n runtime comparison'),(18,'D435i mounting geometry'),(21,'Sirius ground control station')]:
            idx={9:237,14:338,15:347,16:359,18:381,21:413}[n]
            replace_shape_text(d,n,{idx:title})
        for n,ids in [(15,{'349','350'}),(16,{'361'}),(18,{'383'}),(21,{'415'})]:
            name=f'ppt/slides/slide{n}.xml';root=read(d,name);tree=root.find('.//p:spTree',N)
            for el in list(tree):
                pr=el.find('p:nvSpPr/p:cNvPr',N)
                if pr is not None and pr.get('id') in ids: tree.remove(el)
            put(d,name,root)
        name='ppt/slides/slide14.xml';root=read(d,name);tree=root.find('.//p:spTree',N)
        tree.append(shape(950,295,490,510,30,'Historical sensor layout · superseded by slide 4',950,'008D84',True,'FFFFFF'))
        put(d,name,root)
        replace_shape_text(d,22,{426:'Our team',429:'Vladislav Rukavishnikov',430:'Dinar Ibragimov · Mechanical design',432:'Ruslan Gubaidullin · Electronics',433:'Team lead · Robotics · Computer vision',435:'Dmitry Kuznetsov',436:'Control systems'})
        order=[2,3,4,5,8,24,15,11,12,21,22,23,9,14,16,13,18];main=12
    else:
        order=[1,3,4,5,7,24,6,11,19,20,22,23,10,13,17];main=12
    deck_order(d,order,main)
    output=Path(r'C:\Users\Sosun\Downloads')/('Sirius Project EN.pptx' if english else 'Sirius Project RU.pptx')
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in d.items(): z.writestr(name,data)
    with zipfile.ZipFile(output) as z: assert z.testzip() is None
    print(output)

if __name__ == '__main__':
    build('ru');build('en')
