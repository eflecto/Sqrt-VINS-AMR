"""Create conference DOCX from retained official templates, preserving package parts."""
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib, json, re
from lxml import etree as E

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
TEMPLATES=ROOT/'research/papers/conferences-2026'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M='http://schemas.openxmlformats.org/officeDocument/2006/math'
NS={'w':W,'m':M}
def el(tag,**attrs):
    prefix,name=tag.split(':')
    node=E.Element('{'+{'w':W,'m':M}[prefix]+'}'+name)
    for key,value in attrs.items():node.set('{'+{'w':W,'m':M}[prefix]+'}'+key,str(value))
    return node
def prop(parent,name,value):
    node=parent.find('w:'+name,NS)
    if node is None:node=el('w:'+name);parent.append(node)
    node.set('{'+W+'}val',str(value));return node
def text_run(value,size=20,bold=False,italic=False):
    r=el('w:r');pr=el('w:rPr');r.append(pr)
    pr.append(el('w:rFonts',ascii='Times New Roman',hAnsi='Times New Roman',eastAsia='Times New Roman',cs='Times New Roman'))
    pr.append(el('w:sz',val=size));pr.append(el('w:szCs',val=size));pr.append(el('w:color',val='000000'))
    pr.append(el('w:b',val=int(bold)));pr.append(el('w:i',val=int(italic)))
    pr.append(el('w:caps',val='0'));pr.append(el('w:smallCaps',val='0'))
    t=el('w:t');t.set('{http://www.w3.org/XML/1998/namespace}space','preserve');t.text=value;r.append(t)
    return r
def mr(s):
    n=el('m:r');pr=el('w:rPr');pr.append(el('w:rFonts',ascii='Cambria Math',hAnsi='Cambria Math'));pr.append(el('w:sz',val='20'));n.append(pr)
    t=el('m:t');t.text=s;n.append(t);return n
def expr(items):
    if isinstance(items,str):return [mr(items)]
    if isinstance(items,E._Element):return [items]
    return [mr(v) if isinstance(v,str) else v for v in items]
def math_container(tag,content):
    n=el('m:'+tag);n.extend(expr(content));return n
def sup(base,power):
    n=el('m:sSup');n.append(math_container('e',base));n.append(math_container('sup',power));return n
def sub(base,index):
    n=el('m:sSub');n.append(math_container('e',base));n.append(math_container('sub',index));return n
def hat(base):
    n=el('m:acc');p=el('m:accPr');p.append(el('m:chr',val='̂'));n.append(p);n.append(math_container('e',base));return n
def frac(a,b):
    n=el('m:f');n.append(math_container('num',a));n.append(math_container('den',b));return n
def delim(content,left='(',right=')'):
    n=el('m:d');p=el('m:dPr');p.append(el('m:begChr',val=left));p.append(el('m:endChr',val=right));n.append(p);n.append(math_container('e',content));return n
def norm(content,index='2'):
    return sub(delim(content,'‖','‖'),index)
def matrix(a,b):
    n=el('m:m')
    for item in [a,b]:
        row=el('m:mr');row.append(math_container('e',item));n.append(row)
    return delim(n,'[',']')
def summation(content):
    n=el('m:nary');p=el('m:naryPr')
    p.append(el('m:chr',val='∑'));p.append(el('m:limLoc',val='subSup'))
    p.append(el('m:grow',val='1'));n.append(p)
    n.append(math_container('sub','i=1'));n.append(math_container('sup','N'))
    n.append(math_container('e',content));return n
def equations():
    return {
    1:['P=',sup('U','T'),'U,   A=H',sup('U','T'),',   S=I+A',sup('A','T'),'.'],
    2:['δx=',sup('U','T'),sup('A','T'),sup('S','−1'),'r.'],
    3:[sub('λ','min'),'(',hat('S'),')≥',sub('λ','min'),'(S)−',norm('ΔS'),'.'],
    4:[sub('y','*'),'=',sub('arg min','y'),sup(norm([matrix('A','I'),'y−',matrix('r','0')]),'2'),',   δx=',sup('U','T'),sub('y','*'),'.'],
    5:[sub('e','S'),'=',frac(norm(['Ŝ−',sub('S','64')],'F'),norm(sub('S','64'),'F')),',   ',sub('e','x'),'=',frac(norm(['δx−',sub('δx','QR64')]),norm(sub('δx','QR64'))),'.'],
    6:[sup(sub('E','XY'),'2'),'=',frac('1','N'),summation(delim([sup(delim([sub('x','i'),'−',sup(sub('x','i'),'G')]),'2'),'+',sup(delim([sub('y','i'),'−',sup(sub('y','i'),'G')]),'2')],'[',']')),','],
    7:[sup(sub('E','Z'),'2'),'=',frac('1','N'),summation(sup(delim([sub('z','i'),'−',sup(sub('z','i'),'G')]),'2')),'.']}


