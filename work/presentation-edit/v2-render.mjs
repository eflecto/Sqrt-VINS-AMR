import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';
for(let lang of ['RU','EN']) {
 let p=await PresentationFile.importPptx(new FileBlob(await fs.readFile(`C:/Users/Sosun/Downloads/Sirius Project ${lang} v2.pptx`),'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
 console.log(lang,p.slides.items.length);
 for(let i=0;i<p.slides.items.length;i++){let x=await p.export({slide:p.slides.items[i],format:'png',scale:0.65});await fs.writeFile(`work/presentation-edit/v2-${lang}-${i+1}.png`,new Uint8Array(await x.arrayBuffer()));}
}

