"""Build the MNN author-review draft in the retained official DOCX template."""
from copy import deepcopy
import hashlib
import json
import re
from zipfile import ZipFile
from lxml import etree as E

from build_papers import (
    HERE, TEMPLATES, Template, NS, W, el, prop, text_run, expr, sup,
    sub, matrix, norm, frac,
)


def equation(template, number, content):
    p = template.p('', source=10, size=24, align='center', first=0)
    prop(p.find('w:pPr', NS), 'keepNext', 1)
    om = el('m:oMath')
    om.extend(expr(content))
    # Shared math constructors default to the IT template's 10 pt. MNN is 12 pt.
    for sz in om.findall('.//w:sz', NS):
        sz.set('{'+W+'}val', '24')
    p.append(om)
    p.append(text_run('   ('+str(number)+')', size=24))


def table(template, rows):
    widths = [6800, 2838]  # 170 mm text area; same as retained section geometry.
    tbl = el('w:tbl')
    pr = el('w:tblPr')
    pr.append(el('w:tblW', w=sum(widths), type='dxa'))
    pr.append(el('w:tblLayout', type='fixed'))
    borders = el('w:tblBorders')
    for side in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
        borders.append(el('w:'+side, val='single', sz='4', color='000000'))
    pr.append(borders)
    margins = el('w:tblCellMar')
    for side in ['top', 'bottom', 'left', 'right']:
        margins.append(el('w:'+side, w='20' if side in ['top', 'bottom'] else '75', type='dxa'))
    pr.append(margins)
    tbl.append(pr)
    grid = el('w:tblGrid')
    for width in widths:
        grid.append(el('w:gridCol', w=width))
    tbl.append(grid)
    for ri, row in enumerate(rows):
        tr = el('w:tr')
        trp = el('w:trPr')
        trp.append(el('w:cantSplit'))
        if ri == 0:
            trp.append(el('w:tblHeader'))
        tr.append(trp)
        for ci, (value, width) in enumerate(zip(row, widths)):
            cell = el('w:tc')
            cp = el('w:tcPr')
            cp.append(el('w:tcW', w=width, type='dxa'))
            cp.append(el('w:vAlign', val='center'))
            cell.append(cp)
            p = el('w:p')
            pp = el('w:pPr')
            pp.append(el('w:spacing', before=0, after=0, line=240, lineRule='auto'))
            pp.append(el('w:ind', firstLine=0))
            pp.append(el('w:jc', val='left' if ci == 0 else 'center'))
            if ri < len(rows)-1:
                pp.append(el('w:keepNext', val=1))
            p.append(pp)
            p.append(text_run(value, size=24, bold=ri == 0))
            cell.append(p)
            tr.append(cell)
        tbl.append(tr)
    template.body.append(tbl)


def main():
    raw = (HERE/'mnn-manuscript.md').read_text(encoding='utf-8')
    paragraphs = raw.strip().split('\n\n')
    author_data = json.loads((HERE/'author-data.json').read_text(encoding='utf-8'))
    assert author_data['mnn_ai_policy_clarification'], 'Record reported organizer clarification before drafting'
    t = Template(TEMPLATES/'mnn-example.docx')
    t.clear()
    t.p(paragraphs[1], source=0, size=24, first=0)
    t.p(paragraphs[2], source=1, size=24, bold=True, italic=True, align='right', first=0)
    for value, source in zip(paragraphs[3:7], [2, 3, 4, 4]):
        t.p(value, source=source, size=24, align='right', first=0)
    t.p('', source=6, size=24, first=0)
    t.p(paragraphs[0].removeprefix('# ').upper(), source=7, size=24, bold=True, align='center', first=0, keep=True)
    t.p('', source=9, size=24, first=0, keep=True)
    eq = {
        1: ['P=', sup('U', 'T'), 'U,  A=H', sup('U', 'T'), ',  S=I+A', sup('A', 'T'), ',  δx=', sup('U', 'T'), sup('A', 'T'), sup('S', '−1'), 'r.'],
        2: [sub('y', '*'), '=', sub('arg min', 'y'), sup(norm([matrix('A', 'I'), 'y−', matrix('r', '0')]), '2'), ',   δx=', sup('U', 'T'), sub('y', '*'), '.'],
        3: [sub('e', 'x'), '=', frac(norm(['δx−', sub('δx', 'QR64')]), norm(sub('δx', 'QR64'))), ','],
    }
    bib = False
    for paragraph in paragraphs[7:]:
        if paragraph.startswith('$$'):
            number = int(re.search(r'\\tag\{(\d+)\}', paragraph).group(1))
            equation(t, number, eq[number])
        elif paragraph.startswith('|'):
            rows = [[v.strip() for v in line.strip('|').split('|')]
                    for line in paragraph.splitlines() if not re.match(r'^\|[-:| ]+\|$', line)]
            table(t, rows)
        elif paragraph.startswith('Таблица '):
            t.p(paragraph, source=10, size=24, first=0, keep=True)
        elif paragraph.startswith('## ЛИТЕРАТУРА'):
            bib = True
            t.p('', source=33, size=24, first=0, keep=True)
            t.p('ЛИТЕРАТУРА:', source=34, size=24, bold=True, align='center', first=0, keep=True)
        elif bib:
            for line in paragraph.splitlines():
                p = t.p(line, source=35, size=24)
                prop(p.find('w:pPr', NS), 'keepLines', 1)
        else:
            t.p(paragraph, source=10, size=24)
    # Preserve the actual template geometry and paragraph rhythm; no font reduction.
    for p in t.body.findall('.//w:p', NS):
        pp = p.find('w:pPr', NS)
        if pp is None:
            pp = el('w:pPr'); p.insert(0, pp)
        spacing = pp.find('w:spacing', NS)
        if spacing is None:
            spacing = el('w:spacing'); pp.append(spacing)
        for k, value in {'before':'0', 'after':'0', 'line':'240', 'lineRule':'auto'}.items():
            spacing.set('{'+W+'}'+k, value)
    output = HERE/'mnn-2026-sqrtvins-draft.docx'
    t.save(output)
    with ZipFile(TEMPLATES/'mnn-example.docx') as z:
        source = {n:z.read(n) for n in z.namelist()}
    with ZipFile(output) as z:
        changed = [n for n in z.namelist() if z.read(n) != source[n]]
    assert set(changed) == {'word/document.xml', 'docProps/core.xml'}
    assert E.tostring(t.body.find('w:sectPr', NS)) == E.tostring(t.section)
    all_sizes = sorted(set(t.tree.xpath('//w:sz/@w:val', namespaces=NS)))
    assert all_sizes == ['24'], all_sizes
    audit = {
        'status':'Draft for final human authorship/editing; supervisor metadata pending',
        'policy_basis':'User-reported organizer clarification dated 2026-11-23, not independently verified',
        'template_sha256':hashlib.sha256((TEMPLATES/'mnn-example.docx').read_bytes()).hexdigest(),
        'docx_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
        'manuscript_sha256':hashlib.sha256((HERE/'mnn-manuscript.md').read_bytes()).hexdigest(),
        'modified_parts':changed,
        'font_points':12, 'line_spacing':'single', 'paragraph_spacing_points':0,
        'equations':3, 'tables':1, 'figures':0, 'bibliography_count':5,
        'supervisor_placeholder':True,
        'human_final_edit_confirmed':False,
        'rendered_pages':None,
    }
    (HERE/'mnn-build-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(output)


if __name__ == '__main__':
    main()
