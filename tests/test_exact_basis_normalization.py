"""exact_basis must tolerate cosmetic PDF-extraction artifacts without weakening the
real guarantee: the quote must still be a genuine, contiguous, otherwise-unaltered
substring of the source."""
import pytest
from research_knowledge.insights import exact_basis

SOURCE = ('B. SKELETON EXTRACTION AND NOTATIONS\nSkeleton data is denoted as a set of '
          'joints, where each joint is a vector. The ﬁve-categorical ﬁxed-length tensor '
          'encompasses the conﬁdence score.')
LOOKUP = {'E1': {'text': SOURCE}}


def test_mid_sentence_recasing_of_the_first_word_is_tolerated():
    exact_basis({'evidence_id': 'E1', 'quote': 'skeleton data is denoted as a set of joints'}, LOOKUP)


def test_ligatures_quoted_as_plain_letters_are_tolerated():
    exact_basis({'evidence_id': 'E1', 'quote': 'the five-categorical fixed-length tensor'}, LOOKUP)


def test_ligatures_in_the_source_still_match_a_ligature_quote():
    exact_basis({'evidence_id': 'E1', 'quote': 'the ﬁve-categorical ﬁxed-length tensor'}, LOOKUP)


def test_a_genuinely_different_word_is_still_rejected():
    with pytest.raises(ValueError, match='exact contiguous'):
        exact_basis({'evidence_id': 'E1', 'quote': 'skeleton data is denoted as a group of joints'}, LOOKUP)


def test_reordered_words_are_still_rejected():
    with pytest.raises(ValueError, match='exact contiguous'):
        exact_basis({'evidence_id': 'E1', 'quote': 'joints of set a as denoted is data skeleton'}, LOOKUP)


def test_short_quotes_are_still_rejected_regardless_of_casing():
    with pytest.raises(ValueError, match='exact contiguous'):
        exact_basis({'evidence_id': 'E1', 'quote': 'Skeleton'}, LOOKUP)


HYPHENATED_SOURCE = {'E2': {'text': (
    'to conduct exper-\niments on two datasets to verify the effectiveness of the\n'
    'extended partition strategy. The accuracy of top-1 and top-\n5 is compared.')}}


def test_a_word_rejoined_across_a_pdf_line_wrap_hyphen_is_tolerated():
    exact_basis({'evidence_id': 'E2', 'quote': 'experiments on two datasets to verify the effectiveness'}, HYPHENATED_SOURCE)


def test_the_wrapped_hyphen_quoted_literally_still_matches_too():
    exact_basis({'evidence_id': 'E2', 'quote': 'top-1 and top-\n5 is compared'}, HYPHENATED_SOURCE)
