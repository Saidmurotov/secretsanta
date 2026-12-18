import random

import pytest

from game import DrawError, make_pairs


@pytest.mark.parametrize("n", range(3, 21))
def test_pairs_form_one_cycle_without_self_or_mutual_pairs(n):
    ids = list(range(100, 100 + n))
    pairs = make_pairs(ids, random.Random(n))

    assert set(pairs) == set(ids)  # har kim beradi
    assert set(pairs.values()) == set(ids)  # har kim oladi
    assert all(g != r for g, r in pairs.items())  # o'ziga emas
    assert all(pairs[r] != g for g, r in pairs.items())  # ikki kishi bir-birini tanlamaydi

    start = ids[0]
    current, steps = pairs[start], 1
    while current != start:
        current = pairs[current]
        steps += 1
    assert steps == n  # bitta halqa, ikkita alohida guruh emas


def test_different_seeds_give_different_results():
    ids = list(range(10))
    first = make_pairs(ids, random.Random(1))
    second = make_pairs(ids, random.Random(2))
    assert first != second


def test_too_few_participants_is_rejected():
    with pytest.raises(DrawError):
        make_pairs([1, 2])


def test_duplicate_participants_are_rejected():
    with pytest.raises(DrawError):
        make_pairs([1, 1, 2, 3])
