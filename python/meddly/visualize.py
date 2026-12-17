"""Optional Graphviz visualization for MEDDLY decision diagrams.

Multi-terminal graphs use MEDDLY’s DOT writer; EV+ and EV* graphs include
root and branch edge values. Large diagrams may generate very large graphs.
"""

from __future__ import annotations

import pathlib
import subprocess
import tempfile

from ._native import Edge, Labeling

__all__ = ["to_dot", "render"]


def to_dot(*edges: Edge, max_nodes: int = 1000) -> str:
    """Return a Graphviz DOT graph of one or more edges from one forest.

    The node limit is a conservative sum: shared nodes count once per edge.
    Variable levels and relation primed levels follow MEDDLY's DOT writer.
    """
    if not edges:
        raise ValueError("at least one edge is required")
    if not isinstance(max_nodes, int) or isinstance(max_nodes, bool) or max_nodes < 1:
        raise ValueError("max_nodes must be a positive integer")
    if any(not isinstance(edge, Edge) for edge in edges):
        raise TypeError("all arguments must be MEDDLY Edge objects")
    forest = edges[0].forest
    if any(edge.forest is not forest for edge in edges):
        raise ValueError("all edges must belong to the same forest")
    if sum(edge.node_count for edge in edges) > max_nodes:
        raise ValueError("diagram exceeds max_nodes; increase the limit explicitly")
    if forest.labeling in (Labeling.EVPLUS, Labeling.EVTIMES):
        return _edge_valued_dot(forest._ev_graph(list(edges)), forest.labeling)
    with tempfile.TemporaryDirectory(prefix="meddly-dot-") as temp:
        basename = pathlib.Path(temp) / "diagram"
        forest._write_dot(list(edges), str(basename))
        return basename.with_suffix(".dot").read_text(encoding="utf-8")


def _edge_valued_dot(graph: dict, labeling: Labeling) -> str:
    plus = labeling == Labeling.EVPLUS
    symbol = "+" if plus else "×"
    description = "EV+ : sum edge values" if plus else "EV* : multiply edge values"
    if graph["identity_reduced"]:
        description += "; skipped primed levels preserve the corresponding value"
    lines = ["digraph structs {", "  rankdir=TB;", '  ranksep="1.2";',
             f'  label="{description}";', '  labelloc="t";',
             '  node [shape=circle];', '  edge [fontsize=10];']
    terminals = set()

    def target(handle: int) -> str:
        if handle > 0:
            return f"N{handle}"
        if handle not in (0, -1):
            raise ValueError(f"unsupported edge-valued terminal handle: {handle}")
        terminals.add(handle)
        return "T0" if handle == 0 else "T1"

    for index, root in enumerate(graph["roots"]):
        lines.append(f'  R{index} [shape=plaintext, label="edge {index}"];')
        lines.append(f'  R{index} -> {target(root["node"])} [label="{symbol} {root["value"]}"];')
    levels: dict[int, list[str]] = {}
    for node in graph["nodes"]:
        handle = node["node"]
        level = node["level"]
        name = f"N{handle}"
        level_name = f"{abs(level)}" + ("'" if level < 0 else "")
        lines.append(f'  {name} [label="level {level_name}"];')
        levels.setdefault(level, []).append(name)
        for branch in node["branches"]:
            lines.append(f'  {name} -> {target(branch["node"])} '
                         f'[label="{branch["index"]} / {symbol} {branch["value"]}"];')
    for members in levels.values():
        lines.append("  { rank=same; " + "; ".join(members) + "; }")
    if 0 in terminals:
        lines.append(f'  T0 [shape=box, label="{"∞" if plus else "0"}"];')
    if -1 in terminals:
        lines.append(f'  T1 [shape=box, label="{"0" if plus else "1"}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def render(*edges: Edge, format: str = "svg", max_nodes: int = 1000) -> bytes:
    """Render DOT with the system Graphviz ``dot`` executable.

    Return encoded image bytes. Supported formats are SVG, PNG, and PDF.
    Raises FileNotFoundError when Graphviz is not installed, or RuntimeError
    when Graphviz cannot render the graph.
    """
    if format not in {"svg", "png", "pdf"}:
        raise ValueError("format must be 'svg', 'png', or 'pdf'")
    dot = to_dot(*edges, max_nodes=max_nodes)
    result = subprocess.run(
        ["dot", f"-T{format}"], input=dot.encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise RuntimeError(f"Graphviz dot failed: {result.stderr.decode('utf-8', errors='replace').strip()}")
    return result.stdout
