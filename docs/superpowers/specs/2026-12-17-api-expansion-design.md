# MEDDLY API expansion design

Extend the external-library-only bindings with persistence, forest construction policies, exact cardinality and a builder for groups of rules. The existing Domain → Forest → Edge ownership chain remains unchanged. No MEDDLY sources or binaries are included.

## Approaches

Expose the native features through pybind11 and implement rule construction as a small Python layer. An all-native rule builder could exploit MEDDLY's batch minterms, but is more tightly coupled to upstream and complicates overlap semantics; a Python builder makes these semantics explicit and reuses validated native operations. Exact cardinality must use native arbitrary precision where available, with a clear error if its prerequisites are unavailable; floating-point conversion is never presented as exact. Native serialization uses MEDDLY's own format rather than claiming a stable cross-version format.

## Contracts and boundaries

- A rule builder collects assignment patterns and compiles to a new edge in its forest. Define empty builder behavior, rule ordering and overlap before exposing it; returned edges remain independent of subsequent edits.
- Policy configuration is applied before forest creation and validated through the native library. Document actual supported options and compatibility restrictions.
- Serialization round-trips matching forest types and domain bounds. Document format/version and trust boundaries; malformed input must raise a Python exception when supported, not silently yield a different diagram.
- Exact cardinality returns Python `int`, not rounded `float`. Document optional GMP dependencies and behavior without them.
- Existing operators and construction interfaces remain compatible. MEDDLY is installed separately.

## Verification

Exercise overlapping and wildcard rules, relations, empty builders, mutation after compilation, exact cardinalities beyond 2^53, serialization round-trips and wrong inputs, policy variants, lifecycle and process shutdown. Run examples and a clean package build against the external library. Review implementation independently, including native error handling and portability.
