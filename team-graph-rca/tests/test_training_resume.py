import json
from pathlib import Path
import subprocess
import sys
import pytest


@pytest.mark.parametrize('method',['expected-sarsa','two-step-sarsa'])
def test_actual_cli_resume_matches_uninterrupted(tmp_path,method):
    def run(folder,*extra):
        result=subprocess.run([sys.executable,'-c','from rca_investigation.cli import main; raise SystemExit(main())',
            'train-fixture','--name','perfect','--episodes','500','--policy',method,'--run-dir',str(folder),
            '--output',str(folder/'report.json'),*extra],capture_output=True,text=True,timeout=60)
        assert result.returncode==0,result.stdout+result.stderr
    full,split=tmp_path/'full',tmp_path/'split'
    run(full)
    run(split,'--stop-after','137')
    checkpoint=json.loads((split/'latest.json').read_text())
    assert checkpoint['episode']==137
    run(split,'--resume')
    def algorithm_state(path):
        state = json.loads(path.read_text())
        resources = state.pop('resources')
        assert resources['active_seconds'] > 0 and resources['process_peak_resident_bytes'] > 0
        for metric in state['metrics']:
            metric.pop('resources')
        return state
    assert algorithm_state(full/'latest.json') == algorithm_state(split/'latest.json')
    assert json.loads((full/'best.json').read_text())==json.loads((split/'best.json').read_text())
    result=subprocess.run([sys.executable,'-c','from rca_investigation.cli import main; raise SystemExit(main())',
        'train-fixture','--name','perfect','--episodes','501','--policy',method,'--run-dir',str(split),
        '--resume','--output',str(split/'changed.json')],capture_output=True,text=True,timeout=20)
    assert result.returncode==1 and 'changed' in result.stdout
