# MEDDLY API expansion implementation plan

**Goal:** Provide practical rule compilation and access to native persistence, policies and exact cardinality.

**Architecture:** A Python rule builder composes validated native edges; C++ bindings expose native policy and persistence features and arbitrary-precision cardinality. MEDDLY remains external.

**Tech stack:** Python, C++17, pybind11, CMake, external MEDDLY 0.19.1, pytest, GMP where needed.

**Spec:** `docs/superpowers/specs/2026-12-17-api-expansion-design.md`

1. Inspect native interfaces and implement serialization, policies and exact cardinality with explicit compatibility and optional dependency behavior.
2. Implement and document a rule builder with explicit overlap and snapshot semantics for sets, numeric functions and relations where supported.
3. Independently review ownership, malformed input, native capabilities and error handling; add regression tests for defects.
4. Add runnable examples covering rules, transitions and persistence; document prerequisites, API and constraints.
5. Build/install against external MEDDLY and run the full suite and examples. Verify no native library is bundled and report platform limitations.
