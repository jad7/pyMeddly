"""Compile overlapping Boolean rules into a set of states."""
from meddly import DONT_CARE, Domain, Forest, RuleSet

forest = Forest(Domain([3, 2]))
rules = RuleSet(forest)
rules.add([DONT_CARE, 1])                 # Include all states with second variable 1.
rules.add([2, 1], False, priority=10)    # Exclude this state.
selected = rules.compile()

for x in range(3):
    for y in range(2):
        print((x, y), selected.evaluate([x, y]))
assert selected.cardinality() == 2
