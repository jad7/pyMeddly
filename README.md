# MEDDLY Python bindings

Python wrapper around [MEDDLY](https://github.com/asminer/meddly), the C++ decision diagram library developed by Andrew Miner and contributors. The bindings use pybind11 and link to a separately installed MEDDLY shared library.

## Install

Requires Python 3.10+, a C++17 compiler, CMake, and a compatible MEDDLY installation. The bindings were developed against MEDDLY 0.19.1, commit `accce9a766d1f0ac6e67fec5ba648f6751a811e1`. macOS and Linux AArch64 have been tested; Windows has not. Linux AArch64 requires the [signed-level fix](docs/user-guide.md#requirements) until it is merged upstream.

```sh
git submodule update --init --recursive
meson setup /tmp/meddly-build external/meddly --prefix="$HOME/.local/meddly"
meson compile -C /tmp/meddly-build
meson install -C /tmp/meddly-build
export MEDDLY_ROOT="$HOME/.local/meddly"
python -m pip install '.[test]'
python -m pytest
```

The wheel does not bundle MEDDLY and depends on the installation used to build it. See the [user guide](docs/user-guide.md) for build options, GMP support, and platform details.

## Quick start

```python
from meddly import Domain, Forest

forest = Forest(Domain([2, 3]))
selected = forest.point([0, 1]) | forest.point([1, 2])
assert selected.evaluate([1, 2])
assert selected.cardinality() == 2
```

The wrapper also supports numeric diagrams, relations, rule compilation, reachability, serialization and DOT visualization. See the [user guide](docs/user-guide.md), [examples](examples/) and [design notes](docs/design.md).

EV+ and EV* support is experimental in MEDDLY. Integer multi-terminal saturation is disabled due to upstream defects; see the [operation review](docs/reviews/2026-12-17-meddly-experimental-operations.md) and [user guide](docs/user-guide.md) for limitations.

MEDDLY is distributed under LGPL v3 or later; consult its license for redistribution requirements.
