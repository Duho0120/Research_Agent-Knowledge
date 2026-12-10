"""Citation checking must tolerate a quote that spans the artificial boundary between two
sequentially-extracted blocks: a mid-word split with no visual separator at all, a block
filtered out of the model's offered evidence pool (e.g. a short list-item label classified
as 'fragment'), and either direction (the model may anchor its citation on the block before
or the block after the split)."""
from research_knowledge.reading_context import _lookahead_lookup
from research_knowledge.insights import exact_basis


def _block(idx, text, **extra):
    return {'id': f'E-paper-{idx:05d}', 'page': 1, 'text': text, **extra}


def test_a_quote_spanning_into_the_very_next_block_is_tolerated():
    es = [_block(1, 'We implemented three strategies. \n'), _block(2, '1) Cost-sensitive learning:')]
    lookup = _lookahead_lookup(es)
    exact_basis({'evidence_id': 'E-paper-00001', 'quote': 'three strategies. 1) Cost-sensitive learning:'}, lookup)


def test_a_mid_word_split_with_no_separator_at_all_is_tolerated():
    # Real extraction sometimes cuts a block boundary mid-word, with nothing (not even a
    # hyphen) marking the split: "...poor prediction accuracy\nfor th" | "e minority class".
    es = [_block(1, 'poor prediction accuracy\nfor th'), _block(2, 'e minority class (Huang et al., 2016).')]
    lookup = _lookahead_lookup(es)
    exact_basis({'evidence_id': 'E-paper-00001', 'quote': 'poor prediction accuracy\nfor the minority class'}, lookup)


def test_a_quote_anchored_on_the_later_half_of_a_mid_word_split_is_also_tolerated():
    # The model may anchor its citation on the second block instead of the first; the
    # lookup must extend backwards too, not only forwards.
    es = [_block(1, 'poor prediction accuracy\nfor th'), _block(2, 'e minority class (Huang et al., 2016).')]
    lookup = _lookahead_lookup(es)
    exact_basis({'evidence_id': 'E-paper-00002', 'quote': 'for the minority class (Huang et al., 2016)'}, lookup)


def test_the_continuation_block_can_come_from_a_broader_neighbor_pool_excluded_from_es():
    anchor = _block(1, 'We implemented three strategies. \n')
    fragment = _block(2, '1) Cost-sensitive learning:', role='fragment')
    es = [anchor]  # the fragment-role block was filtered out of the model's offered evidence
    lookup = _lookahead_lookup(es, neighbors=[anchor, fragment])
    exact_basis({'evidence_id': 'E-paper-00001', 'quote': 'three strategies. 1) Cost-sensitive learning:'}, lookup)


def test_a_non_consecutive_block_is_never_pulled_in():
    es = [_block(1, 'We implemented three strategies.'), _block(5, 'Unrelated later paragraph.')]
    lookup = _lookahead_lookup(es)
    assert lookup['E-paper-00001']['text'] == 'We implemented three strategies.'


def test_single_block_quotes_are_unaffected():
    es = [_block(1, 'We implemented three strategies.'), _block(2, '1) Cost-sensitive learning:')]
    lookup = _lookahead_lookup(es)
    exact_basis({'evidence_id': 'E-paper-00001', 'quote': 'We implemented three strategies'}, lookup)
