import fs from 'node:fs/promises';
import {FileBlob,PresentationFile} from '@oai/artifact-tool';
const base='C:/Users/Sosun/OneDrive/Desktop/Sirius Robot/work/presentation-edit';
const p=await PresentationFile.importPptx(new FileBlob(await fs.readFile(base+'/Sirius Project RU technical v3.pptx'),'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
for(const n of [11,28,33]){
 const image=await p.export({slide:p.slides.items[n-1],format:'png',scale:1});
 await fs.writeFile(base+`/technical-previews/RU-${String(n).padStart(2,'0')}.png`,new Uint8Array(await image.arrayBuffer()));
}
