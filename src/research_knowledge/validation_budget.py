"""Pre-call brakes, not a tokenizer or a promise of a hard monetary cap."""
from .store import dump
from .telemetry import usage_report


def check_budget(store, *, max_calls, stop_after_tokens):
    report=usage_report(store)
    if report['provider_calls']>=max_calls:raise ValueError('Validation call limit reached')
    if any(report['missing_usage_calls'][f] for f in ('input_tokens','output_tokens','total_tokens')):
        raise ValueError('Missing usage prevents another paid call')
    if report['known_token_subtotals']['total_tokens']>=stop_after_tokens:
        raise ValueError('Cumulative token stop threshold reached; no next call')
    return report


class BoundedProvider:
    """Delegates provider telemetry; rejects oversized input without truncating it."""
    def __init__(self,provider,*,max_input_bytes):
        self.provider=provider;self.max_input_bytes=max_input_bytes
    def __getattr__(self,name):return getattr(self.provider,name)
    @property
    def progress_callback(self):return getattr(self.provider,"progress_callback",None)
    @progress_callback.setter
    def progress_callback(self,value):self.provider.progress_callback=value
    def preflight(self,**kwargs):
        size=len(dump(kwargs).encode('utf-8'))
        if size>self.max_input_bytes:raise ValueError('Validation input exceeds approved byte limit; no truncation or call')
        return size
    def json_call(self,**kwargs):
        self.preflight(**kwargs)
        return self.provider.json_call(**kwargs)
