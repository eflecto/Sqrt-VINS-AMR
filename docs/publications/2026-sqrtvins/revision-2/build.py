"""Typeset the two revised manuscripts using the conference template paragraph models."""
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import re
import sys
from lxml import etree as X
from PIL import Image
from docx import Document
from docx.shared import Pt

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))
from build_papers import Template, TEMPLATES, NS, W, el, prop, equations, text_run, sub, sup, norm, frac
from build_mnn import equation as mnn_equation

REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
CAP = {
    1: 'Рис. 1. Пять наименьших собственных значений матрицы инноваций. Кружки — значения сохранённой матрицы FP32, квадраты — пересчёт по тем же факторам в FP64. Значения упорядочены по возрастанию в каждом ряду.',
    2: 'Рис. 2. Максимальное расстояние между соседними оценками положения в 14 парах прогонов на x86-64. Каждая точка соответствует одной записи, пунктир обозначает равенство максимумов. Обе шкалы логарифмические. Подписаны две записи с наибольшим увеличением скачка.'
}

def put_part(t, target, payload, rid, kind, mime):
    t.parts['word/'+target] = payload
    relfile = 'word/_rels/document.xml.rels'
    rels = X.fromstring(t.parts[relfile])
    X.SubElement(rels, '{'+PKG+'}Relationship', Id=rid, Type=REL+'/'+kind, Target=target)
    t.parts[relfile] = X.tostring(rels, encoding='UTF-8', xml_declaration=True, standalone=True)
    cts = X.fromstring(t.parts['[Content_Types].xml'])
    X.SubElement(cts,'{'+CT+'}Override',PartName='/word/'+target, ContentType=mime)
    t.parts['[Content_Types].xml'] = X.tostring(cts,encoding='UTF-8',xml_declaration=True,standalone=True)

