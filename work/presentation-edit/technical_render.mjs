import fs from 'node:fs/promises';
import {FileBlob,PresentationFile} from '@oai/artifact-tool';
const here='C:/Users/Sosun/OneDrive/Desktop/Sirius Robot/work/presentation-edit';
await fs.mkdir(here+'/technical-previews',{recursive:true});
for(const lang of ['RU','EN']){
 const p=await PresentationFile.importPptx(new FileBlob(await fs.readFile(here+`/Sirius Project ${lang} technical v3.pptx`),'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
 for(let i=0;i<p.slides.items.length;i++){
  const png=await p.export({slide:p.slides.items[i],format:'png',scale:1});
  await fs.writeFile(here+`/technical-previews/${lang}-${String(i+1).padStart(2,'0')}.png`,new Uint8Array(await png.arrayBuffer()));
 }
 console.log(lang,p.slides.items.length,'rendered');
}
