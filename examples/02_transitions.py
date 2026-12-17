"""Compile transition rules and calculate reachable states."""
from meddly import Domain, Forest, RuleSet

domain = Domain([4])
states = Forest(domain)
transitions = Forest(domain, relation=True)
rules = RuleSet(transitions)
for source in range(3):
    rules.add([source], to=[source + 1])
relation = rules.compile()
reachable = states.point([0]).reachable(relation)
assert [reachable.evaluate([i]) for i in range(4)] == [True] * 4
print("Reachable:", [i for i in range(4) if reachable.evaluate([i])])
