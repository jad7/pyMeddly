# Python binding architecture

## Scope and dependency

The bindings expose MEDDLY decision diagrams through a Python-oriented API backed by the native C++ library. MEDDLY is an external dependency: install a compatible version and its headers separately. The binding must report the version it supports and fail clearly at build time when it cannot find the library. Native API details and available operations vary between MEDDLY releases; the supported version and feature set must be documented and tested against actual headers.

The target is upstream MEDDLY commit `accce9a766d1f0ac6e67fec5ba648f6751a811e1` (version 0.19.1); its upstream build procedure is separate from this wrapper’s scikit-build-core and CMake build. First install MEDDLY as an external shared library with headers, then build the Python package against that installation. MEDDLY is licensed under [LGPL-3.0](https://www.gnu.org/licenses/lgpl-3.0.html); distribution of binaries requires a separate review of the applicable LGPL obligations.

The implementation uses pybind11 for the native boundary. A small Python layer can provide conveniences without duplicating diagram algorithms. Native exceptions should become descriptive Python exceptions. Inputs must be checked before reaching C++: domain bounds, assignment lengths and values, operation compatibility, and forest identity. Unsupported operations should fail explicitly rather than silently changing diagram type or semantics.

## Ownership and lifetime

MEDDLY initialization and cleanup are process-wide. Centralize initialization in a single native runtime owner; never clean up while any native object or edge is alive. A diagram retains its forest, and a forest retains its domain and runtime. Destruction must release edges before forests, forests before domains, and domains before cleanup. Keep cleanup internal, with no public or atexit cleanup API, and avoid relying on Python finalizer ordering at interpreter shutdown. Do not expose raw pointers or let Python copy ownership-bearing native handles inadvertently. Document thread-safety conservatively; serialize native operations unless the chosen upstream version guarantees concurrent use. Avoid releasing the GIL around native operations without establishing that guarantee.

## API principles

Represent domains, forests and diagrams as distinct objects, with the forest determining whether diagrams represent sets, relations, or numeric functions and what terminal and edge types are valid. Expose creation of constants and assignments, evaluation, supported built-in operations, and introspection. Python operators should map only to unambiguous native operations; for example, set union/intersection/difference can use `|`, `&`, and `-`, while arithmetic operators should be available only when valid for a numeric forest. Reject incompatible operands with a Python exception. Avoid using Python object equality for an operation that yields a symbolic diagram: `__eq__` must return a Boolean or be deliberately omitted in favor of explicit methods. Document variable ordering, native indexing, wildcard handling, and relation primed/unprimed coordinates precisely, with examples.

## Verification and delivery

1. Choose and record a specific upstream release or commit; inspect its public headers, examples and licensing requirements.
2. Build against an independently installed library; verify missing dependency diagnostics, runtime linking, and platform requirements. Do not vendor MEDDLY.
3. Implement runtime and ownership first, followed by domain/forest/edge creation, evaluation, and operations. Add features incrementally according to actual upstream support.
4. Test small domains against explicit Python truth tables, including boundary values, all supported diagram types, mixed-forest rejection, invalid inputs, exceptions, and lifetimes after parent Python references are dropped. Exercise repeated construction and destruction and subprocess shutdown.
5. Document installation, supported versions, examples, limitations, and native licensing. Test installation and examples in a clean environment.

Large cardinalities, global initialization, reinitialization, native exception translation, dynamic library discovery, and upstream ABI differences are particular compatibility risks. Features depending on optional native libraries must be detected or clearly documented.
