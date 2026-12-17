import itertools

import pytest

from meddly import DONT_CARE, DONT_CHANGE, Domain, Forest, Labeling, Range
from meddly.rules import RuleSet


def test_boolean_priorities_and_last_rule_wins():
    forest = Forest(Domain([3, 2]))
    rules = RuleSet(forest, default=True)
    rules.add([1, DONT_CARE], False, priority=4)
    rules.add([DONT_CARE, 0], True, priority=1)
    rules.add([1, 1], True, priority=4)
    result = rules.compile()
    for x, y in itertools.product(range(3), range(2)):
        assert result.evaluate([x, y]) == (x != 1 or y == 1)


def test_empty_and_repeated_compile_are_independent():
    forest = Forest(Domain([3]))
    rules = RuleSet(forest)
    empty = rules.compile()
    source = [1]
    assert rules.add(source) is rules
    source[0] = 2
    first = rules.compile()
    rules.add([2])
    second = rules.compile()
    assert [empty.evaluate([i]) for i in range(3)] == [False, False, False]
    assert [first.evaluate([i]) for i in range(3)] == [False, True, False]
    assert [second.evaluate([i]) for i in range(3)] == [False, True, True]
    assert second.equals(rules.compile())


@pytest.mark.parametrize("kind", [Range.INT, Range.REAL])
def test_numeric_overlap_zero_and_negative_default(kind):
    options = {"terminal_precision": 0.0} if kind == Range.REAL else {}
    forest = Forest(Domain([3, 2]), range=kind, **options)
    rules = RuleSet(forest, default=-4)
    rules.add([DONT_CARE, 0], -2, priority=5)
    rules.add([1, DONT_CARE], 0, priority=10)
    rules.add([DONT_CARE, 0], 7, priority=1)
    rules.add([2, 0], 3, priority=5)
    result = rules.compile()
    assert [result.evaluate([x, y]) for x in range(3) for y in range(2)] == [
        -2, -4, 0, 0, 3, -4
    ]


def test_relation_patterns_with_dont_change():
    forest = Forest(Domain([3, 2]), relation=True)
    rules = RuleSet(forest)
    rules.add([DONT_CARE, DONT_CARE], to=[DONT_CHANGE, DONT_CHANGE])
    rules.add([1, DONT_CARE], False, to=[DONT_CHANGE, DONT_CHANGE], priority=1)
    result = rules.compile()
    for x, y, a, b in itertools.product(range(3), range(2), range(3), range(2)):
        assert result.evaluate([x, y], to=[a, b]) == (x == a and y == b and x != 1)


@pytest.mark.parametrize("kind", [Range.INT, Range.REAL])
def test_numeric_relation_overwrites_identity(kind):
    options = {"terminal_precision": 0.0} if kind == Range.REAL else {}
    forest = Forest(Domain([3]), range=kind, relation=True, **options)
    result = (RuleSet(forest, default=-3)
              .add([DONT_CARE], 4, to=[DONT_CHANGE])
              .add([1], 0, to=[DONT_CHANGE], priority=1)
              .compile())
    for source, target in itertools.product(range(3), repeat=2):
        expected = 0 if source == target == 1 else 4 if source == target else -3
        assert result.evaluate([source], to=[target]) == expected


@pytest.mark.parametrize(
    "kind,labeling,relation",
    [(Range.INT, Labeling.EVPLUS, False), (Range.REAL, Labeling.EVTIMES, True)],
)
def test_edge_valued_numeric_masks_are_rejected(kind, labeling, relation):
    forest = Forest(Domain([3]), range=kind, labeling=labeling, relation=relation)
    with pytest.raises(ValueError, match="multi-terminal"):
        RuleSet(forest)


def test_real_precision_and_extreme_values():
    domain = Domain([4])
    with pytest.raises(ValueError, match="terminal_precision"):
        RuleSet(Forest(domain, range=Range.REAL))
    forest = Forest(domain, range=Range.REAL, terminal_precision=0.0)
    result = (RuleSet(forest, default=-2.0)
              .add([0], 1e-30)
              .add([1], 3e38)
              .add([2], 0.0)
              .compile())
    assert result.evaluate([0]) == pytest.approx(1e-30, rel=1e-6, abs=0)
    assert result.evaluate([1]) == pytest.approx(3e38, rel=1e-6)
    assert result.evaluate([2]) == 0.0
    assert result.evaluate([3]) == -2.0
    with pytest.raises(ValueError, match="underflows"):
        RuleSet(forest).add([0], 1e-100)


def test_invalid_rules_do_not_modify_collection():
    rules = RuleSet(Forest(Domain([2, 3])))
    rules.add([0, 0])
    for action in (
        lambda: rules.add([0]),
        lambda: rules.add([0, 3]),
        lambda: rules.add([DONT_CHANGE, 0]),
        lambda: rules.add([False, 0]),
        lambda: rules.add([0, 0], 1),
        lambda: rules.add([0, 0], to=[0, 0]),
        lambda: rules.add([0, 0], priority=False),
    ):
        with pytest.raises((TypeError, ValueError)):
            action()
    assert rules.compile().cardinality() == 1


def test_invalid_relation_and_numeric_values():
    forest = Forest(Domain([2]), relation=True)
    with pytest.raises(ValueError):
        RuleSet(forest).add([0])
    with pytest.raises(ValueError):
        RuleSet(forest).add([0], to=[2])
    with pytest.raises(TypeError):
        RuleSet(None)
    with pytest.raises(ValueError):
        RuleSet(Forest(Domain([2]), range=Range.REAL, terminal_precision=0.0), default=float("nan"))
    with pytest.raises(TypeError):
        RuleSet(Forest(Domain([2]), range=Range.INT)).add([0], True)
    with pytest.raises(ValueError, match="terminal"):
        RuleSet(Forest(Domain([2]), range=Range.INT)).add([0], 1 << 30)
