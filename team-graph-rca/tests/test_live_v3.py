from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import pytest
from rca_live_v3.controller import repair_supported,validate_request,investigate,Controller
from rca_live_v3.graph import ScopedGraph,anomaly
from rca_live_v3.assets import POLICIES,Assets,checked_record
from rca_live_v3.bus import request,pending,server_lock,read_events,emit
from rca_investigation.schedule_v3 import SCENARIOS
from rca_investigation.contracts import digest

def result(causes,packets,confidence=.95,kind='DIAGNOSE'):
    return {'decision':{'cause_ids':causes,'confidence':confidence,'decision_type':kind},'packets':packets}

def packet(action,code,availability='OK'):
    return {'action_id':action,'response_code':code,'availability':availability}

def component(resource,mechanism):
    return {'resource_id':resource,'mechanism':mechanism}

@pytest.mark.parametrize('case',SCENARIOS)
def test_every_declared_scenario_accepted(case):
    for name in POLICIES:
        validate_request({'id':'x','command':'run','case':case,'policy':name})

def test_unknown_case_policy_and_command_rejected():
    for item in ({'command':'run','case':'arbitrary'},{'command':'run','case':'healthy','policy':'ppo'},
                 {'command':'shell','case':'healthy'},{'command':'run','case':'healthy','shell':'docker rm'}):
        with pytest.raises(ValueError): validate_request(item)

@pytest.mark.parametrize('mechanism,action,code',[
    ('container_stopped','status/orders-db/v2','STOPPED'),('cpu_contention','cpu/payment/v2','HIGH'),
    ('memory_pressure','memory/carts/v2','PRESSURE'),('dependency_latency','latency/front-end/v2','SLOW')])
def test_repair_needs_paid_mechanism_evidence(mechanism,action,code):
    resource={'container_stopped':'orders-db','cpu_contention':'payment','memory_pressure':'carts','dependency_latency':'orders'}[mechanism]
    cause='edge/orders/payment' if mechanism=='dependency_latency' else 'resource/'+resource
    components={cause:component(resource,mechanism)}
    good=result([cause],[packet(action,code)])
    assert repair_supported(good,components)
    assert not repair_supported(result([cause],[]),components)
    assert not repair_supported(result([cause],[packet(action,code)],.89),components)
    assert not repair_supported(result([cause],[packet(action,code,'ERROR')]),components)

def test_pair_needs_both_roots_and_both_probes():
    components={'resource/catalogue-db':component('catalogue-db','container_stopped'),
                'resource/payment':component('payment','cpu_contention')}
    packets=[packet('status/catalogue-db/v2','STOPPED'),packet('cpu/payment/v2','HIGH')]
    assert repair_supported(result(list(components),packets),components)
    assert not repair_supported(result(['resource/catalogue-db'],packets),components)
    assert not repair_supported(result(list(components),packets[:1]),components)
    assert not repair_supported(result(list(components),packets,kind='DEFER'),components)
    assert not repair_supported(result([],[]),{})

def test_scoped_queries_do_not_touch_original_graph():
    queries=[]
    class Session:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def run(self,q,p): queries.append(q);return []
    graph=ScopedGraph(SimpleNamespace(session=lambda:Session()))
    graph.query('MATCH (a)-[:CALLS]->(b) RETURN a,b')
    graph.query('MERGE (n {name:$name}) WITH n MATCH (n)-[:CALLS]->(nbr) RETURN nbr')
    assert '(a:LiveV3Resource)' in queries[0] and '(b:LiveV3Resource)' in queries[0]
    assert queries[1].count('n:LiveV3Resource')==1
    assert '(nbr:LiveV3Resource)' in queries[1]

def test_graph_anomalies_are_measurements_not_private_labels():
    assert anomaly(SimpleNamespace(availability='OK',response_code='STOPPED'))=='service_crash'
    assert anomaly(SimpleNamespace(availability='ERROR',response_code='STOPPED')) is None

def test_request_bus_serializes_and_rejects_second_controller(tmp_path):
    identifier=request(tmp_path,'run',case='healthy',policy='dqn')
    assert list(pending(tmp_path))[0][1]['id']==identifier
    with server_lock(tmp_path):
        with pytest.raises(FileExistsError):
            with server_lock(tmp_path):pass
    assert not (tmp_path/'server.lock').exists()