class Template:
    def __init__(self,path):
        self.path=path
        with ZipFile(path) as z:self.parts={n:z.read(n) for n in z.namelist()}
        self.tree=E.fromstring(self.parts['word/document.xml'])
        self.body=self.tree.find('w:body',NS)
        self.source_p=self.body.findall('w:p',NS)
        self.section=deepcopy(self.body.find('w:sectPr',NS))
        self.ledger=[]
    def clear(self):
        for child in list(self.body):self.body.remove(child)
    def p(self,value,source=21,size=20,bold=False,italic=False,align=None,first=None,keep=False,after=None):
        p=deepcopy(self.source_p[source]);pr=p.find('w:pPr',NS)
        if pr is None:pr=el('w:pPr');p.insert(0,pr)
        for c in list(p):
            if c is not pr:p.remove(c)
        # Paragraph-run defaults from template may carry irrelevant capitalization or font colors.
        for c in list(pr):
            if c.tag in ['{'+W+'}rPr','{'+W+'}sectPr']:pr.remove(c)
        if align:prop(pr,'jc',align)
        if first is not None:
            ind=pr.find('w:ind',NS)
            if ind is None:ind=el('w:ind');pr.append(ind)
            ind.set('{'+W+'}firstLine',str(first))
        if keep:prop(pr,'keepNext',1)
        if after is not None:
            spacing=pr.find('w:spacing',NS)
            if spacing is None:spacing=el('w:spacing');pr.append(spacing)
            spacing.set('{'+W+'}after',str(after))
        prop(pr,'widowControl',1)
        p.append(text_run(value,size,bold,italic));self.body.append(p)
        self.ledger.append({'text':value,'source_paragraph':source,'font_pt':size/2})
        return p
    def equation(self,num,content,tag=None):
        p=self.p('',size=20,align='center',first=0,after=75)
        pr=p.find('w:pPr',NS);prop(pr,'keepNext',1)
        om=el('m:oMath');om.extend(expr(content));p.append(om)
        if tag is not None:p.append(text_run('   ('+str(tag)+')',20))
        return p
    def table(self,rows):
        tbl=el('w:tbl');pr=el('w:tblPr');tbl.append(pr)
        pr.append(el('w:tblW',w='6124',type='dxa'));pr.append(el('w:tblLayout',type='fixed'))
        borders=el('w:tblBorders')
        for key in ['top','left','bottom','right','insideH','insideV']:borders.append(el('w:'+key,val='single',sz='4',color='000000'))
        pr.append(borders)
        margins=el('w:tblCellMar')
        for side in ['top','bottom','left','right']:margins.append(el('w:'+side,w='45' if side in ['top','bottom'] else '65',type='dxa'))
        pr.append(margins)
        grid=el('w:tblGrid');tbl.append(grid);widths=[2944,1590,1590]
        for width in widths:grid.append(el('w:gridCol',w=width))
        for ri,row in enumerate(rows):
            tr=el('w:tr');tbl.append(tr);trp=el('w:trPr');trp.append(el('w:cantSplit'));tr.append(trp)
            if ri==0:trp.append(el('w:tblHeader'))
            for ci,(v,width) in enumerate(zip(row,widths)):
                cell=el('w:tc');tr.append(cell);cp=el('w:tcPr');cell.append(cp);cp.append(el('w:tcW',w=width,type='dxa'));cp.append(el('w:vAlign',val='center'))
                p=el('w:p');pp=el('w:pPr');pp.append(el('w:spacing',before=0,after=0,line='240',lineRule='auto'));pp.append(el('w:jc',val='left' if ci==0 else 'center'))
                if ri<len(rows)-1:pp.append(el('w:keepNext'))
                p.append(pp);p.append(text_run(v,size=20,bold=ri==0));cell.append(p)
        self.body.append(tbl)
    def save(self,path):
        self.body.append(self.section)
        self.parts['word/document.xml']=E.tostring(self.tree,xml_declaration=True,encoding='UTF-8',standalone=True)
        # The original template's author identity is not the manuscript's author identity.
        if 'docProps/core.xml' in self.parts:
            core=E.fromstring(self.parts['docProps/core.xml'])
            for n in core:
                if E.QName(n).localname in ['creator','lastModifiedBy','title','subject','description']:n.text=''
            self.parts['docProps/core.xml']=E.tostring(core,xml_declaration=True,encoding='UTF-8',standalone=True)
        with ZipFile(path,'w',ZIP_DEFLATED) as z:
            for name,data in self.parts.items():z.writestr(name,data)
        return self.ledger


