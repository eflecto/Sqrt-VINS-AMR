"""Package the reviewed MNN draft and unchanged first-step reproduction artifacts."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    names = [
        'mnn-2026-sqrtvins-draft.docx', 'mnn-2026-sqrtvins-draft.pdf',
        'mnn-manuscript.md', 'reproduce_first_step.py',
        'requirements-reproduction.txt', 'verification-first-step.json',
        'reviews/mnn-final-review.md', 'licenses/GPL-3.0.txt',
    ]
    files = {name: HERE/name for name in names}
    files['README.md'] = HERE/'mnn-package-readme.md'
    for path in sorted((HERE/'evidence').rglob('*')):
        if path.is_file():
            files[path.relative_to(HERE).as_posix()] = path
    manifest = {name: sha(path) for name, path in files.items()}
    target = HERE/'mnn-2026-sqrtvins-draft-package.zip'
    with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
        for name, path in files.items():
            archive.write(path, name)
        archive.writestr('package-manifest.sha256.json', json.dumps(manifest, indent=2)+'\n')
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        for name, digest in manifest.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
    # The independently tested numerical payload must be identical to the IT package.
    checked = []
    with ZipFile(HERE/'it-standard-2026-sqrtvins-package.zip') as previous, ZipFile(target) as new:
        for name in manifest:
            if name.startswith(('evidence/', 'licenses/')) or name in [
                'reproduce_first_step.py', 'requirements-reproduction.txt', 'verification-first-step.json',
            ]:
                assert previous.read(name) == new.read(name), name
                checked.append(name)
    report = {
        'archive': target.name, 'sha256': sha(target),
        'files': len(manifest)+1, 'size_bytes': target.stat().st_size,
        'all_embedded_checksums_verified': True,
        'unchanged_previously_tested_numerical_payload_files': checked,
        'contains_full_flight_dataset': False,
        'submission_ready': False,
        'pending': ['Final human authorship/editing', 'Supervisor metadata',
                    'Final authorship', 'Signed originality report'],
    }
    (HERE/'mnn-package-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k != 'unchanged_previously_tested_numerical_payload_files'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
