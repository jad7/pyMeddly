# MEDDLY Python bindings

Python bindings for the MEDDLY decision diagram library, implemented with pybind11. MEDDLY remains an independently installed shared library.

## Requirements

- Python 3.10 or newer, a C++17 compiler, and CMake
- A compatible MEDDLY installation with headers and shared library
- Optional: GMP headers and library, and MEDDLY built with GMP, for exact cardinality
- The bindings were developed against MEDDLY 0.19.1 at commit `accce9a766d1f0ac6e67fec5ba648f6751a811e1`

The native API and ABI can change between MEDDLY versions. Build and run against the same installation. macOS and Linux AArch64 have been tested; Windows has not been verified.

On Linux AArch64 with unsigned plain `char`, upstream commit `accce9a` can crash when building relations. Until the upstream fix is merged, build MEDDLY from [the signed-level fix branch](https://github.com/jad7/meddly/tree/jad/fix-signed-level-storage) instead. Build the bindings against the headers and shared library from that same checkout.

```sh
git clone --branch jad/fix-signed-level-storage git@github.com:jad7/meddly.git /tmp/meddly-arm-fixed
meson setup /tmp/meddly-arm-build /tmp/meddly-arm-fixed --prefix="$HOME/.local/meddly"
meson compile -C /tmp/meddly-arm-build
meson install -C /tmp/meddly-arm-build
```

## Build and install

The upstream source is referenced as a Git submodule, pinned to the tested
commit. After cloning this repository, initialize it with:

```sh
git submodule update --init --recursive
```

Build and install MEDDLY independently from that checkout. For example:

```sh
meson setup /tmp/meddly-build external/meddly --prefix="$HOME/.local/meddly"
meson compile -C /tmp/meddly-build
meson install -C /tmp/meddly-build
```

The submodule tracks the upstream repository and is not included in the Python
wheel. An existing, separately installed compatible MEDDLY can be used instead.

Then install the bindings from this directory

```sh
export MEDDLY_ROOT="$HOME/.local/meddly"
python -m pip install '.[test]'
python -m pytest
```

CMake also accepts `MEDDLY_INCLUDE_DIR` and `MEDDLY_LIBRARY` through `CMAKE_ARGS` for nonstandard layouts. For a local CMake build, provide the pybind11 CMake package directory and `MEDDLY_ROOT` explicitly. The resulting extension records the native library directory in its runtime search path on supported Unix platforms. A wheel is tied to that installation path and is not a self-contained distribution. Keep the native installation available when importing the package.

## Usage

```python
from meddly import Domain, Forest, Range

domain = Domain([2, 3])
sets = Forest(domain)
a = sets.point([0, 1])
b = sets.point([1, 2])
selected = a | b

assert selected.evaluate([1, 2]) is True
assert selected.cardinality() == 2
assert (~selected).cardinality() == 4

numbers = Forest(domain, range=Range.INT)
x = numbers.variable(2)
assert (x + numbers.constant(5)).evaluate([0, 2]) == 7
assert x.compare(numbers.constant(1), sets, ">").evaluate([0, 2])
```

A domain's bounds are ordered bottom-up. The first assignment entry corresponds to level 1, and `variable(level)` uses one-based levels. Each assignment value is in `range(bound)`. A variable edge evaluates to the value of that variable, converted to a Boolean in a Boolean forest.

## Compiling rules

`RuleSet` collects patterns before producing a decision diagram. Larger priorities
win; for equal priorities the last matching rule wins. An empty rule set compiles
to its default constant. Each compilation returns an independent snapshot.

```python
from meddly import DONT_CARE, Domain, Forest, RuleSet

forest = Forest(Domain([3, 2]))
rules = RuleSet(forest)
rules.add([DONT_CARE, 1])
rules.add([2, 1], False, priority=10)
selected = rules.compile()
assert selected.evaluate([1, 1])
assert not selected.evaluate([2, 1])
```

For relation rules supply `to=[...]`. Boolean and numeric multi-terminal forests
are supported; numeric EVPLUS and EVTIMES rule compilation is currently rejected.
REAL rule sets require `Forest(..., range=Range.REAL, terminal_precision=0)` to
avoid MEDDLY's approximate terminal reduction. REAL terminals retain native
single-precision limits and MEDDLY terminal encoding. Integer rule values use
the MEDDLY multi-terminal range `[-2**30, 2**30 - 1]`. See [`examples/`](../examples/) for runnable programs.

## Relations

```python
from meddly import Domain, Forest

domain = Domain([2, 3])
states = Forest(domain)
transitions = Forest(domain, relation=True)
start = states.point([0, 1])
step = transitions.point([0, 1], to=[1, 2])

assert step.evaluate([0, 1], to=[1, 2])
assert start.image(step).evaluate([1, 2])
assert start.reachable(step).cardinality() == 2
assert start.image(step).image(step, backward=True).equals(start)
assert start.cross(states.point([1, 2]), transitions).equals(step)
```

`to` supplies primed variable values in the same order as the unprimed assignment. For patterns passed to `point`, `DONT_CARE` matches every value and `DONT_CHANGE` in a primed position requires equality with the corresponding unprimed value. These markers are unavailable for evaluation, which requires concrete assignments.

```python
from meddly import DONT_CARE, DONT_CHANGE, Domain, Forest

identity = Forest(Domain([2, 3]), relation=True).point(
    [DONT_CARE, DONT_CARE], to=[DONT_CHANGE, DONT_CHANGE]
)
assert identity.evaluate([1, 2], to=[1, 2])
assert not identity.evaluate([1, 2], to=[0, 2])
```

## Image, reachability and saturation

The input is a set/vector edge; the transition relation is a Boolean
multi-terminal relation over the same domain. `image()` follows one edge;
`reachable()` computes the fixed point. `backward=True` reverses the direction.
For Boolean sets these are ordinary set operations. For integer sets they operate
on **distance functions**: one-step image is one plus the minimum distance of a
predecessor (or successor in the backward direction). Reachability computes
shortest distances. Integer multi-terminal forests must be fully reduced;
negative distances represent unreachable states.

```python
from meddly import Domain, Forest, Range, RuleSet

domain = Domain([4])
transitions = Forest(domain, relation=True)
relation = RuleSet(transitions).add([0], to=[1]).add([1], to=[2]).compile()
distances = Forest(domain, range=Range.INT)
initial = distances.point([0], 0, default=-1)
assert [initial.reachable(relation).evaluate([i]) for i in range(4)] == [0, 1, 2, -1]
assert [initial.image(relation).evaluate([i]) for i in range(4)] == [-1, 1, -1, -1]
```

`reachable(..., algorithm="saturation")` and `saturate()` select native saturation
version 1. They support Boolean multi-terminal sets and experimental integer EV+
sets. Integer multi-terminal saturation is disabled because the tested upstream
version may lose zero-distance initial states. Traditional integer reachability
remains available. An experimental upstream patch is under investigation and
is not safe to enable. MEDDLY's implementation does not support real-valued sets or
numeric transition relations for these image/reachability algorithms despite the
broader wording in its feature table. Unsupported combinations raise an exception.

EV+ distance sets use positive infinity for unreachable states. Pass `math.inf`
as the point's `default` in an integer EV+ forest. For a runnable example see
[`examples/05_distances_and_saturation.py`](../examples/05_distances_and_saturation.py).

## Experimental edge-valued diagrams

Upstream labels EV+ and EV* forest types and their cardinality as unstable; its
feature table marks pointwise arithmetic and comparisons on them as under
development. Small examples may pass without establishing general correctness.
Image and reachability support experimental integer EV+ distance sets with a
Boolean relation; saturation is available for Boolean and EV+ sets. See the [operation review](reviews/2026-12-17-meddly-experimental-operations.md)
for the tested cases and known limitations.

## Visualizing diagrams

`meddly.visualize` is an optional module: it uses MEDDLY's DOT writer and needs
no extra Python dependency. It visualizes one or more root edges from the same
forest, including shared nodes. The default `max_nodes=1000` bounds the
conservative sum of per-edge node counts; pass a larger value explicitly for
larger diagrams. DOT export needs no Graphviz installation.

```python
from pathlib import Path
from meddly import Domain, Forest
from meddly.visualize import to_dot, render

forest = Forest(Domain([2, 3]))
a, b = forest.point([0, 1]), forest.point([1, 2])
dot = to_dot(a, b)  # Graphviz DOT text
# Optional: render() calls the system Graphviz `dot` executable without a shell.
# Path("diagram.svg").write_bytes(render(a, b, format="svg"))
```

`render(..., format="svg" | "png" | "pdf")` returns bytes and requires
Graphviz installed and `dot` on `PATH`. This is a static diagram of the DD
nodes, not an animation of a forest's execution or a state-transition graph.
EV+ and EV* diagrams are exported by the binding's own graph traversal because
MEDDLY's DOT writer omits edge values. Root arrows show the initial edge value;
branch labels contain `index / + value` (EV+) or `index / × value` (EV*).
EV+ values are sums along a path, with terminal `∞` for unreachable assignments;
EV* values are products, with terminal `0` for zero and `1` as the identity.
The graph uses sparse nodes: missing branches denote the transparent value
(`∞` for EV+, `0` for EV*). In identity-reduced relation forests, a skipped
primed level additionally means the destination variable equals the corresponding
source variable. The diagrams show the internal decision diagram, not the
explicit transition graph. See
[`examples/06_visualize.py`](../examples/06_visualize.py).

## Persistence and exact cardinality

```python
from meddly import Domain, Forest, HAS_EXACT_CARDINALITY, Policies, Reduction, Storage

policies = Policies(reduction=Reduction.QUASI_REDUCED, storage=Storage.SPARSE)
forest = Forest(Domain([2, 3]), policies=policies)
edge = forest.point([1, 2])
data = edge.dumps()                 # bytes; persist in a trusted location
other = Forest(Domain([2, 3]), policies=policies)
restored, = other.loads(data)
assert restored.evaluate([1, 2])
if HAS_EXACT_CARDINALITY:
    assert restored.cardinality_exact() == 1  # Python int, arbitrary precision
```

`Forest.dumps([edge, ...])` stores multiple edges from the same forest, and
`Forest.loads(data)` returns them in order. The target forest must match the
archive's domain bounds, range, labeling, relation type and terminal precision.
The archive is based on MEDDLY's format and is not a cross-version compatibility
promise. A SHA-256 checksum detects accidental corruption; it does not provide
authentication. **Load only trusted archives:** MEDDLY's native parser is not
hardened against malicious input. Archives are limited to 256 MiB.

`cardinality_exact()` uses MEDDLY's GMP support and returns a Python `int`. Both
MEDDLY and the bindings must be built with GMP; `HAS_EXACT_CARDINALITY` reports
availability and the method raises `NotImplementedError` if unavailable. Install
GMP before configuring and building MEDDLY, then rebuild the bindings. Its CMake
configuration checks the installed MEDDLY library as well as GMP headers.

`Policies` accepts optional `storage`, `reduction`, `deletion`, `reorder`, `swap`,
`memory_manager`, `node_storage`, and `use_reference_counts` fields. Pass it to
`Forest(..., policies=policies)`; values are taken when the forest is created.
The corresponding enums are `Storage`, `Reduction`, `Deletion`, `Reordering`,
`Swap`, `MemoryManager`, and `NodeStorage`. Not every combination is valid:
MEDDLY validates its supported configurations. Identity reduction requires a
relation forest. Only node-storage implementations exported by the tested MEDDLY
version are exposed.

## API notes

- Numeric edges have `minimum(other)` and `maximum(other)` for pointwise extrema. Integer edges also support `%`: MEDDLY uses C++ remainder semantics, so the result follows the dividend's sign. As with division, a zero divisor is undefined in MEDDLY; ensure it is nonzero for every assignment.
- `edge.value_range()` returns `(minimum, maximum)` for numeric multi-terminal diagrams, including default values. Other forest types are not supported by MEDDLY's range operation.
- `forest.variable_order` lists variable numbers from lowest to highest level. `reorder_variables(order)` sets that order, and `swap_adjacent_variables(level)` swaps the variables at the given one-based level and the next. Assignments remain in the original domain variable order. Reordering currently supports multi-terminal forests; serialization requires the default variable order.
- `edge.iter_minterms()` lazily yields `(assignment, value)` for nontransparent entries of a set, or `(source, destination, value)` for a relation. Reordering the forest invalidates its iterators.
- `forest.inspect_graph([edge, ...], max_nodes=1000)` returns a snapshot of roots, nodes, sparse branches, edge values and terminal values. Handles identify shared nodes within this snapshot; omitted sparse branches represent the transparent value. For identity-reduced relations a skipped primed level also enforces equality with its unprimed counterpart.
- `Forest(domain, *, relation=False, range=Range.BOOL, labeling=Labeling.MULTI_TERMINAL)` creates a forest. Ranges are `BOOL`, `INT`, and `REAL`. `EVPLUS` requires an integer forest. `EVTIMES` requires a real relation forest.
- `constant(value)`, `variable(level, primed=False)`, and `point(assignment, value=None, *, to=None, default=None)` construct edges. A point defaults to one (or true) on the pattern and zero (or false) elsewhere. Explicit values must match the range. Real values are finite and subject to native floating-point precision.
- Boolean edges support `|`, `&`, `-`, and `~`. Numeric edges support `+`, `-`, `*`, and `/` where the native forest type supports the operation. Division follows MEDDLY's numeric semantics, including integer truncation toward zero. Division by zero may raise `ZeroDivisionError`. MEDDLY specifies division by zero as undefined: a zero denominator may even produce a value instead of raising. Ensure the denominator is nonzero for every assignment.
- Binary operators require the same forest. `equals(other)` checks native edge identity in the same forest. `copy_to(forest)` copies into a compatible forest sharing the same domain object.
- `compare(other, forest, op)` compares numeric edges into a matching Boolean forest. Supported operators are `==`, `!=`, `<`, `<=`, `>`, and `>=`.
- `image(relation, *, backward=False)` computes one forward or backward step. `reachable(relation, *, backward=False, algorithm="traditional")` computes the fixed point; `algorithm="saturation"` selects native saturation version 1. `saturate(relation, *, backward=False)` is a shortcut for saturation. See the distance semantics below. `cross(other, forest)` constructs a Cartesian product in a Boolean relation forest.
- `cardinality()` returns a native double approximation; very large counts may lose precision. For multi-terminal forests it counts nonzero assignments; for EVPLUS it counts non-infinity assignments. `cardinality_exact()` uses the same MEDDLY semantics. `node_count` reports the number of unique reachable nodes.
- `library_info(what=0)` returns information from MEDDLY. Values 0 through 5 select its title, copyright, license, URL, features, and release date.

Edges retain their forests and forests retain their domains. MEDDLY is initialized while any binding-owned domain exists and cleaned up after the last is released. Calls retain the Python GIL. Concurrent native access from other MEDDLY clients and subinterpreter use are unsupported. Advanced native facilities such as index sets and saturation versions other than version 1 are not exposed.

MEDDLY is distributed under LGPL v3 or later. Consult the upstream license for redistribution requirements.
