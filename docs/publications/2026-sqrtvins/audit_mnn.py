"""Record mechanical layout checks; visual and scientific reviews remain separate."""
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from pypdf import PdfReader

from build_papers import HERE, TEMPLATES, NS, W


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    docx = HERE/'mnn-2026-sqrtvins-draft.docx'
    pdf = HERE/'mnn-2026-sqrtvins-draft.pdf'
    md = HERE/'mnn-manuscript.md'
    with ZipFile(docx) as z:
        xml = E.fromstring(z.read('word/document.xml'))
    with ZipFile(TEMPLATES/'mnn-example.docx') as z:
        source = E.fromstring(z.read('word/document.xml'))
    sect = xml.find('w:body/w:sectPr', NS)
    source_sect = source.find('w:body/w:sectPr', NS)
    assert E.tostring(sect) == E.tostring(source_sect)
    sizes = set(xml.xpath('//w:rPr/w:sz/@w:val', namespaces=NS))
    assert sizes == {'24'}, sizes
    for space in xml.findall('.//w:pPr/w:spacing', NS):
        assert space.get('{'+W+'}before') == '0'
        assert space.get('{'+W+'}after') == '0'
        assert space.get('{'+W+'}line') == '240'
    assert len(xml.findall('.//m:oMath', NS)) == 3
    assert len(xml.findall('.//w:tbl', NS)) == 1
    # Every indexed or powered expression must retain its actual base.
    for node in xml.xpath('//m:sSub|//m:sSup', namespaces=NS):
        assert node.find('m:e', NS) is not None
        assert len(node.find('m:e', NS)) > 0
    raw = md.read_text(encoding='utf-8')
    refs = raw.split('## ЛИТЕРАТУРА')[1]
    assert len(re.findall(r'^\d+\. ', refs, re.M)) == 5
    cited = []
    for group in re.findall(r'\[([1-5](?:,\s*[1-5])*)\]', raw.split('## ЛИТЕРАТУРА')[0]):
        for item in re.findall(r'\d+', group):
            if int(item) not in cited:
                cited.append(int(item))
    assert cited == [1, 2, 3, 4, 5], cited
    reader = PdfReader(pdf)
    assert 2 <= len(reader.pages) <= 3, len(reader.pages)
    page_summary = []
    for i, page in enumerate(reader.pages):
        page_text = page.extract_text()
        page_summary.append({'page':i+1, 'size_points':list(map(float, page.mediabox[2:])),
                             'text_characters':len(page_text)})
    report = {
        'date':'2026-11-23',
        'docx_sha256':sha(docx), 'pdf_sha256':sha(pdf), 'manuscript_sha256':sha(md),
        'page_count':len(reader.pages), 'pages':page_summary,
        'retained_template_section_identical':True,
        'body_and_equation_font_points':12,
        'single_line_spacing_and_zero_paragraph_spacing':True,
        'equations':3, 'tables':1, 'references':5, 'first_citation_order':cited,
        'mathematical_bases_nonempty':True,
        'visual_review_record':'reviews/mnn-final-review.md (separate independent review)',
        'human_final_edit_confirmed':False, 'supervisor_metadata_complete':False,
        'submission_performed':False,
    }
    (HERE/'mnn-layout-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
