"""Populate author metadata in an official MNN template; no generated article body."""
import hashlib
import json
from zipfile import ZipFile

from build_papers import HERE, TEMPLATES, Template


def main():
    data=json.loads((HERE/'author-data.json').read_text(encoding='utf-8'))
    a=data['authors'][0]
    template=Template(TEMPLATES/'mnn-example.docx')
    template.clear()
    template.p('УДК [указать]',source=0,size=24,first=0)
    template.p('В. Д. Рукавишников',source=1,size=24,bold=True,italic=True,align='right',first=0)
    template.p(a['email'],source=2,size=24,align='right',first=0)
    template.p('(научный руководитель — [степень, должность, ФИО])',source=3,size=24,align='right',first=0)
    template.p(a['institution_ru'],source=4,size=24,align='right',first=0)
    template.p(a['institute_ru']+', '+a['city_ru'],source=4,size=24,align='right',first=0)
    template.p('',source=6,size=24,first=0)
    template.p('[НАЗВАНИЕ СТАТЬИ]',source=7,size=24,bold=True,align='center',first=0)
    template.p('',source=9,size=24,first=0)
    for title in ['Актуальность.','Цель работы.','Задачи исследования.','Методы исследования.','Результаты.','Выводы.']:
        template.p(title+' [Авторский текст]',source=10,size=24)
    template.p('',source=33,size=24,first=0)
    template.p('ЛИТЕРАТУРА:',source=34,size=24,bold=True,first=0)
    for i in range(1,6):
        template.p(str(i)+'. [Библиографическая запись]',source=35,size=24)
    output=HERE/'mnn-2026-author-template.docx'
    template.save(output)
    with ZipFile(TEMPLATES/'mnn-example.docx') as z:
        source={n:z.read(n) for n in z.namelist()}
    with ZipFile(output) as z:
        changed=[n for n in z.namelist() if z.read(n)!=source[n]]
    assert set(changed)=={'word/document.xml','docProps/core.xml'}
    audit={'purpose':'Author-populated blank, not a submission manuscript',
           'scientific_body':'Placeholders only; author must supply own text',
           'template_sha256':hashlib.sha256((TEMPLATES/'mnn-example.docx').read_bytes()).hexdigest(),
           'output_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
           'modified_parts':changed}
    (HERE/'mnn-template-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(output)


if __name__=='__main__':main()
