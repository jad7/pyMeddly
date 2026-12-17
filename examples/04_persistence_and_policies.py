"""Serialize trusted diagrams and use forest policies and exact counting."""
from meddly import (
    Domain, Forest, HAS_EXACT_CARDINALITY, Policies, Reduction, RuleSet, Storage,
)

policies = Policies(reduction=Reduction.QUASI_REDUCED, storage=Storage.SPARSE)
forest = Forest(Domain([2, 3]), policies=policies)
edge = RuleSet(forest).add([0, 1]).add([1, 2]).compile()
archive = edge.dumps()  # bytes; save them only to a trusted location.
other = Forest(Domain([2, 3]), policies=policies)
restored, = other.loads(archive)
assert restored.evaluate([1, 2])
assert not restored.evaluate([0, 0])
if HAS_EXACT_CARDINALITY:
    assert restored.cardinality_exact() == 2
    print("Exact cardinality:", restored.cardinality_exact())
else:
    print("Exact cardinality unavailable: rebuild MEDDLY and bindings with GMP")
