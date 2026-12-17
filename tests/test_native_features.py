import pytest

from meddly import (
    Domain, Forest, HAS_EXACT_CARDINALITY, Labeling, Policies, Range,
    Reduction, Storage,
)


def test_exact_cardinality_beyond_float_precision():
    forest = Forest(Domain([2] * 60))
    edge = ~forest.point([0] * 60)
    if HAS_EXACT_CARDINALITY:
        assert edge.cardinality_exact() == (1 << 60) - 1
        assert type(edge.cardinality_exact()) is int
    else:
        with pytest.raises(NotImplementedError):
            edge.cardinality_exact()


@pytest.mark.parametrize('kind,relation,labeling', [
    (Range.BOOL, False, Labeling.MULTI_TERMINAL),
    (Range.INT, False, Labeling.MULTI_TERMINAL),
    (Range.REAL, True, Labeling.MULTI_TERMINAL),
    (Range.INT, False, Labeling.EVPLUS),
])
def test_archive_roundtrip(kind, relation, labeling):
    domain = Domain([2, 3])
    forest = Forest(domain, range=kind, relation=relation, labeling=labeling)
    value = True if kind == Range.BOOL else 3
    args = {'to': [1, 2]} if relation else {}
    first = forest.point([0, 1], value, **args)
    second = forest.constant(value)
    archive = forest.dumps([first, second])
    target = Forest(Domain([2, 3]), range=kind, relation=relation, labeling=labeling)
    restored = target.loads(archive)
    assert len(restored) == 2
    assert restored[0].evaluate([0, 1], **args) == first.evaluate([0, 1], **args)
    assert restored[1].evaluate([1, 0], **args) == second.evaluate([1, 0], **args)
    assert len(target.loads(first.dumps())) == 1


def test_archive_mismatch_corruption_and_foreign_edges():
    forest = Forest(Domain([2]))
    edge = forest.point([0])
    archive = edge.dumps()
    with pytest.raises(ValueError):
        Forest(Domain([3])).loads(archive)
    corrupted = bytearray(archive)
    corrupted[-1] ^= 1
    with pytest.raises(ValueError):
        forest.loads(bytes(corrupted))
    with pytest.raises((ValueError, TypeError)):
        forest.dumps([Forest(Domain([2])).point([0])])
    assert edge.evaluate([0]) is True


def test_policies_apply_and_reject_invalid_combination():
    policies = Policies(storage=Storage.SPARSE, reduction=Reduction.QUASI_REDUCED)
    forest = Forest(Domain([2, 3]), policies=policies)
    edge = forest.point([1, 2])
    assert edge.evaluate([1, 2]) is True
    assert edge.cardinality() == 1
    with pytest.raises(ValueError):
        Forest(Domain([2]), policies=Policies(reduction=Reduction.IDENTITY_REDUCED))


def test_serialized_empty_collection_and_terminal_precision_mismatch():
    forest = Forest(Domain([2]))
    assert forest.loads(forest.dumps([])) == []
    domain = Domain([2])
    source = Forest(domain, range=Range.REAL, terminal_precision=0.0)
    target = Forest(domain, range=Range.REAL, terminal_precision=1e-5)
    with pytest.raises(ValueError):
        target.loads(source.constant(1.0).dumps())


def test_evplus_cardinality_counts_finite_assignments():
    forest = Forest(Domain([2, 3]), range=Range.INT, labeling=Labeling.EVPLUS)
    edge = forest.point([0, 1], 3, default=0)
    assert edge.cardinality() == 6
    if HAS_EXACT_CARDINALITY:
        assert edge.cardinality_exact() == 6
