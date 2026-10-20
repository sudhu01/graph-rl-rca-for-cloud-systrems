"""Audit engineering receipts and write a concise live-adapter result report."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rca_investigation.schedule_v3 import SCENARIOS
from rca_investigation.contracts import digest
from rca_investigation.contracts_v2 import decode_record
from rca_investigation.catalogue import catalogue_hash
from rca_live_v3.assets import Assets,POLICIES

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,default=Path('runs/live_v3_verification/verification.json'))
    p.add_argument('--output',type=Path,default=Path('docs/live_v3_verification.json'))
    args=p.parse_args()
    source=json.loads(args.input.read_text())
    if not source['complete'] or set(source['checks'])!=set(SCENARIOS):raise ValueError('all eleven scenario checks required')
    assets=Assets('runs/live_v3_export')
    if assets.manifest['hash']!=source['bundle_hash']:raise ValueError('bundle changed')
    cases=[]
    methods={name:{'correct':0,'credits':0,'probes':0,'choices_ms':[]} for name in POLICIES}
    for case,check in source['checks'].items():
        path=Path(check['receipt'])
        receipt=json.loads(path.read_text())
        public=decode_record(json.loads((path.parent/'public.json').read_text()),'public')
        packets=[decode_record(v,'packet') for v in json.loads((path.parent/'responses.json').read_text())]
        specs={s.action_id:s for s in assets.specs}
        public.validate_context(assets.topology,assets.specs)
        for packet in packets:packet.validate_context(specs[packet.action_id],public)
        assert receipt['status']=='COMPLETE' and receipt['health']['confirmed'] and receipt['health']['consecutive_groups']==5
        assert all(v['passed'] for v in receipt['effect_checks'].values())
        assert set(check['policies'])==set(POLICIES)
        truth=sorted(c for c,_ in SCENARIOS[case])
        for name,outcome in check['policies'].items():
            assert outcome['credits']<=10 and outcome['probes']<=5
            assert len(outcome['packets'])==outcome['probes']
            evidence={digest(packet) for packet in outcome['packets']}
            assert set(outcome['decision']['evidence_ids'])==evidence
            d=outcome['decision']
            correct=d['decision_type']=='DIAGNOSE' and sorted(d['cause_ids'])==truth
            methods[name]['correct']+=correct
            methods[name]['credits']+=outcome['credits']
            methods[name]['probes']+=outcome['probes']
            methods[name]['choices_ms'] += [r['decision_latency_ms'] for r in outcome['trace']]
        d=receipt['diagnosis']
        cases.append({'case':case,'diagnosis':d,'diagnosis_correct':d['decision_type']=='DIAGNOSE' and sorted(d['cause_ids'])==truth,
            'agent_repair':receipt['agent_repair'],'cleanup_confirmed':receipt['cleanup_confirmed'],
            'diagnosis_seconds':receipt['diagnosis_seconds'],'verified_recovery_seconds':receipt['verified_recovery_seconds'],
            'adapter_hash':receipt['adapter_hash'],'receipt_sha256':__import__('hashlib').sha256(path.read_bytes()).hexdigest()})
    n=len(cases)
    summaries={name:{'correct':v['correct'],'cases':n,'accuracy':v['correct']/n,'mean_credits':v['credits']/n,
        'mean_probes':v['probes']/n,'mean_choice_ms':sum(v['choices_ms'])/len(v['choices_ms'])} for name,v in methods.items()}
    failures=[]
    for path in args.input.parent.glob('incidents/*/receipt.json'):
        value=json.loads(path.read_text())
        if value['status']!='COMPLETE':
            failures.append({'case':value['case'],'status':value['status'],'error_type':value.get('error_type'),
                'cleanup_confirmed':value.get('cleanup_confirmed',False),'adapter_hash':value.get('adapter_hash')})
    report={'protocol':'live_v3_window120_r1','all_cases_completed':True,'physical_primary':'dqn','fresh_physical_cases':n,
        'shadow_policy_evaluations':n*len(POLICIES),'bundle_hash':source['bundle_hash'],'cases':cases,'shadow_summaries':summaries,
        'training':False,'reserved_reads':False,'benchmark_equivalent':False,'gcp_rehearsed':False,
        'prior_failed_engineering_attempts':failures,
        'limits':'One fresh physical case per condition. Shadow comparisons use the same observed windows after recovery. Only the selected live primary can claim an actual agent repair. Incorrect, partial or low-confidence diagnoses trigger injector cleanup.'}
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    lines=['# V3 live adapter verification','','These are local engineering checks, not a new reserved benchmark. No policy was trained or tuned.','',
        '| Scenario | Live DQN correct | Agent repair | Recovery verified at, seconds |','| --- | --- | --- | ---: |']
    for row in cases:lines.append(f"| {row['case']} | {row['diagnosis_correct']} | {row['agent_repair']} | {row['verified_recovery_seconds']:.1f} |")
    lines+=['','Every run passed five consecutive auth, checkout and shipping availability checks. Injector cleanup is separate from agent-directed repair. The healthy control needs no repair.','',
        '| Shadow policy | Correct / 11 | Average probes | Average credits | Mean choice, ms |','| --- | ---: | ---: | ---: | ---: |']
    for name,s in summaries.items():lines.append(f"| {name} | {s['correct']} / {n} | {s['mean_probes']:.2f} | {s['mean_credits']:.2f} | {s['mean_choice_ms']:.2f} |")
    lines+=['','Each shadow policy investigated the same fresh public windows after recovery. This does not establish live repair for every policy/scenario pair. Model confidence is not calibrated accuracy. The GCP VM still needs its own rehearsal.','']
    if failures:
        lines+=['An earlier healthy engineering attempt failed at the graph packet checksum boundary. The adapter used a nonexistent packet hash attribute. The corrected adapter uses the canonical packet digest. That failed receipt, source snapshot and successful recovery checks remain preserved. No classifier or policy weights changed.','']
    args.output.with_suffix('.md').write_text('\n'.join(lines))
    print(json.dumps({'cases':n,'primary_correct':sum(c['diagnosis_correct'] for c in cases),'agent_repairs':sum(c['agent_repair'] for c in cases),'output':str(args.output)}))
if __name__=='__main__':main()
