from queue import Queue
from types import SimpleNamespace
import pytest
from rca_investigation.backends.container_stats_v3 import StreamingStatsCollector


def collector():
    return StreamingStatsCollector({'payment': {'container_id': 'exact-id',
        'memory_limit_bytes': 128 * 1024**2, 'cpu_quota_cores': .5}})


def row(**changes):
    return {'ID': 'exact-id', 'CPUPerc': '42.5%', 'MemUsage': '32MiB / 128MiB', **changes}


def test_live_limits_and_stopped_stats_are_distinct():
    stream = collector()
    result = stream.decode(row())
    assert result['availability'] == 'OK' and result['cpu_percent'] == 42.5
    assert result['quota_cores'] == .5 and result['memory_bytes'] == 32 * 1024**2
    assert stream.decode(row(CPUPerc='0%', MemUsage='0B / 0B'))['availability'] == 'NO_DATA'
    with pytest.raises(ValueError, match='identity'): stream.decode(row(ID='replacement-id'))
    with pytest.raises(ValueError, match='limit'): stream.decode(row(MemUsage='32MiB / 256MiB'))


def test_stream_errors_cannot_be_hidden_by_a_full_queue():
    stream = collector()
    stream.queue = Queue(maxsize=1)
    stream.queue.put(stream.decode(row()))
    stream.error = ValueError('sample overflow or invalid sample')
    stream.process = SimpleNamespace(poll=lambda: None)
    with pytest.raises(RuntimeError, match='collection failed'): stream.poll()
    stream.error = None
    assert len(stream.poll()) == 1
    stream.process = SimpleNamespace(poll=lambda: 0)
    with pytest.raises(RuntimeError, match='exited'): stream.poll()
