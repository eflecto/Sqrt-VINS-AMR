from pathlib import Path
import copy,json,zipfile,xml.etree.ElementTree as E,posixpath

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
OUT=ROOT/'docs/architecture/presentations/2026-11-27-technical'
OUT.mkdir(parents=True,exist_ok=True)
P='http://schemas.openxmlformats.org/presentationml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'
N={'p':P,'a':A,'r':R}
for k,v in N.items():E.register_namespace(k,v)
E.register_namespace('',CT)
data=json.loads((HERE/'technical-content.json').read_text(encoding='utf-8'))
def read(d,n):return E.fromstring(d[n])
def put(d,n,r):d[n]=E.tostring(r,encoding='utf-8',xml_declaration=True)
def load(path):
 with zipfile.ZipFile(path) as z:return {n:z.read(n) for n in z.namelist()}

def merge(lang):
 source=Path('C:/Users/Sosun/Downloads')/f'Sirius Project {lang} v2.pptx'
 d=load(source); new=load(HERE/f'technical-{lang}-content.pptx')
 pres=read(d,'ppt/presentation.xml'); seq=pres.find('p:sldIdLst',N)
 rel=read(d,'ppt/_rels/presentation.xml.rels'); ctypes=read(d,'[Content_Types].xml')
 existing={x.get('Id'):x.get('Target') for x in rel}
 fresh=[]
 groups={}
 for i,s in enumerate(data,1):
  num=100+i
  rr=read(d,'ppt/slides/slide11.xml');rr.attrib.pop('show',None)
  tree=rr.find('p:cSld/p:spTree',N)
  for e in list(tree):
   nv=e.find('.//p:cNvPr',N)
   if e.tag in [f'{{{P}}}nvGrpSpPr',f'{{{P}}}grpSpPr']:continue
   if nv is None or nv.get('id') not in {'257','260'}:tree.remove(e)
  for tag in ['timing','transition','extLst']:
   for e in list(rr.findall('p:'+tag,N)):rr.remove(e)
  imported=read(new,f'ppt/slides/slide{i}.xml')
  imported.find('.//a:t',N).text=s['title'][lang=='EN']
  for e in imported.find('p:cSld/p:spTree',N):
   if e.tag in [f'{{{P}}}nvGrpSpPr',f'{{{P}}}grpSpPr']:continue
   e=copy.deepcopy(e)
   for j,nv in enumerate(e.findall('.//p:cNvPr',N)):nv.set('id',str(3000+len(tree)*10+j))
   tree.append(e)
  for pr in rr.findall('.//a:rPr',N)+rr.findall('.//a:defRPr',N):
   sym=pr.find('a:sym',N)
   if sym is None:sym=E.SubElement(pr,f'{{{A}}}sym')
   sym.set('typeface','Montserrat')
  put(d,f'ppt/slides/slide{num}.xml',rr)
  # Retain original layout, logo and notes master relationships.
  sr=read(d,'ppt/slides/_rels/slide11.xml.rels')
  for e in list(sr):
   if e.get('Type').endswith('/notesSlide'):sr.remove(e)
  E.SubElement(sr,f'{{{REL}}}Relationship',Id='rIdTechNotes',Type=R+'/notesSlide',Target=f'../notesSlides/notesSlide{num}.xml')
  put(d,f'ppt/slides/_rels/slide{num}.xml.rels',sr)
  # Source notes are editable and keep file provenance away from the slide canvas.
  ns=read(new,f'ppt/notesSlides/notesSlide{i}.xml')
  put(d,f'ppt/notesSlides/notesSlide{num}.xml',ns)
  nr=E.Element(f'{{{REL}}}Relationships')
  E.SubElement(nr,f'{{{REL}}}Relationship',Id='rId1',Type=R+'/notesMaster',Target='../notesMasters/notesMaster1.xml')
  E.SubElement(nr,f'{{{REL}}}Relationship',Id='rId2',Type=R+'/slide',Target=f'../slides/slide{num}.xml')
  put(d,f'ppt/notesSlides/_rels/notesSlide{num}.xml.rels',nr)
  for part,typ in [(f'/ppt/slides/slide{num}.xml','slide'),(f'/ppt/notesSlides/notesSlide{num}.xml','notesSlide')]:
   E.SubElement(ctypes,f'{{{CT}}}Override',PartName=part,ContentType=f'application/vnd.openxmlformats-officedocument.presentationml.{typ}+xml')
  rid=f'rIdTech{num}'
  E.SubElement(rel,f'{{{REL}}}Relationship',Id=rid,Type=R+'/slide',Target=f'slides/slide{num}.xml')
  ent=E.Element(f'{{{P}}}sldId',{'id':str(1000+i),f'{{{R}}}id':rid})
  groups.setdefault(s['group'],[]).append(ent)
  fresh.append({'part':num,'key':s['key'],'title':s['title'][lang=='EN']})
 order=[]
 for ent in list(seq):
  target=existing[ent.get(f'{{{R}}}id')]
  order.append(ent)
  grp={'slides/slide5.xml':'core','slides/slide24.xml':'vision',f'slides/slide{6 if lang=="RU" else 15}.xml':'numerics','slides/slide11.xml':'timing'}.get(target)
  if grp:order.extend(groups[grp])
 for ent in list(seq):seq.remove(ent)
 for ent in order:seq.append(ent)
 put(d,'ppt/presentation.xml',pres);put(d,'ppt/_rels/presentation.xml.rels',rel);put(d,'[Content_Types].xml',ctypes)
 # No duplicate IDs or broken internal relationships are allowed.
 for name,value in d.items():
  if not name.endswith('.rels'):continue
  directory=posixpath.dirname(posixpath.dirname(name))
  for e in E.fromstring(value):
   if e.get('TargetMode')=='External':continue
   target=e.get('Target','')
   resolved=posixpath.normpath(posixpath.join(directory,target)).lstrip('/')
   assert resolved in d,(name,resolved)
 filename=f'Sirius Project {lang} technical v3.pptx'
 output=HERE/filename
 with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
  for n,v in d.items():z.writestr(n,v)
 mapping={x.get('Id'):x.get('Target') for x in rel}
 manifest=[]
 for i,ent in enumerate(order,1):
  part='ppt/'+mapping[ent.get(f'{{{R}}}id')]
  r=read(d,part)
  manifest.append({'slide':i,'part':part,'hidden':r.get('show')=='0','texts':[x.text for x in r.findall('.//a:t',N) if x.text]})
 (HERE/f'technical-{lang}-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 print(lang,len(order),'slides',len(fresh),'new',output)

merge('RU');merge('EN')
