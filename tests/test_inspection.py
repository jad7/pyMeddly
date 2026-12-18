import pytest

from meddly import Domain, Forest, Labeling, Range


def test_multi_terminal_graph_shares_nodes_and_labels_terminals():
    forest = Forest(Domain([2, 2]), range=Range.INT)
    edge = forest.point([1, 1], 7)
    graph = forest.inspect_graph([edge, edge])
    assert graph["roots"][0] == graph["roots"][1]
    assert len({n["node"] for n in graph["nodes"]}) == len(graph["nodes"])
    assert 7 in graph["terminals"].values()
    assert all(b["value"] is None for n in graph["nodes"] for b in n["branches"])
    with pytest.raises(ValueError, match="max_nodes"):
        forest.inspect_graph([edge], max_nodes=1)


def test_edge_valued_graph_includes_weights():
    forest = Forest(Domain([3]), range=Range.INT, labeling=Labeling.EVPLUS)
    edge = forest.variable(1) + forest.constant(5)
    graph = forest.inspect_graph([edge])
    assert graph["roots"][0]["value"] == 5
    assert all(isinstance(b["value"], int) for n in graph["nodes"] for b in n["branches"])
