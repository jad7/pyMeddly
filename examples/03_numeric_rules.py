"""Use priorities to compile an integer-valued decision diagram."""
from meddly import DONT_CARE, Domain, Forest, Range, RuleSet

forest = Forest(Domain([3, 2]), range=Range.INT)
rules = RuleSet(forest, default=10)
rules.add([DONT_CARE, 1], 5)
rules.add([2, 1], 0, priority=1)
cost = rules.compile()
assert [cost.evaluate([i, 1]) for i in range(3)] == [5, 5, 0]
print("Costs:", [cost.evaluate([i, 1]) for i in range(3)])
