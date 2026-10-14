"""Current-source full regression and all synthetic learner references before sealing."""
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic
import xml.etree.ElementTree as ET
from rca_investigation.train import runtime_hash
from rca_investigation.dataset import atomic_json
from rca_investigation.comparison_v3 import environment_identity, file_hash


def main():
    environment = environment_identity()
    source = runtime_hash()
    root = Path('runs/adaptive_v3_multi/software-validation') / source
    root.mkdir(parents=True, exist_ok=True)
    proof = {'passed': False, 'runtime_hash': source, 'environment': environment,
        'scripts': {str(p): file_hash(p) for p in map(Path, ('scripts/run_v3_phases.py', 'scripts/audit_v3_completion.py', 'scripts/report_v3_benchmark.py', 'scripts/validate_v3_learners.py', 'scripts/check_v3_legacy_compatibility.py', 'scripts/validate_v3_software.py'))}}
    started = monotonic()
    # Keep nested fixture paths below the Windows path limit in this OneDrive checkout.
    commands = [([sys.executable, '-m', 'pytest', '-q', '--basetemp', '.pytest-v3-software-' + source[:12], '--junitxml', str(root/'pytest.xml')], 'regression'),
                ([sys.executable, 'scripts/validate_v3_learners.py', '--output', str(root/'learners')], 'synthetic-learners'),
                ([sys.executable, 'scripts/check_v3_legacy_compatibility.py'], 'legacy-compatibility')]
    try:
        for command, name in commands:
            if source != runtime_hash(): raise ValueError('source changed during verification')
            with (root / (name + '.log')).open('w', encoding='utf-8') as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode: raise RuntimeError(f'{name} failed; inspect {root / (name + ".log")}')
            print(json.dumps({'stage': name, 'passed': True}), flush=True)
        tests = ET.parse(root/'pytest.xml').getroot()
        proof['regression'] = {key: sum(int(s.get(key, 0)) for s in tests.iter('testsuite')) for key in ('tests', 'failures', 'errors', 'skipped')}
        learners = json.loads((root/'learners/report.json').read_text())
        if not learners['passed'] or len(learners['learners']) != 24: raise ValueError('all 24 synthetic learner references required')
        proof['learner_report_sha256'] = file_hash(root/'learners/report.json')
        proof['learner_report'] = str(root/'learners/report.json')
        if source != runtime_hash(): raise ValueError('source changed during verification')
        if any(file_hash(p) != expected for p, expected in proof['scripts'].items()):
            raise ValueError('phase/audit/validation scripts changed during verification')
        proof['passed'] = True
    except (ValueError, RuntimeError, OSError) as exc:
        proof['error'] = str(exc)
    proof['elapsed_seconds'] = monotonic()-started
    atomic_json('runs/adaptive_v3_multi/software-validation.json', proof)
    print(json.dumps(proof, indent=2))
    return 0 if proof['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