def main():
    raw=(HERE/'it-standard-manuscript.md').read_text(encoding='utf-8')
    author_data=json.loads((HERE/'author-data.json').read_text(encoding='utf-8'))
    authors=author_data['authors']
    assert authors, 'At least one supplied author record is required'
    paras=raw.split('\n\n')
    template=Template(TEMPLATES/'it-standard-template.docx');template.clear()
    title=paras[0].removeprefix('# ')
    template.p('УДК 519.6:004.896',source=1,size=28,align='left',first=0)
    template.p(title.upper(),source=2,size=28,bold=True,align='center',first=0)
    template.p(', '.join(a['publication_name_ru'] for a in authors),source=3,size=24,bold=True,align='center',first=0)
    for line in dict.fromkeys(a['affiliation_line_ru'] for a in authors):
        template.p(line,source=4,size=20,italic=True,first=0)
    abstract=next(p for p in paras if p.startswith('Аннотация. ')).removeprefix('Аннотация. ')
    english_abstract=next(p for p in paras if p.startswith('Abstract. ')).removeprefix('Abstract. ')
    assert len(abstract)<=600 and len(english_abstract)<=600
    template.p(abstract,source=7,size=20,bold=True,first=0)
    template.p(next(p for p in paras if p.startswith('Ключевые слова:')),source=9,size=20,first=0)
    en_title=next(p for p in paras if p.startswith('## NUMERICAL')).removeprefix('## ')
    en_p=template.p(en_title,source=11,size=28,bold=True,first=0,align='left',keep=True)
    prop(en_p.find('w:pPr',NS),'pageBreakBefore',0)
    template.p(', '.join(a['publication_name_en'] for a in authors),source=12,size=24,bold=True,first=0,align='left',keep=True)
    for line in dict.fromkeys(a['affiliation_line_en'] for a in authors):
        template.p(line,source=13,size=20,italic=True,first=0)
    en_abs_p=template.p(english_abstract,source=16,size=20,bold=True,first=0)
    prop(en_abs_p.find('w:pPr',NS),'keepLines',1)
    template.p(next(p for p in paras if p.startswith('Key words:')),source=18,size=20,first=0)
    start=paras.index('## Введение');eqs=equations();bib=False
    for para in paras[start:]:
        if para.startswith('## '):
            title=para[3:]
            bib=title in ['Список литературы','References']
            template.p(title,source=21,size=20,bold=True,first=0,keep=True,after=70)
        elif para.startswith('$$'):
            n=int(re.search(r'\\tag\{(\d+)\}',para).group(1))
            if n==6:
                template.equation(n,eqs[n]);template.equation(7,eqs[7],tag=6)
            else:template.equation(n,eqs[n],tag=n)
        elif para.startswith('|'):
            rows=[[v.strip() for v in line.strip('|').split('|')] for line in para.splitlines() if not re.match(r'^\|[-:| ]+\|$',line)]
            template.table(rows)
        elif para.startswith('Таблица '):
            template.p(para,source=21,size=20,first=0,keep=True,after=50)
        elif bib:
            for line in para.splitlines():
                p=template.p(line,source=21,size=20,first=0)
                prop(p.find('w:pPr',NS),'keepLines',1)
        else:template.p(para)
    out=HERE/'it-standard-2026-sqrtvins.docx'
    ledger=template.save(out)
    with ZipFile(TEMPLATES/'it-standard-template.docx') as z:
        source_parts={n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}
    with ZipFile(out) as z:
        changed=[n for n in z.namelist() if hashlib.sha256(z.read(n)).hexdigest()!=source_parts[n]]
    assert set(changed)=={'word/document.xml','docProps/core.xml'},changed
    audit={'template_sha256':hashlib.sha256((TEMPLATES/'it-standard-template.docx').read_bytes()).hexdigest(),
           'modified_parts':changed,'abstract_ru_chars':len(abstract),'abstract_en_chars':len(english_abstract),
           'tables':2,'figures':0,'equations':6,'bibliography_count':5,
           'author_count':len(authors),'author_data_status':author_data['status'],'paragraphs':ledger}
    (HERE/'docx-build-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(out));print('Abstract chars:',len(abstract),len(english_abstract))

if __name__=='__main__':main()
