"""Visualize shared EV+ and EV* nodes, including root and branch weights."""
from pathlib import Path
from tempfile import TemporaryDirectory

from meddly import Domain, Forest, Labeling, Range
from meddly.visualize import render, to_dot

domain = Domain([3, 2])
plus = Forest(domain, range=Range.INT, labeling=Labeling.EVPLUS)
base = plus.variable(1)
shifted = base + plus.constant(5)  # Same internal node, different root weight.
print(to_dot(base, shifted))

product = Forest(domain, range=Range.REAL, labeling=Labeling.EVTIMES, relation=True)
weight = product.variable(1)
scaled = weight * product.constant(2)
print(to_dot(weight, scaled))

# Optional: render SVG when Graphviz is installed.
with TemporaryDirectory() as directory:
    for name, edges in [("plus", (base, shifted)), ("times", (weight, scaled))]:
        path = Path(directory) / f"{name}.svg"
        path.write_bytes(render(*edges))
        assert path.stat().st_size > 0
