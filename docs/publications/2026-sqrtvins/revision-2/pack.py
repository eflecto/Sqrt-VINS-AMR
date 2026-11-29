"""Pack the two current papers and the inputs needed for the numerical replay."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json
import hashlib

p=Path(__file__).resolve().parent
parent=p.parent
members={}
for stem in ('it-standard','mnn'):
    for ext in ('docx','pdf'):
        name=f'{stem}-sqrtvins.{ext}'
        members[name]=p/name
    name=f'{stem}-manuscript.md'
    members[name]=p/name
for n in ('editorial-notes.md','review.md','verification.json'):
    members[n]=p/n
for n in ('reproduce_first_step.py','requirements-reproduction.txt','verification-first-step.json'):
    members[n]=parent/n
for directory in ('evidence','licenses'):
    for f in (parent/directory).rglob('*'):
        if f.is_file():members[f.relative_to(parent).as_posix()]=f
for n in ('spectrum.xlsx','paired.xlsx','spectrum.svg','update-errors.png','paired-print.png','spectrum.png','spectrum.csv','plot-data.csv','paired-data.csv','verification.json','regression-verification.json','recompute.py','check_regression.py','upstream-script-check.json'):
    members['figures/'+n]=p/'figures'/n
members['requirements-conferences.md']=parent/'requirements.md'
members['README.md']=p/'README.md'
target=p/'sqrtvins-publications-v2.zip'
with ZipFile(target,'w',ZIP_DEFLATED) as z:
    for name,f in members.items():
        if name=='README.md':
            doc=f.read_text(encoding='utf-8').replace('../requirements.md','requirements-conferences.md')
            doc=doc.replace('[Обе рукописи с приложением](sqrtvins-publications-v2.zip) · ','')
            z.writestr(name,doc.encode('utf-8'))
        else: z.write(f,name)
with ZipFile(target) as z:
    assert z.testzip() is None
    sums={n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}
    for group in json.loads((p/'verification.json').read_text(encoding='utf-8')).values():
        for n,h in group['sha256'].items():assert sums[n]==h
with ZipFile(target,'a',ZIP_DEFLATED) as z:
    z.writestr('sha256.json',json.dumps(sums,indent=2))
print(target.name,target.stat().st_size)

