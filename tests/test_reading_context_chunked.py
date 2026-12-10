"""Chunked (map-reduce) whole-paper context reading. Structural fixtures only; no network."""
import json
from pathlib import Path
import pytest
from research_knowledge.store import Store, digest
from research_knowledge import reading_context as rc
from research_knowledge.paper_budget import PaperBudget, PolicyProvider
from conftest import qualify_fixture_source


class ChunkModel:
    model = 'gpt-5.5'; max_output_tokens = 2400
    last_metadata = {'response_model': 'gpt-5.5', 'service_tier': 'default'}; last_usage = {}

    def __init__(self, mutation=None):
        self.calls = []; self.mutation = mutation

    def json_call(self, **kw):
        self.calls.append(kw)
        p = json.loads(kw['content'][0]['text'])
        cite = lambda e: {'evidence_id': e['id'], 'quote': e['text']}
        if 'excerpt_index' in p:
            es = p['paper_evidence']
            o = {'findings': [{'aspect': e['section'], 'summary': 'Chunk finding for ' + e['section'], 'citations': [cite(e)]} for e in es],
                 'chunk_scope_note': 'Excerpt ' + str(p['excerpt_index']) + ' of ' + str(p['excerpt_count'])}
        elif 'paper_evidence' in p:
            es = p['paper_evidence']
            o = {'aspects': [{'aspect': a, 'status': 'supported', 'summary': 'Direct single-call finding for ' + a,
                               'citations': [cite(next(e for e in es if e['section'] == a))]} for a in rc.ASPECTS],
                 'main_argument': 'Synthetic mechanism read in one call', 'assessment': 'sufficient_context',
                 'blocking_gaps': [], 'unreviewed_scope': 'Fixture only'}
        elif 'candidate_findings' in p:
            found = {f['aspect']: f for f in p['candidate_findings']}
            o = {'aspects': [{'aspect': a, 'status': 'supported' if a in found else 'not_found',
                               'summary': found[a]['summary'] if a in found else 'Not discussed',
                               'citations': found[a]['citations'] if a in found else []} for a in rc.ASPECTS],
                 'main_argument': 'Synthetic mechanism assembled from chunked excerpts',
                 'assessment': 'sufficient_context', 'blocking_gaps': [], 'unreviewed_scope': 'Fixture only'}
        else:
            raise AssertionError('Unexpected chunked-reading payload shape')
        if self.mutation: self.mutation(p, o)
        self.last_usage = {'input_tokens': 50, 'output_tokens': 50, 'total_tokens': 100, 'input_tokens_details': {'cached_tokens': 0}}
        return o, self.last_usage


def seed(root, n_blocks=6, mutation=None, max_input_bytes=200000):
    s = Store(Path(root) / 'store'); ledger = Store(Path(root) / 'ledger')
    m = ChunkModel(mutation)
    provider = PolicyProvider(m, PaperBudget('fixture:chunked', ledger=ledger), max_input_bytes=max_input_bytes)
    paper = {'id': 'P-chunk-fixture', 'sha256': digest(b'chunk-fixture'), 'filename': 'synthetic.pdf', 'original': 'originals/synthetic.pdf',
             'page_count': n_blocks, 'pages': [{'page': i + 1, 'text_status': 'native', 'ocr_status': 'not_needed'} for i in range(n_blocks)],
             'status': 'extracted_unverified', 'total_text_chars': 0, 'indexed_text_chars': 0, 'warnings': []}
    aspects = list(rc.ASPECTS)
    es = []
    for i in range(n_blocks):
        aspect = aspects[i % len(aspects)]
        es.append({'id': 'E-%02d' % i, 'paper_id': paper['id'], 'kind': 'text', 'page': i + 1, 'section': aspect,
                   'bbox': [0, 0, 100, 100], 'text': aspect + ' block ' + str(i) + ': a sufficiently long synthetic sentence for exact-quote matching.',
                   'method': 'native', 'quality': 'synthetic_fixture', 'asset': None})
    paper['total_text_chars'] = sum(len(e['text']) for e in es); paper['indexed_text_chars'] = paper['total_text_chars']
    s.save_paper(paper, es)
    qualify_fixture_source(s, paper['id'])
    c = {'project_id': 'chunked-fixture', 'round_id': 'r1', 'experiment_id': 'chunked-fixture-exp', 'question': 'chunked reading question',
         'objective': 'Synthetic task improvement', 'problem': 'Synthetic evidence gap', 'constraints': ['No actual training or API calls'],
         'experiment_spec': {'metric': 'fixture-metric'}, 'context_type': 'synthetic_fixture'}
    cp = rc.prepare_context(s, paper_id=paper['id'], context=c, operation_id=provider.budget.key)
    return s, c, cp, m, provider


