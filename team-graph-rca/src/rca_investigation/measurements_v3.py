"""Lossless v3 analysis projection of repeated Docker stream messages."""
from .contracts import canonical, timestamp


def unique_stats(raw):
    """Collapse identical messages without altering raw artifacts or timestamps.

    Different observations sharing a source identity and instant are ambiguous
    and remain an error. Coverage and window validation still run downstream.
    """
    seen, rows = {}, []
    for row in raw.get('stats', []):
        key = (row['resource_id'], row['container_id'], timestamp(row['sample_time']))
        encoded = canonical(row)
        if key in seen:
            if seen[key] != encoded:
                raise ValueError('conflicting v3 stats samples share one timestamp')
            continue
        seen[key] = encoded
        rows.append(row)
    return {**raw, 'stats': rows}
