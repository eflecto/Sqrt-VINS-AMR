import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';
let b=await fs.readFile('C:/Users/Sosun/Downloads/Sirius Project — правки.pptx');
let p=await PresentationFile.importPptx(new FileBlob(b,'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
for(let i of [4,5,6,10,21,23]) {let slide=p.slides.items[i];let img=await p.export({slide,format:'png',scale:1});await fs.writeFile(`work/presentation-edit/after-${i+1}.png`,new Uint8Array(await img.arrayBuffer()));console.log(i+1,JSON.stringify(await slide.export({format:'layout'})));}

