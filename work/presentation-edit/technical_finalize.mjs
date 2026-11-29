import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root='C:/Users/Sosun/OneDrive/Desktop/Sirius Robot';
const skill='C:/Users/Sosun/.codex/plugins/cache/openai-primary-runtime/presentations/26.1123.11515/skills/presentations';
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies';
process.env.RUNTIME_NODE_MODULES=runtime+'/node/node_modules';
const {finalizePresentation}=await import(pathToFileURL(skill+'/container_tools/artifact_tool_utils.mjs').href);
for(const lang of ['RU','EN']){
 const name=`Sirius Project ${lang} technical v3.pptx`;
 const result=await finalizePresentation({
  workspaceDir:root,candidatePath:root+'/work/presentation-edit/'+name,
  finalPath:root+`/docs/architecture/presentations/2026-11-27-technical/Sirius Project ${lang} detailed.pptx`,
  pythonExecutable:runtime+'/python/python.exe',
  integrityValidatorPath:skill+'/container_tools/inspect_presentation_package_integrity.py',
  layoutValidatorPath:skill+'/container_tools/inspect_presentation_layout_geometry.py',
  layoutArgs:['--expected-slide-size-emu','9144000,5143500','--validate-heading-fit'],
  fontPolicy:{basis:'user_request',families:['Montserrat']},
  verifyArtifactToolImport:true,
  receiptPath:root+`/work/presentation-edit/detailed-${lang}-validation.json`,
 });
 console.log(lang,JSON.stringify(result));
}
