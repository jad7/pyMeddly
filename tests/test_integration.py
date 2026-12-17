import gc
import itertools
import subprocess
import sys

import pytest

from meddly import Domain, Forest


def test_boolean_set_operations_against_truth_table():
    forest = Forest(Domain([2, 3]))
    a = forest.point([1, 2])
    b = forest.point([0, 1])
    for assignment in itertools.product(range(2), range(3)):
        av = assignment == (1, 2)
        bv = assignment == (0, 1)
        assert (a | b).evaluate(assignment) == (av or bv)
        assert (a & b).evaluate(assignment) == (av and bv)
        assert (a - b).evaluate(assignment) == (av and not bv)
        assert (~a).evaluate(assignment) == (not av)


def test_edge_keeps_parents_alive():
    domain = Domain([2, 2])
    forest = Forest(domain)
    edge = forest.point([1, 0])
    del domain, forest
    gc.collect()
    assert edge.evaluate([1, 0]) is True
    assert edge.evaluate([0, 0]) is False


def test_different_forests_are_rejected():
    domain = Domain([2])
    a = Forest(domain).point([0])
    b = Forest(domain).point([1])
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        _ = a | b


def test_invalid_assignments_are_rejected():
    forest = Forest(Domain([2, 3]))
    edge = forest.constant(True)
    for assignment in ([1], [1, 3], [-1, 0], [0, 0, 0]):
        with pytest.raises((ValueError, TypeError, IndexError, RuntimeError)):
            edge.evaluate(assignment)


def test_interpreter_shutdown_with_live_edges():
    script = '''
from meddly import Domain, Forest
for _ in range(50):
    f = Forest(Domain([2, 2]))
    e = f.point([1, 0])
    assert e.evaluate([1, 0])
'''
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_relation_image_and_reachability():
    domain = Domain([3])
    sets = Forest(domain)
    relations = Forest(domain, relation=True)
    steps = relations.point([0], to=[1]) | relations.point([1], to=[2])
    start = sets.point([0])
    image = start.image(steps)
    reachable = start.reachable(steps)
    assert [image.evaluate([i]) for i in range(3)] == [False, True, False]
    assert [reachable.evaluate([i]) for i in range(3)] == [True, True, True]
    assert [sets.point([2]).image(steps, backward=True).evaluate([i]) for i in range(3)] == [False, True, False]
    assert [steps.evaluate([i], to=[j]) for i in range(3) for j in range(3)] == [False, True, False, False, False, True, False, False, False]


def test_numeric_operations_and_comparison():
    from meddly import Range
    domain = Domain([3])
    numbers = Forest(domain, range=Range.INT)
    boolean = Forest(domain)
    a = numbers.point([1], 4, default=2)
    b = numbers.constant(2)
    for i, value in enumerate([2, 4, 2]):
        assert (a + b).evaluate([i]) == value + 2
        assert (a - b).evaluate([i]) == value - 2
        assert (a * b).evaluate([i]) == value * 2
        assert a.compare(b, boolean, '>').evaluate([i]) == (value > 2)


def test_copy_and_cross_product():
    domain = Domain([2])
    first = Forest(domain)
    second = Forest(domain)
    relation = Forest(domain, relation=True)
    a, b = first.point([0]), first.point([1])
    copy = a.copy_to(second)
    cross = a.cross(b, relation)
    assert [copy.evaluate([i]) for i in range(2)] == [True, False]
    assert [cross.evaluate([i], to=[j]) for i in range(2) for j in range(2)] == [False, True, False, False]


def test_edge_labelings_and_invalid_combinations():
    from meddly import Labeling, Range
    domain = Domain([2])
    for range_type, labeling, relation in [(Range.INT, Labeling.EVPLUS, False), (Range.REAL, Labeling.EVTIMES, True)]:
        forest = Forest(domain, range=range_type, labeling=labeling, relation=relation)
        edge = forest.constant(2)
        assert edge.evaluate([0], to=[1] if relation else None) == 2
    with pytest.raises(ValueError):
        Forest(domain, range=Range.REAL, labeling=Labeling.EVPLUS)
    with pytest.raises(ValueError):
        Forest(domain, range=Range.REAL, labeling=Labeling.EVTIMES)


def test_none_native_owners_are_rejected():
    domain = Domain([2])
    forest = Forest(domain)
    edge = forest.point([0])
    for action in (lambda: Forest(None), lambda: edge.copy_to(None), lambda: edge.cross(edge, None), lambda: edge.compare(edge, None, '==')):
        with pytest.raises((TypeError, ValueError)):
            action()
