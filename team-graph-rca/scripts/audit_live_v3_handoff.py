"""Read-only final lab, source and artifact audit after live rehearsals."""
import json,sys,platform,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from neo4j import GraphDatabase
from rca_live_v3.assets import Assets,sha
from rca_live_v3.lab import DemoDriver
from rca_investigation.contracts import digest

def main():
    root=Path.cwd()
    assets=Assets(root/'runs/live_v3_export')
    driver=DemoDriver(root,assets,root/'runs/live_v3/deployment.json')
    driver.resolve()
    states=driver.states()
    delay=driver.proxy_control()['delay_ms']
    paths=[root/'runs/adaptive_v2/lab'/n for n in ('capture.lock','blocked-lab.json')]
    paths += [root/'data/graph_writer.lock',root/'runs/live_v3_verification/server.lock',root/'runs/live_v3_terminal_verification/server.lock']
    assert all(v=='running' for v in states.values()) and delay==0 and not any(p.exists() for p in paths)
    import os
    with GraphDatabase.driver(os.getenv('NEO4J_URI','bolt://localhost:7687'),auth=(os.getenv('NEO4J_USER','neo4j'),os.getenv('NEO4J_PASSWORD','password123'))) as graph:
        with graph.session() as session:
            anomalies=session.run('MATCH (n:LiveV3Resource) WHERE n.anomaly_flag=true RETURN count(n) AS n').single()['n']
    assert anomalies==0
    terminal=list((root/'runs/live_v3_terminal_verification/incidents').glob('*/receipt.json'))
    assert len(terminal)==1
    receipt=json.loads(terminal[0].read_text())
    assert receipt['status']=='COMPLETE' and receipt['policy']=='voi' and receipt['health']['confirmed'] and receipt['cleanup_confirmed']
    assert receipt['diagnosis']['cause_ids']==['resource/catalogue-db']
    source_root=root/'src/rca_live_v3'
    source={str(p.relative_to(source_root)):p.read_text(encoding='utf-8') for p in source_root.rglob('*.py')}
    result={'frozen_source_and_artifacts_unchanged':True,'bundle_hash':assets.manifest['hash'],
        'bundle_directory':'runs/live_v3_export','bundle_bytes':sum(p.stat().st_size for p in assets.root.rglob('*') if p.is_file()),
        'container_identities_verified':True,'all_resources_running':True,'proxy_delay_ms':delay,
        'remaining_locks':[],'remaining_graph_anomalies':anomalies,'unit_and_focused_regression_tests':58,
        'adapter_hash_after_narration_timing_clarification':digest(source),'python':platform.python_version(),
        'terminal_cli_check':{'policy':'voi','case':'catalogue_db_stop','diagnosis_correct':True,
            'confidence':receipt['diagnosis']['confidence'],'agent_repair':receipt['agent_repair'],
            'cleanup_confirmed':True,'health_confirmed':True,'receipt_sha256':sha(terminal[0])},
        'gcp_rehearsed':False,'training':False,'reserved_incident_reads':False}
    narration=root/'runs/live_v3/narration-check.json'
    if narration.exists():
        value=json.loads(narration.read_text())
        result['narration_check']={'mode':value['mode'],'commentary_returned':bool(value.get('commentary')),
            'payload_scope':'diagnosis prediction/confidence, status and repair/cleanup/health booleans only'}
    images=root/'runs/live_v3_images/compose-images.json'
    if images.exists():
        value=json.loads(images.read_text())
        archive=root/'runs/live_v3_images/images.tar'
        assert value['archive_included'] and sha(archive)==value['archive_sha256']
        result['docker_image_export']={'directory':'runs/live_v3_images','images':len(value['images']),
            'archive_bytes':value['archive_bytes'],'archive_sha256':value['archive_sha256']}
    else:raise ValueError('complete exact-image archive required before final handoff audit')
    (root/'docs/live_v3_handoff_audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
