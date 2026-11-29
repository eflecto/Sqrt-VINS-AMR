import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';
let b=await fs.readFile('C:/Users/Sosun/Downloads/Sirius Project — правки.pptx');
let p=await PresentationFile.importPptx(new FileBlob(b,'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
for(let i=0;i<p.slides.items.length;i++){let x=await p.export({slide:p.slides.items[i],format:'png',scale:0.65});await fs.writeFile(`work/presentation-edit/all-${i+1}.png`,new Uint8Array(await x.arrayBuffer()));}
