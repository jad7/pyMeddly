import pytest

from meddly import Domain, Forest, Labeling, Range


def test_iterate_set_minterms():
    forest = Forest(Domain([2, 3]), range=Range.INT)
    edge = forest.point([0, 1], 3) + forest.point([1, 2], 7)
    assert {(tuple(a), v) for a, v in edge.iter_minterms()} == {((0, 1), 3), ((1, 2), 7)}


def test_iterator_keeps_edge_alive():
    forest = Forest(Domain([2]))
    edge = forest.point([0])
    iterator = edge.iter_minterms()
    del edge, forest
    assert [(tuple(a), v) for a, v in iterator] == [((0,), True)]


def test_iterate_edge_valued_minterms():
    forest = Forest(Domain([2]), range=Range.INT, labeling=Labeling.EVPLUS)
    assert {(tuple(a), v) for a, v in forest.constant(1).iter_minterms()} == {((0,), 1), ((1,), 1)}


def test_iterate_relation_minterms():
    forest = Forest(Domain([2]), relation=True)
    edge = forest.point([0], to=[1]) | forest.point([1], to=[0])
    assert {(tuple(a), tuple(b), v) for a, b, v in edge.iter_minterms()} == {
        ((0,), (1,), True), ((1,), (0,), True)
    }


def test_reordering_invalidates_iterator():
    forest = Forest(Domain([2, 2]))
    it = forest.constant(True).iter_minterms()
    forest.swap_adjacent_variables(1)
    with pytest.raises(RuntimeError, match="order changed"):
        next(it)
