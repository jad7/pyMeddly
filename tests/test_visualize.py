import itertools
import math
import re
import shutil

import pytest

from meddly import Domain, Forest, Labeling, Policies, Range, Reduction
from meddly.visualize import render, to_dot


def test_dot_supports_multiple_roots_in_same_forest():
    forest = Forest(Domain([2, 3]))
    dot = to_dot(forest.point([0, 1]), forest.point([1, 2]))
    assert dot.startswith("digraph ")
    assert "R0 ->" in dot and "R1 ->" in dot
    assert "Level:" in dot


def test_dot_relation_and_terminal_edges():
    domain = Domain([2])
    forest = Forest(domain, relation=True)
    dot = to_dot(forest.point([0], to=[1]), forest.constant(False))
    assert "Level: 1'" in dot
    assert "false" in dot


def test_dot_rejects_unsupported_inputs():
    forest = Forest(Domain([2, 2]))
    edge = forest.point([0, 0])
    with pytest.raises(ValueError, match="at least one"):
        to_dot()
    with pytest.raises(ValueError, match="same forest"):
        to_dot(edge, Forest(Domain([2, 2])).point([0, 0]))
    with pytest.raises(ValueError, match="max_nodes"):
        to_dot(edge, max_nodes=0)
    with pytest.raises(ValueError, match="exceeds"):
        to_dot(edge, max_nodes=1)
    with pytest.raises(ValueError, match="format"):
        render(edge, format="arbitrary")


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz executable not installed")
def test_render_svg_uses_graphviz():
    forest = Forest(Domain([2]))
    svg = render(forest.point([1]), format="svg")
    assert b"<svg" in svg
    assert b"Level:" in svg


def _evaluate_ev_graph(graph, root, source, dest, labeling):
    nodes = {node["node"]: node for node in graph["nodes"]}
    entry = graph["roots"][root]
    handle, value = entry["node"], entry["value"]
    while handle > 0:
        node = nodes[handle]
        level = node["level"]
        index = source[level - 1] if level > 0 else dest[-level - 1]
        branch = next((b for b in node["branches"] if b["index"] == index), None)
        if branch is None:
            return math.inf if labeling == Labeling.EVPLUS else 0.0
        value = value + branch["value"] if labeling == Labeling.EVPLUS else value * branch["value"]
        handle = branch["node"]
    if handle == 0:
        return math.inf if labeling == Labeling.EVPLUS else 0.0
    assert handle == -1
    return value


@pytest.mark.parametrize("labeling,range_type,relation", [
    (Labeling.EVPLUS, Range.INT, False),
    (Labeling.EVPLUS, Range.INT, True),
    (Labeling.EVTIMES, Range.REAL, True),
])
def test_edge_valued_graph_shares_nodes_and_preserves_function(labeling, range_type, relation):
    domain = Domain([3, 2])
    forest = Forest(domain, range=range_type, labeling=labeling, relation=relation,
                    policies=Policies(reduction=Reduction.FULLY_REDUCED))
    first = forest.variable(1)
    second = first + forest.constant(5) if labeling == Labeling.EVPLUS else first * forest.constant(2.0)
    graph = forest._ev_graph([first, second])
    assert graph["roots"][0]["node"] == graph["roots"][1]["node"] > 0
    assert graph["roots"][0]["value"] != graph["roots"][1]["value"]
    ids = [node["node"] for node in graph["nodes"]]
    assert len(ids) == len(set(ids))
    dot = to_dot(first, second)
    assert re.search(r"R0 -> N(\d+)", dot).group(1) == re.search(r"R1 -> N(\d+)", dot).group(1)
    symbol = "+" if labeling == Labeling.EVPLUS else "×"
    for i, root in enumerate(graph["roots"]):
        assert f'R{i} -> N{root["node"]} [label="{symbol} {root["value"]}"]' in dot
    for node in graph["nodes"]:
        for branch in node["branches"]:
            child = f'N{branch["node"]}' if branch["node"] > 0 else ("T0" if branch["node"] == 0 else "T1")
            assert (f'N{node["node"]} -> {child} '
                    f'[label="{branch["index"]} / {symbol} {branch["value"]}"]') in dot
    coords = list(itertools.product(range(3), range(2)))
    for source in coords:
        for dest in (coords if relation else [None]):
            for i, edge in enumerate((first, second)):
                actual = edge.evaluate(source, to=dest)
                assert _evaluate_ev_graph(graph, i, source, dest, labeling) == pytest.approx(actual)
    if shutil.which("dot"):
        assert b"<svg" in render(first, second)


def test_edge_valued_terminals_and_identity_reduction():
    evplus = Forest(Domain([2]), range=Range.INT, labeling=Labeling.EVPLUS)
    dot = to_dot(evplus.constant(math.inf), evplus.constant(5))
    assert 'label="∞"' in dot and 'label="+ 5"' in dot
    evstar = Forest(Domain([2]), range=Range.REAL, labeling=Labeling.EVTIMES, relation=True)
    dot = to_dot(evstar.constant(0.0))
    assert 'label="0"' in dot
    assert "skipped primed levels" in dot
