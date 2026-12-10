"""Metadata-only streaming checkpoints. No retries, prompt logging or billing guesses."""
from time import perf_counter
from .store import now


class StreamInterruptedError(RuntimeError):
    pass


class StreamDeadlineError(TimeoutError):
    pass


PROGRESS_FIELDS = {'transport', 'started_at', 'first_event_at', 'last_event_at',
                   'last_event_type', 'event_count', 'output_characters', 'state',
                   'elapsed_seconds', 'event_deadline_seconds', 'socket_timeout_seconds',
                   'timeout_note'}


def safe_progress(progress):
    return {k: v for k, v in progress.items() if k in PROGRESS_FIELDS and
            isinstance(v, (str, int, float, bool, type(None)))}


def bind_progress(provider, store, call):
    """Persist an in-flight call without accepting any partial analysis as knowledge."""
    previous = getattr(provider, 'progress_callback', None)
    def checkpoint():
        metadata = getattr(provider, 'last_metadata', {})
        for k in ('response_id', 'response_model', 'provider_request_id', 'response_status', 'service_tier'):
            if isinstance(metadata.get(k), str):
                call[k] = metadata[k]
        from .telemetry import normalize_usage, estimate_cost
        raw_usage = getattr(provider, 'last_usage', {})
        if raw_usage:
            call['usage'] = normalize_usage(raw_usage)
            call['cost'] = estimate_cost(call['usage'], call.get('response_model'), service_tier=call.get('service_tier'))
        call['transport_progress'] = safe_progress(metadata.get('transport_progress', {}))
        store.put('usage', call)
    provider.progress_callback = checkpoint
    def restore():
        provider.progress_callback = previous
    return restore


def stream_response(provider, params):
    start = perf_counter()
    deadline = getattr(provider, 'stream_deadline_seconds', 600)
    progress = {'transport': 'responses_sse', 'started_at': now(), 'first_event_at': None,
                'last_event_at': None, 'last_event_type': None, 'event_count': 0,
                'output_characters': 0, 'state': 'connecting', 'elapsed_seconds': 0,
                'event_deadline_seconds': deadline, 'socket_timeout_seconds': 120,
                'timeout_note': 'Deadline checked on received events; socket timeout bounds idle I/O. Host suspension can delay both. Client close does not prove server cancellation or zero billing.'}
    provider.last_metadata['transport_progress'] = progress
    last_saved = start
    def emit():
        callback = getattr(provider, 'progress_callback', None)
        if callback:
            callback()
    emit()
    try:
        with provider.client.responses.create(**params, stream=True) as stream:
            request_id = getattr(getattr(stream, 'response', None), 'headers', {}).get('x-request-id')
            if isinstance(request_id, str):
                provider.last_metadata['provider_request_id'] = request_id
            for event in stream:
                clock = perf_counter()
                kind = getattr(event, 'type', '')
                progress.update(last_event_at=now(), last_event_type=kind,
                                event_count=progress['event_count'] + 1,
                                state='receiving', elapsed_seconds=round(clock-start, 6))
                progress['first_event_at'] = progress['first_event_at'] or progress['last_event_at']
                response = getattr(event, 'response', None)
                if response is not None:
                    for key, attr in (('response_id','id'), ('response_model','model'),
                                      ('response_status','status'), ('service_tier','service_tier')):
                        value = getattr(response, attr, None)
                        if isinstance(value, str):
                            provider.last_metadata[key] = value
                    if getattr(response, 'usage', None) is not None:
                        provider.last_usage = response.usage.model_dump()
                if kind == 'response.output_text.delta':
                    progress['output_characters'] += len(getattr(event, 'delta', ''))
                terminal = kind in {'response.completed', 'response.failed', 'response.incomplete', 'error'}
                if terminal or progress['event_count'] == 1 or clock-last_saved >= 2:
                    emit();last_saved = clock
                if clock-start > deadline:
                    raise StreamDeadlineError('Event deadline exceeded; no automatic retry')
                if kind == 'response.completed':
                    if response is None or getattr(response, 'status', None) != 'completed':
                        raise StreamInterruptedError('Missing completed response')
                    progress['state'] = 'completed';emit()
                    return response
                if terminal:
                    raise StreamInterruptedError('Response did not complete')
            raise StreamInterruptedError('Stream ended without a completed response')
    except BaseException:
        progress.update(state='interrupted', elapsed_seconds=round(perf_counter()-start, 6))
        emit()
        raise
