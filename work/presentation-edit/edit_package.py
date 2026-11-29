from pathlib import Path
import copy
import zipfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
SOURCE = Path(r'C:\Users\Sosun\Downloads\Sirius Project.pptx')
OUT = Path(r'C:\Users\Sosun\Downloads\Sirius Project — правки.pptx')
P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
N = {'p': P, 'a': A, 'r': R}
for prefix, namespace in [('p',P),('a',A),('r',R)]:
    ET.register_namespace(prefix, namespace)

with zipfile.ZipFile(SOURCE) as z:
    content = {item.filename: z.read(item.filename) for item in z.infolist()}

def load(name): return ET.fromstring(content[name])
def save(name, root): content[name] = ET.tostring(root, encoding='utf-8', xml_declaration=True)

def swap_image(slide, rid, asset, name):
    relname = f'ppt/slides/_rels/slide{slide}.xml.rels'
    rels = load(relname)
    relation = next(x for x in rels if x.get('Id') == rid)
    relation.set('Target', '../media/' + name)
    content['ppt/media/' + name] = (HERE / asset).read_bytes()
    save(relname, rels)

swap_image(5, 'rId4', '../../docs/architecture/figures/sirius-ros-current.png', 'sirius-ros-20261126.png')
swap_image(6, 'rId4', 'graph-bright.png', 'sirius-g105-bright.png')
swap_image(7, 'rId3', 'our-frame.png', 'sirius-own-frame.png')
swap_image(24, 'rId4', '../../docs/architecture/figures/sirius-sqrtvins-path-bv.png', 'sirius-solution.png')

# Clear image crop inherited from the previous illustrations.
for slide, shape_id in [(5,'181'),(7,'199'),(24,'451')]:
    name=f'ppt/slides/slide{slide}.xml'
    root=load(name)
    pic=next(x for x in root.findall('.//p:pic',N)
             if x.find('p:nvPicPr/p:cNvPr',N).get('id') == shape_id)
    fill=pic.find('p:blipFill',N)
    crop=fill.find('a:srcRect',N)
    if crop is not None: fill.remove(crop)
    if slide == 5:
        transform=pic.find('p:spPr/a:xfrm',N)
        transform.find('a:off',N).attrib.update(x='760000',y='1050000')
        transform.find('a:ext',N).attrib.update(cx='7624000',cy='4060000')
    if slide == 7:
        for shape in root.findall('.//p:sp',N):
            props=shape.find('p:nvSpPr/p:cNvPr',N)
            if props is not None and props.get('id') == '208':
                text=shape.find('.//a:t',N)
                text.text=('В работе предлагается архитектура √VINS++ для следования робота по пути проводника на ARM64. '
                           'Для динамических сцен предусмотрено исключение визуальных признаков внутри областей людей. '
                           'Оценка позы камеры используется для переноса последовательных стереонаблюдений проводника '
                           'в единую систему координат и восстановления его пути. Для повышения численной устойчивости '
                           'первого шага инициализации предлагается решение расширенной задачи наименьших квадратов '
                           'методом QR-разложения в двойной точности. Маскирование и полный контур следования требуют проверки.')
    save(name,root)

name='ppt/slides/slide24.xml'
root=load(name)
tree=root.find('.//p:spTree',N)
requirements=ET.fromstring(f'''<p:sp xmlns:p="{P}" xmlns:a="{A}">
  <p:nvSpPr><p:cNvPr id="650" name="Требования к системе"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
  <p:spPr><a:xfrm><a:off x="400000" y="4660000"/><a:ext cx="8400000" cy="350000"/></a:xfrm>
  <a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr>
  <p:txBody><a:bodyPr wrap="square"/><a:lstStyle/><a:p><a:pPr algn="ctr"/><a:r>
  <a:rPr lang="ru-RU" sz="1050" b="1"><a:solidFill><a:srgbClr val="007B75"/></a:solidFill><a:latin typeface="Montserrat"/></a:rPr>
  <a:t>Требования: ARM64 · устойчивый захват цели · восстановление пути · численная устойчивость</a:t>
  </a:r><a:endParaRPr lang="ru-RU"/></a:p></p:txBody></p:sp>''')
tree.append(requirements)
save(name,root)

name='ppt/slides/slide11.xml'
root=load(name)
for colour in root.findall('.//a:srgbClr',N):
    if colour.get('val') == '007B75': colour.set('val','00A99E')
for shape in root.findall('.//p:sp',N):
    properties=shape.find('p:nvSpPr/p:cNvPr',N)
    if properties is None: continue
    if properties.get('id') == '276':
        runs=shape.findall('.//a:t',N)
        if runs: runs[0].text='√VINS отдельно: запас 13–15 мс'
    if properties.get('id') == '301':
        runs=shape.findall('.//a:t',N)
        if runs:
            runs[0].text='Задержки отдельных этапов измерены раздельно'
            for node in runs[1:]: node.text=''
        for style in shape.findall('.//a:rPr',N): style.set('sz','1700')
    if properties.get('id') == '302':
        runs=shape.findall('.//a:t',N)
        if runs:
            runs[0].text='3,93 мс — петлевой тест Pi и USB–UART; общая задержка управления требует отдельного измерения'
            for node in runs[1:]: node.text=''
save(name,root)

# Add subtle light rings behind the original four portrait objects.
name='ppt/slides/slide22.xml'
root=load(name)
tree=root.find('.//p:spTree',N)
first_photo=next(i for i,x in enumerate(tree) if x.tag == f'{{{P}}}pic' and
                 x.find('p:nvPicPr/p:cNvPr',N).get('id') == '427')
photo_positions=[(467250,1615925,1723500,1723500),(2455175,1615925,1723500,1723500),
                 (4443100,1517075,1786200,1921200),(6782575,1517075,1786200,1921200)]
for i,(x,y,w,h) in enumerate(photo_positions):
    ring=ET.fromstring(f'''<p:sp xmlns:p="{P}" xmlns:a="{A}">
      <p:nvSpPr><p:cNvPr id="{600+i}" name="Рамка портрета {i+1}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
      <p:spPr><a:xfrm><a:off x="{x-55000}" y="{y-55000}"/><a:ext cx="{w+110000}" cy="{h+110000}"/></a:xfrm>
      <a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="DDF5F2"/></a:solidFill>
      <a:ln w="18000"><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:ln></p:spPr></p:sp>''')
    tree.insert(first_photo+i,ring)
save(name,root)

with zipfile.ZipFile(OUT,'w',zipfile.ZIP_DEFLATED) as z:
    for path,data in content.items(): z.writestr(path,data)
with zipfile.ZipFile(OUT) as z:
    assert z.testzip() is None
    assert len([n for n in z.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml')]) == 24
print(OUT)