def test_partial_event_is_not_read(tmp_path):
    (tmp_path/'events.jsonl').write_bytes(b'{"kind":"partial"')
    assert read_events(tmp_path,0)==([],0)

def test_checksum_rejects_modified_export_record(tmp_path):
    p=tmp_path/'manifest.json'
    value={'name':'original'}
    value['hash']=digest(value)
    p.write_text(json.dumps(value))
    assert checked_record(p)==value
    value['name']='changed';p.write_text(json.dumps(value))
    with pytest.raises(ValueError):checked_record(p)

def test_partial_pair_repair_never_succeeds():
    components={'resource/catalogue-db':component('catalogue-db','container_stopped'),
                'resource/payment':component('payment','cpu_contention')}
    assert not repair_supported(result(['resource/payment'],[packet('cpu/payment/v2','HIGH')]),components)

def test_failed_collection_still_cleans_every_owned_component(tmp_path,monkeypatch):
    import rca_live_v3.controller as module
    calls=[]
    class Transaction:
        def __init__(self,*args,**kwargs):self.state={'components':[]}
        def inject(self,mechanisms):
            self.state['components']=[{'cause_id':c,'mechanism':m} for c,m in mechanisms]
            return {c:{'resource_id':c.split('/')[1],'mechanism':m} for c,m in mechanisms}
        def recover(self):calls.append('cleanup');return self.state
        def confirm_recovery(self,check):assert check();calls.append('confirmed')
    class Workload:
        def __init__(self,**kwargs):pass
        def prepare(self):pass
        def close(self):calls.append('closed')
    monkeypatch.setattr(module,'FaultTransaction',Transaction)
    monkeypatch.setattr(module,'WorkloadV3',Workload)
    monkeypatch.setattr(module,'settle_states',lambda *args:None)
    def fail(*args,**kwargs):raise RuntimeError('stream failed')
    monkeypatch.setattr(module,'collect_window',fail)
    c=object.__new__(Controller)
    c.output=tmp_path
    c.shared=tmp_path/'shared'
    c.driver=SimpleNamespace(topology=SimpleNamespace(resources=('catalogue-db','payment')))
    c.registry={}
    c.assets=SimpleNamespace(manifest={'hash':'bundle'})
    c.emit=lambda *args:None
    c.health=lambda *args:{'confirmed':True}
    graph=SimpleNamespace(clear=lambda i:calls.append('graph cleared'))
    with pytest.raises(RuntimeError,match='stream failed'):
        c._run({'id':'test','case':'catalogue_db_payment_cpu','policy':'dqn'},graph)
    assert calls==['cleanup','confirmed','graph cleared','closed']
    receipt=json.loads(next(tmp_path.glob('incidents/*/receipt.json')).read_text())
    assert receipt['status']=='FAILED' and receipt['cleanup_confirmed']
    assert not receipt['agent_repair'] and len(receipt['component_cleanup']['components'])==2

def test_healthy_narration_does_not_claim_a_repair():
    from rca_live_v3.narration import summary
    text=summary({'id':'id','status':'COMPLETE','case':'healthy','healthy_control_confirmed':True,
        'health':{'confirmed':True},'diagnosis':{'prediction':'NO_FAULT','confidence':.9}})
    assert 'Healthy control confirmed' in text and 'repair and health checks passed' not in text

def test_failed_narration_handles_missing_diagnosis():
    from rca_live_v3.narration import summary
    assert 'No diagnosis was completed' in summary({'id':'id','status':'FAILED'})

def test_compose_relocation_preserves_only_declared_host_mounts(tmp_path):
    import importlib.util
    spec=importlib.util.spec_from_file_location('prepare_compose',Path(__file__).parents[1]/'scripts/prepare_live_v3_compose.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    compose={'services':{'promtail':{'volumes':[
        {'type':'bind','source':'C:\\owner\\app\\promtail\\config.yml'},
        {'type':'bind','source':'/var/run/docker.sock'}]}}}
    result=module.relocate(compose,'C:\\owner\\app',tmp_path)
    mounts=result['services']['promtail']['volumes']
    assert mounts[0]['source']==str(tmp_path/'promtail/config.yml')
    assert mounts[1]['source']=='/var/run/docker.sock'
    assert compose['services']['promtail']['volumes'][0]['source'].startswith('C:')
    compose['services']['promtail']['volumes'][0]['source']='C:\\outside\\config.yml'
    with pytest.raises(ValueError):module.relocate(compose,'C:\\owner\\app',tmp_path)
