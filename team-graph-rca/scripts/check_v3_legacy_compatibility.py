"""Run old fixture workflows from the preserved source and unchanged core lock."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import zipfile
from rca_investigation.comparison_v3 import file_hash
from rca_investigation.dataset import atomic_json


def main():
    declaration = json.loads(Path('experiments/v3/experiment-declaration-final.json').read_text())
    archive = Path('experiments/v3/pre-v3-checkout.zip')
    if file_hash(archive) != declaration['provenance']['snapshot_sha256']:
        raise ValueError('preserved legacy checkout changed')
    root = Path('runs/adaptive_v3_multi/legacy-compatibility').resolve()
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        if hashlib.sha256(source.read('uv.lock')).hexdigest() != file_hash('uv.lock'):
            raise ValueError('core lock differs from preserved legacy lock')
        for name in source.namelist():
            parts = PurePosixPath(name)
            if parts.is_absolute() or '..' in parts.parts: raise ValueError('unsafe preserved source path')
            if name.startswith('src/rca_investigation/') and name.endswith(('.py', '.json')):
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                content = source.read(name)
                if path.exists() and path.read_bytes() != content: raise ValueError('materialized legacy source changed')
                if not path.exists(): path.write_bytes(content)
    environment = {**os.environ, 'PYTHONPATH': str(root/'src')}
    expected = declaration['provenance']['pre_v3_runtime_hash']
    command = [sys.executable, '-c', 'from rca_investigation.train import runtime_hash; import sys; assert runtime_hash()==sys.argv[1]', expected]
    subprocess.run(command, check=True, env=environment)
    report = {'passed': False, 'runtime_hash': expected, 'core_lock_sha256': file_hash('uv.lock'),
              'reserved_comparisons_rerun': False, 'workflows': {}}
    for name in ('validate-fixtures', 'validate-adaptive-fixtures'):
        destination = root/(name+'.json')
        with (root/(name+'.log')).open('w', encoding='utf-8') as log:
            value = subprocess.run([sys.executable, '-m', 'rca_investigation.cli', name, '--output', str(destination)],
                                   env=environment, stdout=log, stderr=subprocess.STDOUT)
        if value.returncode: raise RuntimeError(f'preserved legacy workflow {name} failed')
        if not json.loads(destination.read_text())['passed']: raise ValueError('legacy fixture gate failed')
        report['workflows'][name] = file_hash(destination)
    report['passed'] = True
    atomic_json(root/'report.json', report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__': raise SystemExit(main())
