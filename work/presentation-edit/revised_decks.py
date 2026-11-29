from pathlib import Path
import zipfile,xml.etree.ElementTree as E
import build_decks as b

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
FIG=ROOT/'docs/architecture/figures'
P,A,R,N=b.P,b.A,b.R,b.N
DOWNLOADS=Path(r'C:\Users\Sosun\Downloads')
ORIGINAL=Path(r'C:\Users\Sosun\Downloads\Sirius Project — правки.pptx')
with zipfile.ZipFile(ORIGINAL) as z:
    template={item.filename:z.read(item.filename) for item in z.infolist()}

def slide3(d,lang):
    asset=HERE/f'objective-frame-{lang}.png'
    b.add_image(d,3,'rId3',asset,f'objective-frame-{lang}.png')
    name='ppt/slides/slide3.xml';root=b.read(d,name)
    pic=next(x for x in root.findall('.//p:pic',N) if x.find('p:nvPicPr/p:cNvPr',N).get('id')=='155')
    fill=pic.find('p:blipFill',N);crop=fill.find('a:srcRect',N)
    if crop is not None:fill.remove(crop)
    xf=pic.find('p:spPr/a:xfrm',N)
    xf.find('a:off',N).attrib.update(x='4953023',y='1025175')
    xf.find('a:ext',N).attrib.update(cx='4204200',cy='4081578')
    tree=root.find('.//p:spTree',N)
    tree.remove(pic)
    before=next(i for i,item in enumerate(tree) if item.find('p:nvSpPr/p:cNvPr',N) is not None and item.find('p:nvSpPr/p:cNvPr',N).get('id')=='161')
    tree.insert(before,pic)
    if lang=='ru':
        b.set_text(root,163,'Цель: создать систему управления колёсной мобильной платформой для следования по траектории заданного объекта на высоких скоростях.',1500)
        b.set_text(root,161,'1. Обеспечить устойчивую локализацию в динамической среде при ограниченных вычислительных ресурсах.',1400)
        b.set_text(root,162,'2. Разработать онлайн-построение условно безопасного маршрута.',1400)
        second='3. Реализовать управление платформой для движения по найденному пути.'
    else:
        b.set_text(root,162,'2. Reconstruct a leader’s path from visual and inertial observations.',1400)
        second='3. Develop path execution and robot control.'
    body=b.node(root,162).find('p:txBody',N);paragraph=body.find('a:p',N)
    first=paragraph.find('a:r',N);new=E.fromstring(E.tostring(first));new.find('a:t',N).text=second
    end=paragraph.find('a:endParaRPr',N);insert=list(paragraph).index(end) if end is not None else len(paragraph)
    paragraph.insert(insert,E.Element(f'{{{A}}}br'));paragraph.insert(insert+1,E.Element(f'{{{A}}}br'));paragraph.insert(insert+2,new)
    for ident in (161,162,163,164):
        for paragraph in b.node(root,ident).findall('.//a:p',N):
            props=paragraph.find('a:pPr',N)
            if props is None:props=E.Element(f'{{{A}}}pPr');paragraph.insert(0,props)
            props.set('algn','l')
    b.put(d,name,root)

def order_edit(d,lang):
    pres=b.read(d,'ppt/presentation.xml');lst=pres.find('p:sldIdLst',N)
    rel=b.read(d,'ppt/_rels/presentation.xml.rels')
    rid={int(x.get('Target')[len('slides/slide'):-4]):x.get('Id') for x in rel if x.get('Target','').startswith('slides/slide')}
    if lang=='ru':
        target=rid[7]
        entry=next(e for e in lst if e.get(f'{{{R}}}id')==target)
        lst.remove(entry)
    else:
        basepres=b.read(template,'ppt/presentation.xml')
        templateentry=next(e for e in basepres.find('p:sldIdLst',N) if e.get(f'{{{R}}}id')==rid[10])
        target=next(i for i,e in enumerate(lst) if e.get(f'{{{R}}}id')==rid[15])
        lst.insert(target,templateentry)
        evalentry=next(e for e in basepres.find('p:sldIdLst',N) if e.get(f'{{{R}}}id')==rid[17])
        target=next(i for i,e in enumerate(lst) if e.get(f'{{{R}}}id')==rid[12])
        lst.insert(target,evalentry)
    b.put(d,'ppt/presentation.xml',pres)

def formal_slide(d):
    name='ppt/slides/slide10.xml'
    root=b.read(d,name);root.attrib.pop('show',None)
    b.set_text(root,247,'Measurement model and identity association')
    tree=root.find('.//p:spTree',N)
    for element in list(tree):
        prop=element.find('p:nvSpPr/p:cNvPr',N)
        if prop is not None and prop.get('id')=='249':tree.remove(element)
    pic=next(x for x in root.findall('.//p:pic',N) if x.find('p:nvPicPr/p:cNvPr',N).get('id')=='251')
    fill=pic.find('p:blipFill',N);crop=fill.find('a:srcRect',N)
    if crop is not None:fill.remove(crop)
    xf=pic.find('p:spPr/a:xfrm',N)
    xf.find('a:off',N).attrib.update(x='400000',y='1150000')
    xf.find('a:ext',N).attrib.update(cx='8300000',cy='3631250')
    b.put(d,name,root)
    b.add_image(d,10,'rId4',HERE/'formal-en.png','sirius-formal-en.png')

