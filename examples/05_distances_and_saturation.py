"""Calculate shortest distances and Boolean saturation on a transition graph."""
import math

from meddly import Domain, Forest, Labeling, Range, RuleSet

domain = Domain([5])
relations = Forest(domain, relation=True)
transitions = RuleSet(relations)
for source, target in [(0, 1), (1, 2), (0, 3), (3, 2)]:
    transitions.add([source], to=[target])
relation = transitions.compile()

states = Forest(domain)
reachable = states.point([0]).saturate(relation)
assert [reachable.evaluate([i]) for i in range(5)] == [True, True, True, True, False]

# Integer multi-terminal distances use negative values for unreachable states.
distances = Forest(domain, range=Range.INT)
initial = distances.point([0], 0, default=-1)
shortest = initial.reachable(relation)
assert [shortest.evaluate([i]) for i in range(5)] == [0, 1, 2, 1, -1]

# EV+ is experimental upstream and uses positive infinity for unreachable states.
ev_distances = Forest(domain, range=Range.INT, labeling=Labeling.EVPLUS)
ev_initial = ev_distances.point([0], 0, default=math.inf)
ev_shortest = ev_initial.reachable(relation, algorithm="saturation")
assert [ev_shortest.evaluate([i]) for i in range(5)] == [0, 1, 2, 1, math.inf]
print("Distances:", [shortest.evaluate([i]) for i in range(5)])
