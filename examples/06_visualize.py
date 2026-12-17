"""Export DOT and render SVG with Graphviz (if installed)."""
from pathlib import Path
from tempfile import TemporaryDirectory

from meddly import Domain, Forest
from meddly.visualize import render, to_dot

forest = Forest(Domain([2, 3]))
first = forest.point([0, 1])
second = forest.point([1, 2])
dot = to_dot(first, second)
print(dot)
# SVG is returned as bytes; choose where to write it in your application.
with TemporaryDirectory() as directory:
    path = Path(directory) / "diagrams.svg"
    path.write_bytes(render(first, second))
    assert path.stat().st_size > 0
