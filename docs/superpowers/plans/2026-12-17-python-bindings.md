# MEDDLY Python Bindings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide a Python interface to an independently installed MEDDLY library.

**Architecture:** Wrap native domains, forests, and edges with pybind11, retaining ownership across their dependency chain. Use Python conveniences only for operations supported by the native forest.

**Tech Stack:** C++, pybind11, scikit-build-core, CMake, Python, pytest, external MEDDLY commit `accce9a766d1f0ac6e67fec5ba648f6751a811e1` (version 0.19.1).

**Spec:** `docs/design.md`

## Global Constraints

- Do not bundle MEDDLY; document the compatible version and installation.
- Python operations must respect forest type and input bounds.
- Runtime cleanup must occur only after dependent native objects are destroyed.

## Review Focus

- Missing headers or library: build must fail with an actionable diagnostic.
- An edge survives deletion of Python references to its forest and domain.
- Incompatible forests must not be passed into a native binary operation.
- Invalid assignments and bounds must produce Python exceptions, never memory errors.
- Python interpreter shutdown after diagram creation must not crash.

## File structure

`src/bindings.cpp` owns native resources and forwards operations. `python/meddly/__init__.py` provides public names. `CMakeLists.txt` discovers external headers and the shared library; `pyproject.toml` configures scikit-build-core. Tests exercise the installed interface and README contains installation and runnable examples. The planned interface is `Domain(bounds)`, `Forest(domain, *, relation=False, range=Range.BOOL, labeling=Labeling.MULTI_TERMINAL)`, `Forest.constant(value)`, `Forest.variable(level, primed=False)`, `Forest.point(assignment, value=True, *, to=None, default=False)`, and `Edge.evaluate(assignment, *, to=None)`; native support determines which operations are exposed.

### Task 1: Build and ownership

- [ ] Identify an upstream release and inspect its headers and examples; record the supported version and library discovery mechanism in README.
- [ ] Write tests creating a domain, forest and edge; delete parent Python references, collect garbage, and verify the edge remains usable.
- [ ] Write a subprocess test that constructs an edge and exits successfully, including repeated creation and deletion.
- [ ] Implement process-wide initialization and native ownership in the extension, ensuring edge, forest, domain and runtime destruction in that order.
- [ ] Build with the installed native library and run these tests. Repeat dependency discovery with a nonexistent library path and check for a clear failure.

### Task 2: Diagram operations

- [ ] Add small-domain tests comparing construction, evaluation, and each exposed operation with explicit truth tables. Include assignment values at both valid boundaries.
- [ ] Add tests for wrong assignment lengths, out-of-range values, invalid bounds, and operands from different forests; assert Python exceptions.
- [ ] Bind creation and operations supported by the chosen native version; expose operators only where their meanings are unambiguous. Document variable ordering and relation coordinates.
- [ ] Run all tests against the installed native library and confirm the truth tables and invalid input checks pass.

### Task 3: Distribution and examples

- [ ] Add a clean-environment installation check and run the documented example against the separately installed native library.
- [ ] Document native version, platform and optional dependency requirements, limitations, linking configuration, and LGPL-3.0 notice and the need for a separate binary redistribution review.
- [ ] Run the complete suite and record any unavailable platforms or optional native features.
