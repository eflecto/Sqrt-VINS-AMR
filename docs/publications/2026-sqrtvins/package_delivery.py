"""Assemble the reviewed IT-Standard manuscript and portable numerical supplement."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import hashlib
import json

HERE=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    files={name:HERE/name for name in [
        'it-standard-2026-sqrtvins.docx','it-standard-2026-sqrtvins.pdf',
        'it-standard-manuscript.md','reproduce_first_step.py',
        'requirements-reproduction.txt','verification-first-step.json',
        'reviews/final-review.md','licenses/GPL-3.0.txt']}
    files['README.md']=HERE/'reproduction-readme.md'
    for path in sorted((HERE/'evidence').rglob('*')):
        if path.is_file():files[path.relative_to(HERE).as_posix()]=path
    manifest={name:sha(path) for name,path in files.items()}
    target=HERE/'it-standard-2026-sqrtvins-package.zip'
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for name,path in files.items():archive.write(path,name)
        archive.writestr('package-manifest.sha256.json',json.dumps(manifest,indent=2)+'\n')
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        for name,digest in manifest.items():
            assert hashlib.sha256(archive.read(name)).hexdigest()==digest
    report={'archive':target.name,'sha256':sha(target),'files':len(manifest)+1,
            'size_bytes':target.stat().st_size,'all_embedded_checksums_verified':True,
            'contains_full_flight_dataset':False,'contains_mnn_submission':False}
    (HERE/'package-audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