def request_factory(s, cp, origin='user'):
    return lambda: rc.request_reading(s, cp['id'], kind='reading_context_packet', origin=origin,
                                       intent='Synthetic trusted-user approval; no real external calls' if origin == 'user' else None)


def test_chunking_splits_evidence_in_page_order():
    es = [{'id': 'E-%d' % i, 'text': 'x' * 40} for i in range(5)]
    chunks = rc._chunk_text_evidence(es, max_chunk_bytes=400)
    assert len(chunks) > 1
    flattened = [e['id'] for chunk in chunks for e in chunk]
    assert flattened == [e['id'] for e in es]


def test_chunked_read_matches_single_call_shape_and_covers_every_aspect(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, 'CONTEXT_CHUNK_TARGET_BYTES', 400)
    s, c, cp, m, p = seed(tmp_path)
    result = rc.run_context_reading_chunked(s, cp['id'], request_factory=request_factory(s, cp), provider=p)
    assert result['status'] == 'context_mapped_unverified'
    assert result['output']['assessment'] == 'sufficient_context'
    assert {a['aspect'] for a in result['output']['aspects']} == set(rc.ASPECTS)
    assert all(a['status'] == 'supported' for a in result['output']['aspects'])
    map_calls = [x for x in m.calls if 'excerpt_index' in json.loads(x['content'][0]['text'])]
    reduce_calls = [x for x in m.calls if 'candidate_findings' in json.loads(x['content'][0]['text'])]
    assert len(map_calls) >= 2 and len(reduce_calls) == 1
    # checked_context must accept this result exactly like a direct single-call read.
    rc.checked_context(s, result['id'])


def test_read_context_dispatches_to_chunked_path_only_when_oversized(tmp_path, monkeypatch):
    s, c, cp, m, p = seed(tmp_path, max_input_bytes=200000)
    small = rc.read_context(s, cp['id'], request_factory=request_factory(s, cp), provider=p)
    assert small['status'] == 'context_mapped_unverified'
    assert not any('excerpt_index' in json.loads(x['content'][0]['text']) for x in m.calls)

    monkeypatch.setattr(rc, 'CONTEXT_CHUNK_TARGET_BYTES', 400)
    s2, c2, cp2, m2, p2 = seed(tmp_path, max_input_bytes=6500)
    single_call_size = rc._context_single_call_bytes(s2, cp2['id'])
    assert single_call_size > p2.max_input_bytes, 'fixture no longer forces the chunked path; adjust max_input_bytes'
    big = rc.read_context(s2, cp2['id'], request_factory=request_factory(s2, cp2), provider=p2)
    assert big['status'] == 'context_mapped_unverified'
    assert any('excerpt_index' in json.loads(x['content'][0]['text']) for x in m2.calls)


def test_invented_quote_in_a_map_chunk_is_rejected(tmp_path):
    def mutate(p, o):
        if 'excerpt_index' in p:
            o['findings'][0]['citations'][0]['quote'] = 'A sentence that was never in any supplied evidence block.'
    s, c, cp, m, p = seed(tmp_path, mutation=mutate)
    result = rc.run_context_reading_chunked(s, cp['id'], request_factory=request_factory(s, cp), provider=p)
    assert result['status'] == 'reading_failed'


def test_too_many_chunks_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, 'CONTEXT_CHUNK_TARGET_BYTES', 10)
    s, c, cp, m, p = seed(tmp_path, n_blocks=60)
    with pytest.raises(ValueError):
        rc.run_context_reading_chunked(s, cp['id'], request_factory=request_factory(s, cp), provider=p)