def evaluation_slide(d):
    name='ppt/slides/slide17.xml';root=b.read(d,name);root.attrib.pop('show',None)
    b.set_text(root,370,'Leader tracking: quantitative evaluation')
    tree=root.find('.//p:spTree',N)
    for element in list(tree):
        prop=element.find('p:nvSpPr/p:cNvPr',N)
        if prop is not None and prop.get('id')=='372':tree.remove(element)
    pic=next(x for x in root.findall('.//p:pic',N) if x.find('p:nvPicPr/p:cNvPr',N).get('id')=='374')
    fill=pic.find('p:blipFill',N);crop=fill.find('a:srcRect',N)
    if crop is not None:fill.remove(crop)
    xf=pic.find('p:spPr/a:xfrm',N)
    xf.find('a:off',N).attrib.update(x='400000',y='1150000')
    xf.find('a:ext',N).attrib.update(cx='8300000',cy='3631250')
    b.put(d,name,root)
    b.add_image(d,17,'rId4',HERE/'evaluation-en.png','sirius-evaluation-en.png')

def harmonize_fonts(d):
    pres=b.read(d,'ppt/presentation.xml')
    rel=b.read(d,'ppt/_rels/presentation.xml.rels')
    targets={x.get('Id'):x.get('Target') for x in rel}
    for slide_id in pres.findall('.//p:sldId',N):
        target=targets.get(slide_id.get(f'{{{R}}}id'), '')
        if not target.startswith('slides/slide'):continue
        name='ppt/'+target;root=b.read(d,name)
        for sp in root.findall('.//p:sp',N):
            if sp.find('.//a:t',N) is None:continue
            for pr in sp.findall('.//a:rPr',N)+sp.findall('.//a:defRPr',N):
                latin=pr.find('a:latin',N)
                if latin is None:
                    latin=E.Element(f'{{{A}}}latin')
                    before=next((i for i,e in enumerate(pr) if e.tag in (f'{{{A}}}hlinkClick',f'{{{A}}}hlinkMouseOver')),len(pr))
                    pr.insert(before,latin)
                latin.set('typeface','Montserrat')
        b.put(d,name,root)

def modify(lang):
    src=DOWNLOADS/f'Sirius Project {lang.upper()}.pptx'
    with zipfile.ZipFile(src) as z:d={item.filename:z.read(item.filename) for item in z.infolist()}
    slide3(d,lang)
    arch=FIG/('sirius-ros-current.png' if lang=='ru' else 'sirius-ros-current-en2.png')
    follow=FIG/('sirius-follow-observed.png' if lang=='ru' else 'sirius-follow-observed-en.png')
    b.add_image(d,5,'rId4',arch,f'updated-sensor-{lang}.png')
    b.add_image(d,24,'rId4',follow,f'updated-follow-{lang}.png')
    img='g105-no-reference-ru.png' if lang=='ru' else 'g105-no-reference-en.png'
    b.add_image(d,6 if lang=='ru' else 15,'rId4',HERE/img,f'g105-updated-{lang}.png')
    if lang=='ru':
        b.replace_shape_text(d,11,{742:'UART · 115200 бод · петлевой тест',743:'Двунаправленный последовательный обмен',900:('Камера 30 Гц · отдельные измерения · VIO рассчитана по записи',1100)})
        b.replace_shape_text(d,24,{448:'Архитектура восстановления пути проводника',650:('D435i · YOLO26n / KCF · OSNet · √VINS · локальная траектория',1050)})
        b.replace_shape_text(d,10,{247:'Сравнение рантаймов YOLO26n на Raspberry Pi 5'})
        b.replace_shape_text(d,17,{370:'Геометрия установки камеры D435i'})
        b.replace_shape_text(d,22,{430:('Ибрагимов Динар · конструктор',1100),432:'Губайдуллин Руслан · электроника',433:'Руководитель · компьютерное зрение',436:'Системы управления'})
    else:
        b.replace_shape_text(d,11,{742:'UART · 115200 baud · loopback',743:'Bidirectional serial exchange',900:('30 Hz camera · separate benchmarks · VIO computed from the recording',1100)})
        b.replace_shape_text(d,24,{448:'Stereo-inertial leader path reconstruction',650:('D435i · YOLO26n / KCF · OSNet · √VINS · local trajectory',1050)})
        b.replace_shape_text(d,8,{226:('Visual-inertial estimation relies on geometric consistency of scene features. Independently moving people violate that assumption and may bias camera-motion estimates. On embedded ARM64 systems, finite-precision formation of the innovation matrix can also degrade positive definiteness and the resulting state update.',1050),
           227:('We study an ARM64 pipeline combining stereo-inertial pose estimation, visual leader tracking and metric path reconstruction. Identity association uses fixed appearance embeddings and temporal confirmation. For initialization, a QR least-squares formulation avoids explicit innovation-matrix construction. Evaluation uses recorded data and matched matrix inputs.',1050)})
        formal_slide(d)
        evaluation_slide(d)
    order_edit(d,lang)
    harmonize_fonts(d)
    output=DOWNLOADS/f'Sirius Project {lang.upper()} v2.pptx'
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for path,data in d.items():z.writestr(path,data)
    with zipfile.ZipFile(output) as z:assert z.testzip() is None
    print(output)

modify('ru');modify('en')
