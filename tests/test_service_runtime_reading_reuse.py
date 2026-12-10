"""Reading the same paper twice in one project must not re-pay for the same LLM calls."""
from test_reading_context import read_both
from research_knowledge.service_runtime import _reusable_context, _reusable_deep


def test_an_existing_valid_context_is_reused_for_the_same_paper(tmp_path):
    s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
    reused=_reusable_context(s,'P-context-fixture')
    assert reused is not None and reused[0]['id']==cr['id']


def test_a_different_paper_has_nothing_to_reuse(tmp_path):
    s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
    assert _reusable_context(s,'P-some-other-paper') is None
    assert _reusable_deep(s,'P-some-other-paper',cr['id']) is None


def test_an_existing_valid_deep_reading_is_reused_for_the_same_context(tmp_path):
    s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
    reused=_reusable_deep(s,'P-context-fixture',cr['id'])
    assert reused is not None
    record,bundle=reused
    assert record['id']==dr['id'] and bundle['id']==b['id']


def test_a_deep_reading_tied_to_a_different_context_is_not_reused(tmp_path):
    """A deep reading is bound to the reading_goal/context it was produced from; reuse must
    not recycle one anchored to some other (even if also valid) context record."""
    s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
    assert _reusable_deep(s,'P-context-fixture','PC-does-not-exist') is None


def test_a_stale_context_is_not_reused(tmp_path):
    """If the paper's own extracted text changed since the reading, checked_context raises;
    _reusable_context must treat that as nothing to reuse, not propagate the error."""
    s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
    paper=s.get('paper','P-context-fixture')
    paper['total_text_chars']+=1;s.put('paper',paper)
    es=[e for e in s.all('evidence') if e['paper_id']=='P-context-fixture']
    e=es[0];e['text']=e['text']+' changed';s.put('evidence',e)
    assert _reusable_context(s,'P-context-fixture') is None