def figure(t, num, mnn):
    stem = 'spectrum' if num==1 else 'paired'
    src = BASE/'figures'/('spectrum.png' if num==1 else ('update-errors.png' if mnn else 'paired-print.png'))
    width = 409 if mnn else 292
    with Image.open(src) as im: height = width*im.height/im.width
    p=t.p('',source=10 if mnn else 21, size=24 if mnn else 20,align='center',first=0,keep=True)
    run=el('w:r');p.append(run)
    rid=f'rIdPlot{num}'
    put_part(t,'media/'+stem+'.png',src.read_bytes(),rid,'image','image/png')
    if mnn:
        temp=Document()
        pic=temp.add_paragraph().add_run().add_picture(str(src),width=Pt(width))
        drawing=deepcopy(pic._inline.getparent())
        drawing.xpath('.//*[local-name()="blip"]')[0].set('{'+REL+'}embed',rid)
        dp=drawing.xpath('.//*[local-name()="docPr"]')[0]
        dp.set('id',str(200+num))
        dp.set('name','Рисунок '+str(num))
        run.append(drawing)
    else:
        bookid=f'rIdWorkbook{num}'
        put_part(t,'embeddings/'+stem+'.xlsx',(BASE/'figures'/(stem+'.xlsx')).read_bytes(),bookid,'package','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        node=X.fromstring(f'''<w:object xmlns:w="{W}" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:r="{REL}" w:dxaOrig="{round(width*20)}" w:dyaOrig="{round(height*20)}">
        <v:shape id="_x0000_i{1400+num}" type="#_x0000_t75" style="width:{width}pt;height:{height:.2f}pt" o:ole=""><v:imagedata r:id="{rid}" o:title="{stem}"/></v:shape>
        <o:OLEObject Type="Embed" ProgID="Excel.Sheet.12" ShapeID="_x0000_i{1400+num}" DrawAspect="Content" ObjectID="_{1680000000+num}" r:id="{bookid}"/></w:object>''')
        run.append(node)
    caption = CAP[num]
    if mnn and num==2:
        caption = 'Рис. 2. Относительное отклонение поправки на одном входе ARM64 по формуле (3). Каждая точка соответствует одному способу вычисления. Шкала логарифмическая.'
    cp=t.p(caption,source=10 if mnn else 21,size=20,align='center',first=0,after=40 if not mnn else 0)
    prop(cp.find('w:pPr',NS),'keepLines',1)

def main(mnn):
    prefix='mnn' if mnn else 'it-standard'
    paras=(BASE/(prefix+'-manuscript.md')).read_text(encoding='utf-8').strip().split('\n\n')
    t=Template(TEMPLATES/('mnn-example.docx' if mnn else 'it-standard-template.docx'))
    t.clear()
    if mnn:
        t.p(paras[1],source=0,size=24,first=0)
        t.p(paras[2],source=1,size=24,bold=True,italic=True,align='right',first=0)
        for i, s in zip([2,3,4,4],paras[3:7]):t.p(s,source=i,size=24,align='right',first=0)
        t.p('',source=6,size=24,first=0)
        t.p(paras[0][2:].upper(),source=7,size=24,bold=True,align='center',first=0,keep=True)
        t.p('',source=9,size=24,first=0,keep=True)
        start=7
    else:
        for i,idx,sz,bo,it,j in [(1,1,28,0,0,'left'),(0,2,28,1,0,'center'),(2,3,24,1,0,'center'),(3,4,20,0,1,None),(4,7,20,1,0,None),(5,9,20,0,0,None),(6,11,28,1,0,'left'),(7,12,24,1,0,'left'),(8,13,20,0,1,None),(9,16,20,1,0,None),(10,18,20,0,0,None)]:
            s=paras[i].removeprefix('## ').removeprefix('# ')
            for pref in ['Аннотация. ','Abstract. ']:
                if s.startswith(pref):
                    s=s[len(pref):];assert len(s)<=600
            if i==0:s=s.upper()
            p=t.p(s,source=idx,size=sz,bold=bo,italic=it,align=j,first=0,keep=i in (6,7,8))
            if i in (4,6,9):prop(p.find('w:pPr',NS),'keepLines',1)
        start=11
    src=10 if mnn else 21
    size=24 if mnn else 20
    eqs=equations()
    bib=False
    for s in paras[start:]:
        if s.startswith('[['):
            figure(t,int(re.fullmatch(r'\[\[FIG(\d+)\]\]',s).group(1)),mnn)
        elif s.startswith('## '):
            title=s[3:]
            bib=title in ('References','Список литературы','ЛИТЕРАТУРА')
            p=t.p(title,source=34 if mnn else src,size=size,bold=True,align='center' if mnn else None,first=0,keep=True,after=0 if mnn else 50)
        elif s.startswith('$$'):
            n=int(re.search(r'\\tag\{(\d+)\}',s)[1])
            if mnn:
                parts={1:eqs[1][:-1]+[',  ']+eqs[2],2:eqs[4],3:[sub('e','x'),'=',frac(norm(['δx−',sub('δx','QR64')]),norm(sub('δx','QR64'))),'.']}
                mnn_equation(t,n,parts[n])
            elif n==6:
                t.equation(6,eqs[6]);t.equation(7,eqs[7],tag=6)
            else:t.equation(n,eqs[n],tag=n)
        elif s.startswith('|'):
            rows=[[v.strip() for v in line.strip('|').split('|')] for line in s.splitlines() if not re.match(r'^\|[-:| ]+\|$',line)]
            t.table(rows)
        elif s.startswith('Таблица '):
            t.p(s,source=src,size=size,first=0,keep=True)
        elif bib:
            for line in s.splitlines():
                p=t.p(line,source=35 if mnn else src,size=size,first=0)
                prop(p.find('w:pPr',NS),'keepLines',1)
        else:t.p(s,source=src,size=size,keep=mnn and s.endswith('имеет вид'))
    if mnn:
        for pp in t.body.findall('.//w:pPr',NS):
            spacing=pp.find('w:spacing',NS)
            if spacing is None:spacing=el('w:spacing');pp.append(spacing)
            for key,v in dict(before='0',after='0',line='240',lineRule='auto').items():spacing.set('{'+W+'}'+key,v)
    t.save(BASE/(prefix+'-sqrtvins.docx'))

if __name__=='__main__':
    main(True);main(False)

