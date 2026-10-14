"""Finish Phase 0 from the preserved source and measured live inventory."""
import hashlib
import json
from pathlib import Path
import zipfile
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json


def main():
    root = Path.cwd()
    destination = root / 'experiments/v3'
    value = json.loads((destination / 'experiment-declaration.json').read_text())
    claimed = value.pop('hash')
    if claimed != digest(value):
        raise ValueError('declaration checksum mismatch')
    report = json.loads((root / 'runs/adaptive_v3_multi/workload-verification.json').read_text())
    registry = json.loads((root / 'runs/adaptive_v3_multi/capabilities.json').read_text())
    if not report['passed'] or not registry['passed']:
        raise ValueError('live inventory and workload checks must pass')
    archive = destination / 'pre-v3-checkout.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != value['provenance']['snapshot_sha256']:
        raise ValueError('preserved source archive changed')
    with zipfile.ZipFile(archive) as snapshot:
        sources = {str(Path(name).relative_to('src/rca_investigation')): digest(snapshot.read(name).decode('utf-8'))
                   for name in snapshot.namelist() if name.startswith('src/rca_investigation/') and name.endswith('.py')}
    # Derive the old identity from the actual snapshot, never a checkout that
    # may already be receiving new code while the large artifact index runs.
    value['provenance']['pre_v3_runtime_hash'] = digest(sources)
    value['provenance']['docker_image_ids'] = report['container_images']
    value['provenance']['live_inventory_status'] = 'verified'
    value['provenance']['v3_registry_hash'] = registry['hash']
    value['shipping_scope'] = 'service_availability_only'
    value['hash'] = digest(value)
    final = destination / 'experiment-declaration-final.json'
    if final.exists() and json.loads(final.read_text()) != value:
        raise ValueError('final declaration is immutable')
    atomic_json(final, value)
    status = json.loads((root / 'runs/adaptive_v3_multi/phase-status.json').read_text())
    status.update(declaration_hash=value['hash'], declaration_path=str(final.relative_to(root)),
                  completed_phases=[0], phase_0='complete', blockers=[])
    atomic_json(root / 'runs/adaptive_v3_multi/phase-status.json', status)
    print(json.dumps({'passed': True, 'declaration_hash': value['hash'], 'old_runtime_hash': digest(sources)}))


if __name__ == '__main__':
    main()
