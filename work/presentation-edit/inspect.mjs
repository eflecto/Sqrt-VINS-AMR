import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from '@oai/artifact-tool';
let b=await fs.readFile('C:/Users/Sosun/Downloads/Sirius Project.pptx');
let p=await PresentationFile.importPptx(new FileBlob(b,'application/vnd.openxmlformats-officedocument.presentationml.presentation'));
console.log('slides',p.slides.items.length);
console.log(JSON.stringify(await p.inspect({kind:'slide',maxChars:6000})));
