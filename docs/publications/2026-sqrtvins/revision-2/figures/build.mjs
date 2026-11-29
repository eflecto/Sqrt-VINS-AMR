import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
import sharp from 'sharp';

const out = path.dirname(fileURLToPath(import.meta.url));
const data = (await fs.readFile(path.join(out, 'plot-data.csv'), 'utf8')).trim().split(/\r?\n/).slice(1).map(row => row.split(',').map(Number));
const w = Workbook.create();
const sheet = w.worksheets.add('Data');
sheet.getRange('A1:C6').values = [['Номер i', 'Сохранённая S (FP32)', 'Пересчёт S (FP64)'], ...data];
sheet.getRange('A8').values = [['Источник: первые пять из 45 собственных значений, NumPy eigvalsh.']];
sheet.getRange('A9').values = [['Данные: arm-original/0-S.txt, 0-H.txt, 0-U.txt.']];
sheet.getRange('A1:C1').format.font.bold = true;
sheet.getRange('A1:A6').format.columnWidth = 13;
sheet.getRange('B1:C6').format.columnWidth = 24;
sheet.getRange('B2:C6').setNumberFormat('0.000000000');
const book = await SpreadsheetFile.exportXlsx(w);
await book.save(path.join(out, 'spectrum-data.xlsx'));

const widths = 520;
const h = 262;
const x = i => 71+(i-1)*95;
const top = 62;
const bottom = 203;
const y = v => top + (1.16-v)*(bottom-top)/(1.16+0.35);
const txt = (px,py,s,style='') => '<text x="'+px+'" y="'+py+'" '+style+'>'+s+'</text>';
let svg = '<svg xmlns="http://www.w3.org/2000/svg" width="'+widths+'" height="'+h+'" viewBox="0 0 '+widths+' '+h+'"><rect width="100%" height="100%" fill="white"/><g font-family="Times New Roman, serif" font-size="16" fill="#111">';
svg += txt(18,55,'λᵢ','font-style="italic" font-size="20"');
svg += '<g stroke="#161616"><path d="M 59 20 H 88" stroke-width="2"/><circle cx="73.5" cy="20" r="3.6"/></g>'+txt(97,25,'Сохранённая S (FP32)');
svg += '<g fill="white" stroke="#474747" stroke-width="1.7"><path d="M 278 20 H 309" stroke-dasharray="6 4"/><rect x="290.1" y="16.5" width="7" height="7"/></g>'+txt(318,25,'Пересчёт S (FP64)');
for (const [v,label] of [[0,'0'],[0.5,'0,5'],[1,'1,0']]) {
  svg += '<path d="M 52 '+y(v)+' H 481" fill="none" stroke="'+(v===0?'#5a5a5a':'#d0d0d0')+'" stroke-width="'+(v===0?1.1:.65)+'"/>'+txt(43,y(v)+5,label,'text-anchor="end"');
}
svg += '<path d="M 52 '+top+' V '+bottom+' H 481" stroke="#181818" stroke-width="1" fill="none"/>';
for (let i=1;i<=5;i++) svg += '<path d="M'+x(i)+' '+bottom+' v5" stroke="#222"/>'+txt(x(i),bottom+22,i,'text-anchor="middle"');
const line = (column,color,dash) => '<polyline points="'+data.map(d=>x(d[0])+','+y(d[column])).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="1.9" '+dash+'/>';
svg += line(1,'#161616','')+line(2,'#474747','stroke-dasharray="6 4"');
// Large hollow squares and smaller filled dots keep coincident points visible.
for(const d of data) svg += '<rect x="'+(x(d[0])-5.5)+'" y="'+(y(d[2])-5.5)+'" width="11" height="11" fill="white" stroke="#474747" stroke-width="1.5"/>';
for(const d of data) svg += '<circle cx="'+x(d[0])+'" cy="'+y(d[1])+'" r="3.35" fill="#151515"/>';
svg += txt(x(1)+15, y(data[0][1])+5,'−0,201','font-size="15"')+txt(264,251,'Номер собственного значения, i','text-anchor="middle"')+'</g></svg>';
await fs.writeFile(path.join(out,'spectrum.svg'), svg);
await sharp(Buffer.from(svg), {density: 480}).png().toFile(path.join(out,'spectrum.png'));
