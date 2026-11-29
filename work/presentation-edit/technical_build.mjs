import fs from 'node:fs/promises';
import {Presentation,PresentationFile} from '@oai/artifact-tool';
const root='C:/Users/Sosun/OneDrive/Desktop/Sirius Robot';
const here=root+'/work/presentation-edit';
const content=JSON.parse(await fs.readFile(here+'/technical-content.json','utf8'));
const font='Montserrat';
const colors={teal:'#00AA9D',dark:'#173B43',light:'#ECF7F5',line:'#B7D9D5'};
function text(slide,value,x,y,w,h,size=20,color=colors.dark,bold=false){
 const a=slide.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 a.text=value;a.text.style={typeface:font,fontSize:size,color,bold};return a;
}
for(const [lang,l] of [['RU',0],['EN',1]]){
 const p=Presentation.create({slideSize:{width:960,height:540}});
 for(const [i,s] of content.entries()){
  const slide=p.slides.add();slide.background.fill='#FFFFFF';
  // Header text is composited with the original deck's untouched template.
  text(slide,s.title[l],38,32,610,62,s.title[l].length>47?24:27,'#FFFFFF',true);
  const leadH=49;
  text(slide,s.lead[l],40,99,880,leadH,18,colors.dark,true);
  let top=99+leadH+5;
  if(s.formula){
   text(slide,s.formula[l],40,top,880,40,s.formula[l].length>78?20:23,colors.teal,true);
   top+=47;
  }
  const values=[s.headers[l],...s.rows[l]];
  const height=512-top;
  const tbl=slide.tables.add({rows:values.length,columns:values[0].length,left:40,top,width:880,height,columnWidths:s.widths,values});
  tbl.borders.assign({fill:colors.line,width:0.65,style:'solid'});
  tbl.cells.block({row:0,column:0,rowCount:values.length,columnCount:values[0].length}).assign({
   textStyle:{typeface:font,fontSize:values.length>=9?15.2:16,color:colors.dark},
   margins:{left:9,right:9,top:3,bottom:3},anchor:'center',
  });
  for(let r=0;r<values.length;r++){
   for(let c=0;c<values[0].length;c++){
    const cell=tbl.getCell(r,c);
    cell.fill=r===0?colors.teal:(r%2? '#FFFFFF':colors.light);
    cell.text.style={typeface:font,fontSize:r===0?16:(values.length>=9?15.2:16),color:r===0?'#FFFFFF':colors.dark,bold:r===0||c===1};
   }
  }
  slide.speakerNotes.text=[
   'Sirius project technical expansion. Evidence and provenance:',
   ...s.sources.map(x=>root+'/'+x),
   s.key==='plus'?'++ denotes the project architecture, not a separately published upstream version. Numerical modification and replay are distinct experiments.':'',
   ['qr','precision'].includes(s.key)?'The local QR increment is validated on matched matrices. The publication reports mixed end-to-end trajectory outcomes across 14 archival recordings, and the modification was rejected for operational deployment after that regression. QR and precision were changed jointly. Cholesky in FP64 also matched the reference closely on the selected input.':'',
   ['metrics','protocol'].includes(s.key)?'The 25-frame identity audit is sparse manual review, not full-frame identity ground truth. Frame coverage is not detection accuracy. Tuning and evaluation used the same recording. Latency excludes computing VIO and encoding video.':'',
   s.key==='mask'?'Masking is the architectural extension. use_mask is false in the saved profile. No live dynamic-mask integration is claimed.':'',
   s.key==='prior'?'Key names init_lambda and lambda_decay in grouped rows expand to init_grav_opt_init_lambda and init_grav_opt_lambda_decay. Coefficients are quoted without asserting variances or standard deviations.':'',
   s.key==='coordinates'?'The replay uses a camera-derived forward/left basis. A calibrated chassis base_link transform is not claimed.':'',
  ].filter(Boolean).join('\n');
 }
 await (await PresentationFile.exportPptx(p)).save(here+`/technical-${lang}-content.pptx`);
 console.log(lang,p.slides.items.length,'exported');
}
