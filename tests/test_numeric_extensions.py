import pytest

from meddly import Domain, Forest, Labeling, Range


@pytest.mark.parametrize("range_type", [Range.INT, Range.REAL])
def test_minimum_maximum_and_range(range_type):
    forest = Forest(Domain([3]), range=range_type)
    a = forest.point([1], 4, default=-2)
    b = forest.point([2], 6, default=1)
    assert [a.minimum(b).evaluate([i]) for i in range(3)] == [-2, 1, -2]
    assert [a.maximum(b).evaluate([i]) for i in range(3)] == [1, 4, 6]
    assert a.value_range() == (-2, 4)


def test_integer_modulo_and_type_checks():
    forest = Forest(Domain([3]), range=Range.INT)
    a = forest.point([1], -5, default=5)
    assert [(a % forest.constant(3)).evaluate([i]) for i in range(3)] == [2, -2, 2]
    boolean = Forest(Domain([2]))
    with pytest.raises(TypeError):
        _ = boolean.constant(True) % boolean.constant(True)
    real = Forest(Domain([2]), range=Range.REAL)
    with pytest.raises(TypeError):
        _ = real.constant(1) % real.constant(1)
    ev = Forest(Domain([2]), range=Range.INT, labeling=Labeling.EVPLUS)
    with pytest.raises(ValueError):
        ev.constant(1).value_range()
