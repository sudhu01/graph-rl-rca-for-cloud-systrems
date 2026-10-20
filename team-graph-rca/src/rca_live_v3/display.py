"""Readable controller output; machine records remain in the event journal."""
def render(kind,payload):
    if kind=='probe':
        return f"Probe {payload['action']}: {payload['response']}. Credits {payload['credits']}/10. Choice {payload['decision_latency_ms']:.2f} ms."
    if kind=='diagnosis':
        d=payload['decision']
        roots=', '.join(d['cause_ids']) or 'healthy'
        return f"Diagnosis: {roots if d['decision_type']=='DIAGNOSE' else 'DEFER'}. Confidence {d['confidence']:.1%}. Probes {payload['probes']}."
    if kind=='result':
        return f"Run {payload['status']}. Agent repair: {payload.get('agent_repair',False)}. Recovery verified: {payload.get('health',{}).get('confirmed',False)}."
    return str(payload.get('message',kind))
