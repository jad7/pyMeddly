import pytest

from meddly import DONT_CARE, DONT_CHANGE, Domain, Forest, Range


def test_relation_identity_pattern():
    relation = Forest(Domain([2, 3]), relation=True)
    identity = relation.point([DONT_CARE, DONT_CARE], to=[DONT_CHANGE, DONT_CHANGE])
    for a in range(2):
        for b in range(3):
            for x in range(2):
                for y in range(3):
                    assert identity.evaluate([a, b], to=[x, y]) == (a == x and b == y)


def test_integer_division_by_zero_raises():
    forest = Forest(Domain([2]), range=Range.INT)
    with pytest.raises(ZeroDivisionError):
        forest.constant(1) / forest.constant(0)
