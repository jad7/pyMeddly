"""Small truth-table checks for MEDDLY's under-development EV operators."""
import operator

import pytest

from meddly import Domain, Forest, Labeling, Range


@pytest.mark.parametrize("labeling,kind,relation", [
    (Labeling.EVPLUS, Range.INT, False),
    (Labeling.EVPLUS, Range.INT, True),
    (Labeling.EVTIMES, Range.REAL, True),
])
@pytest.mark.parametrize("op", ["+", "-", "*", "/", "==", "!=", "<", "<=", ">", ">="])
def test_edge_valued_operations_on_small_finite_domains(labeling, kind, relation, op):
    domain = Domain([2])
    forest = Forest(domain, labeling=labeling, range=kind, relation=relation)
    coordinates = {"to": [0]} if relation else {}
    left = forest.point([0], 3, default=2, **coordinates)
    right = forest.point([0], 4, default=2, **coordinates)
    operators = {
        "+": operator.add, "-": operator.sub, "*": operator.mul,
        "/": operator.truediv, "==": operator.eq, "!=": operator.ne,
        "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
    }
    if op in {"+", "-", "*", "/"}:
        result = operators[op](left, right)
    else:
        result = left.compare(right, Forest(domain, relation=relation), op)
    for source in range(2):
        for destination in (range(2) if relation else [None]):
            kw = {"to": [destination]} if relation else {}
            a = left.evaluate([source], **kw)
            b = right.evaluate([source], **kw)
            expected = operators[op](a, b)
            if kind == Range.INT and op == "/":
                expected = int(expected)
            assert result.evaluate([source], **kw) == pytest.approx(expected)
