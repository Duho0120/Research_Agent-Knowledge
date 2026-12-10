"""The figures_tables safety gate must narrow candidates to the caption's own figure, not its whole page."""
from research_knowledge.store import Store
from research_knowledge.service_runtime import _match_visual_citations


def _evidence(store, id, *, page, bbox, asset=None, superseded=False):
    store.put('evidence', {'id': id, 'paper_id': 'P-1', 'page': page, 'bbox': bbox,
                            'asset': asset, 'superseded': superseded})


def test_matches_the_nearest_figure_and_ignores_other_assets_on_the_busy_page(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-caption-1', page=3, bbox=[36, 386, 149, 393])
    _evidence(store, 'E-fig-near', page=3, bbox=[36, 330, 200, 345], asset='x/figure-00038.png')
    _evidence(store, 'E-fig-far', page=3, bbox=[36, 120, 200, 140], asset='x/figure-00034.png')
    _evidence(store, 'E-eq-1', page=3, bbox=[36, 480, 200, 495], asset='x/equation-00043.png')
    _evidence(store, 'E-eq-2', page=3, bbox=[36, 550, 200, 565], asset='x/equation-00046.png')

    matched = _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-caption-1'}])

    assert matched == ['E-fig-near']


def test_two_citations_resolve_to_their_own_nearest_figure(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-cap-a', page=2, bbox=[297, 519, 520, 534])
    _evidence(store, 'E-fig-a', page=2, bbox=[297, 470, 520, 500], asset='x/figure-00025.png')
    _evidence(store, 'E-cap-b', page=4, bbox=[297, 510, 491, 517])
    _evidence(store, 'E-fig-b', page=4, bbox=[297, 420, 491, 450], asset='x/figure-00065.png')
    _evidence(store, 'E-other-fig', page=4, bbox=[36, 120, 200, 140], asset='x/figure-00059.png')

    matched = _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-cap-a'}, {'evidence_id': 'E-cap-b'}])

    assert matched == ['E-fig-a', 'E-fig-b']


def test_unresolved_when_two_candidates_are_nearly_equidistant_from_the_caption(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-caption', page=1, bbox=[100, 300, 200, 310])
    _evidence(store, 'E-fig-left', page=1, bbox=[100, 280, 200, 295], asset='x/figure-00001.png')
    _evidence(store, 'E-fig-right', page=1, bbox=[100, 315, 200, 330], asset='x/figure-00002.png')

    assert _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-caption'}]) is None


def test_unresolved_when_the_only_assets_on_the_page_are_equations(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-caption', page=5, bbox=[36, 237, 277, 273])
    _evidence(store, 'E-eq', page=5, bbox=[36, 488, 277, 500], asset='x/equation-00048.png')

    assert _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-caption'}]) is None


def test_superseded_assets_are_never_matched(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-caption', page=1, bbox=[100, 300, 200, 310])
    _evidence(store, 'E-fig-old', page=1, bbox=[100, 290, 200, 305], asset='x/figure-00001.png', superseded=True)

    assert _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-caption'}]) is None


def test_a_sub_region_nested_inside_the_figure_does_not_make_it_ambiguous(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-caption', page=5, bbox=[195, 377, 416, 387])
    _evidence(store, 'E-fig', page=5, bbox=[0, 57, 612, 387], asset='x/figure-00082.png')
    _evidence(store, 'E-inset', page=5, bbox=[200, 202, 418, 343], asset='x/table-00089.png')

    assert _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-caption'}]) == ['E-fig']


def test_one_unresolvable_citation_does_not_block_the_others_in_the_same_batch(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-cap-fig', page=5, bbox=[36, 386, 149, 393])
    _evidence(store, 'E-fig', page=5, bbox=[36, 330, 200, 345], asset='x/figure-00038.png')
    _evidence(store, 'E-cap-table', page=12, bbox=[72, 72, 540, 105])

    matched = _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-cap-fig'}, {'evidence_id': 'E-cap-table'}])

    assert matched == ['E-fig']


def test_all_citations_unresolvable_still_returns_none(tmp_path):
    store = Store(tmp_path)
    _evidence(store, 'E-cap-table', page=12, bbox=[72, 72, 540, 105])

    assert _match_visual_citations(store, 'P-1', [{'evidence_id': 'E-cap-table'}]) is None
