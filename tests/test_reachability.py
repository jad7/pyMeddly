"""Reachability against independently computed small-graph results."""
import math

import pytest

from meddly import (Domain, Forest, Labeling, Policies, Range, Reduction, RuleSet)


def graph(relation):
    rules = RuleSet(relation)
    for source, destination in [(0, 1), (1, 2), (0, 3), (3, 2), (2, 1)]:
        rules.add([source], to=[destination])
    return rules.compile()


@pytest.mark.parametrize("backward", [False, True])
@pytest.mark.parametrize("algorithm", ["traditional", "saturation"])
def test_boolean_reachability_and_saturation(backward, algorithm):
    domain = Domain([5])
    states = Forest(domain)
    relation = graph(Forest(domain, relation=True))
    start = states.point([2 if backward else 0])
    result = start.reachable(relation, backward=backward, algorithm=algorithm)
    assert [result.evaluate([i]) for i in range(5)] == [True, True, True, True, False]
    assert result.equals(start.saturate(relation, backward=backward))


@pytest.mark.parametrize("labeling", [Labeling.MULTI_TERMINAL, Labeling.EVPLUS])
@pytest.mark.parametrize("backward", [False, True])
@pytest.mark.parametrize("algorithm", ["traditional", "saturation"])
def test_integer_distances_reachability(labeling, backward, algorithm):
    domain = Domain([5])
    states = Forest(domain, range=Range.INT, labeling=labeling)
    relation = graph(Forest(domain, relation=True))
    unreachable = -1 if labeling == Labeling.MULTI_TERMINAL else math.inf
    start = states.point([2 if backward else 0], 0, default=unreachable)
    if labeling == Labeling.MULTI_TERMINAL and algorithm == "saturation":
        with pytest.raises(NotImplementedError):
            start.reachable(relation, backward=backward, algorithm=algorithm)
        with pytest.raises(NotImplementedError):
            start.saturate(relation, backward=backward)
        return
    result = start.reachable(relation, backward=backward, algorithm=algorithm)
    expected = [2, 1, 0, 1, unreachable] if backward else [0, 1, 2, 1, unreachable]
    assert [result.evaluate([i]) for i in range(5)] == expected
    if labeling == Labeling.EVPLUS:
        assert result.equals(start.saturate(relation, backward=backward))


@pytest.mark.parametrize("labeling", [Labeling.MULTI_TERMINAL, Labeling.EVPLUS])
@pytest.mark.parametrize("backward", [False, True])
def test_integer_one_step_minimum_distance(labeling, backward):
    domain = Domain([5])
    states = Forest(domain, range=Range.INT, labeling=labeling)
    relation = graph(Forest(domain, relation=True))
    unreachable = -1 if labeling == Labeling.MULTI_TERMINAL else math.inf
    values = RuleSet(states, default=-1).add([0], 4).add([1], 1).add([3], 2).compile() if labeling == Labeling.MULTI_TERMINAL else states.point([0], 4, default=math.inf)
    got = [values.image(relation, backward=backward).evaluate([i]) for i in range(5)]
    if labeling == Labeling.MULTI_TERMINAL:
        expected = [2, -1, 2, -1, -1] if backward else [-1, 5, 2, 5, -1]
    else:
        expected = [math.inf] * 5 if backward else [math.inf, 5, math.inf, 5, math.inf]
    assert got == expected


def test_reject_unsupported_inputs():
    domain = Domain([2])
    relation = Forest(domain, relation=True).constant(True)
    real = Forest(domain, range=Range.REAL).constant(1.0)
    for call in (lambda: real.image(relation), lambda: real.reachable(relation), lambda: real.saturate(relation)):
        with pytest.raises((ValueError, TypeError, NotImplementedError)):
            call()
    numeric_relation = Forest(domain, range=Range.INT, relation=True).constant(1)
    with pytest.raises((ValueError, TypeError, NotImplementedError)):
        Forest(domain).constant(True).image(numeric_relation)
    with pytest.raises((ValueError, TypeError)):
        Forest(domain).constant(True).reachable(relation, algorithm="wrong")
    quasi = Forest(domain, range=Range.INT, policies=Policies(reduction=Reduction.QUASI_REDUCED))
    with pytest.raises((ValueError, TypeError, NotImplementedError)):
        quasi.constant(0).image(relation)


@pytest.mark.parametrize("backward", [False, True])
@pytest.mark.parametrize("labeling,algorithm", [
    (Labeling.MULTI_TERMINAL, "traditional"),
    (Labeling.EVPLUS, "traditional"),
    (Labeling.EVPLUS, "saturation"),
])
def test_two_level_distances_against_explicit_bfs(backward, labeling, algorithm):
    # Exercise branching, a cycle, a disconnected state and two DD levels.
    states_list = [(0, 0), (1, 0), (0, 1), (1, 1)]
    edges = [(states_list[0], states_list[1]),
             (states_list[1], states_list[2]),
             (states_list[2], states_list[0])]
    source = states_list[2] if backward else states_list[0]
    explicit = {source: 0}
    queue = [source]
    for current in queue:
        for a, b in edges:
            frm, to = (b, a) if backward else (a, b)
            if frm == current and to not in explicit:
                explicit[to] = explicit[current] + 1
                queue.append(to)
    domain = Domain([2, 2])
    relation = Forest(domain, relation=True)
    rules = RuleSet(relation)
    for frm, to in edges:
        rules.add(frm, to=to)
    distance = Forest(domain, range=Range.INT, labeling=labeling)
    missing = -1 if labeling == Labeling.MULTI_TERMINAL else math.inf
    result = distance.point(source, 0, default=missing).reachable(
        rules.compile(), backward=backward, algorithm=algorithm
    )
    assert [result.evaluate(s) for s in states_list] == [explicit.get(s, missing) for s in states_list]


def test_evplus_positive_infinity_for_unreachable_values():
    domain = Domain([2])
    forest = Forest(domain, range=Range.INT, labeling=Labeling.EVPLUS)
    edge = forest.point([0], 3, default=math.inf)
    assert edge.evaluate([0]) == 3
    assert edge.evaluate([1]) == math.inf
    assert forest.constant(math.inf).evaluate([0]) == math.inf
    for invalid in (-math.inf, math.nan):
        with pytest.raises((TypeError, ValueError)):
            forest.constant(invalid)
    with pytest.raises((TypeError, ValueError)):
        Forest(domain, range=Range.INT).constant(math.inf)
