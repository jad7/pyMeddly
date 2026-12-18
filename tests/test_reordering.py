import itertools

import pytest

from meddly import Domain, Forest


def test_reordering_preserves_values_and_other_forests():
    domain = Domain([2, 3, 2])
    forest = Forest(domain)
    other = Forest(domain)
    edge = forest.point([1, 2, 0]) | forest.point([0, 1, 1])
    other_edge = other.point([1, 2, 0])
    assignments = list(itertools.product(range(2), range(3), range(2)))
    expected = [edge.evaluate(a) for a in assignments]
    forest.reorder_variables([3, 1, 2])
    assert forest.variable_order == [3, 1, 2]
    assert [edge.evaluate(a) for a in assignments] == expected
    assert forest.point([1, 2, 0]).evaluate([1, 2, 0])
    assert forest.variable(2).evaluate([0, 2, 0])
    assert other.variable_order == [1, 2, 3]
    assert other_edge.evaluate([1, 2, 0])
    forest.swap_adjacent_variables(1)
    assert forest.variable_order == [1, 3, 2]
    assert [edge.evaluate(a) for a in assignments] == expected
    with pytest.raises(ValueError, match="default variable order"):
        edge.dumps()


def test_invalid_variable_orders_are_rejected():
    forest = Forest(Domain([2, 2]))
    for order in ([1], [1, 1], [0, 2], [1, 3]):
        with pytest.raises(ValueError):
            forest.reorder_variables(order)
    for level in (0, 2):
        with pytest.raises(ValueError):
            forest.swap_adjacent_variables(level)


def test_relation_reordering():
    forest = Forest(Domain([2, 3]), relation=True)
    edge = forest.point([1, 2], to=[0, 1])
    forest.swap_adjacent_variables(1)
    assert edge.evaluate([1, 2], to=[0, 1])
    assert not edge.evaluate([0, 1], to=[1, 2])
