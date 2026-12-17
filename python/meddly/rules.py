"""Build decision diagrams from ordered, possibly overlapping patterns."""

from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Any, Iterable

from ._native import DONT_CARE, DONT_CHANGE, Edge, Forest, Labeling, Range


@dataclass(frozen=True)
class _Rule:
    assignment: tuple[int, ...]
    value: bool | int | float
    to: tuple[int, ...] | None
    priority: int


class RuleSet:
    """Collect patterns and compile them into a diagram in a given forest.

    Rules are applied in increasing priority order. Among rules with equal
    priority, the last added matching rule wins. The default value is used
    where no rule matches. Compilation leaves the rule set unchanged and
    returns an independent edge each time.

    Patterns use the same level order as ``Forest.point``. ``DONT_CARE``
    matches any value. For relations, ``to`` supplies the primed pattern and
    may contain ``DONT_CHANGE`` to require the corresponding source value.
    Numeric rules require a multi-terminal forest. Real forests must use
    ``terminal_precision=0`` to disable MEDDLY's rounding during reduction.
    Values are still limited to native floating-point precision.
    """

    def __init__(self, forest: Forest, *, default: bool | int | float | None = None):
        if not isinstance(forest, Forest):
            raise TypeError("forest must be a Forest")
        if forest.range != Range.BOOL and forest.labeling != Labeling.MULTI_TERMINAL:
            raise ValueError("numeric rules require a multi-terminal forest")
        if forest.range == Range.REAL and forest.terminal_precision != 0:
            raise ValueError("real rules require a forest with terminal_precision=0")
        self._forest = forest
        self._default = self._value(default, one=False)
        self._rules: list[_Rule] = []

    @property
    def forest(self) -> Forest:
        """The forest in which compiled edges are stored."""
        return self._forest

    def _value(self, value: Any, *, one: bool) -> bool | int | float:
        kind = self._forest.range
        if value is None:
            value = bool(one) if kind == Range.BOOL else int(one)
        if kind == Range.BOOL:
            if not isinstance(value, bool):
                raise TypeError("boolean forests require bool values")
        elif kind == Range.INT:
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError("integer forests require int values")
            # MEDDLY's multi-terminal node handles reserve one bit for the
            # terminal tag and one for the sign in the supported build.
            if not -(1 << 30) <= value < (1 << 30):
                raise ValueError("integer value does not fit a MEDDLY terminal")
        elif kind == Range.REAL:
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise TypeError("real forests require int or float values")
            try:
                value = float(value)
            except OverflowError as exc:
                raise ValueError("real value does not fit a native float") from exc
            if not math.isfinite(value) or abs(value) > 3.4028234663852886e38:
                raise ValueError("real value must be finite and fit a native float")
            # A terminal handle also discards the least significant float bit.
            bits = struct.unpack("I", struct.pack("f", value))[0]
            if value != 0 and (bits & 0x7ffffffe) == 0:
                raise ValueError("real value underflows a MEDDLY terminal")
        else:
            raise ValueError("unsupported forest range")
        return value

    def _pattern(self, values: Iterable[int], *, primed: bool) -> tuple[int, ...]:
        pattern = tuple(values)
        bounds = self._forest.domain.bounds
        if len(pattern) != len(bounds):
            raise ValueError("pattern length must match the domain")
        for value, bound in zip(pattern, bounds):
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError("pattern entries must be integers")
            if value == DONT_CARE or (primed and value == DONT_CHANGE):
                continue
            if not 0 <= value < bound:
                raise ValueError("pattern value outside domain")
        return pattern

    def add(
        self,
        assignment: Iterable[int],
        value: bool | int | float | None = None,
        *,
        to: Iterable[int] | None = None,
        priority: int = 0,
    ) -> RuleSet:
        """Append a rule and return this set for chaining.

        ``value`` defaults to true or one according to the forest range.
        Relations require ``to``. Higher priorities override lower ones.
        Invalid rules leave the collection unchanged.
        """
        if not isinstance(priority, int) or isinstance(priority, bool):
            raise TypeError("priority must be an integer")
        source = self._pattern(assignment, primed=False)
        if self._forest.relation:
            if to is None:
                raise ValueError("relation rules require a 'to' pattern")
            dest = self._pattern(to, primed=True)
        else:
            if to is not None:
                raise ValueError("'to' is only valid for relation rules")
            dest = None
        rule = _Rule(source, self._value(value, one=True), dest, priority)
        self._rules.append(rule)
        return self

    def compile(self) -> Edge:
        """Compile the current rules, preserving them for later reuse.

        An empty collection produces a constant edge with the default value.
        Native operations construct the diagram without enumerating states.
        """
        forest = self._forest
        result = forest.constant(self._default)
        boolean = forest.range == Range.BOOL
        one = True if boolean else 1
        for rule in sorted(self._rules, key=lambda item: item.priority):
            mask = forest.point(rule.assignment, one, to=rule.to)
            if boolean:
                result = (result | mask) if rule.value else (result - mask)
            else:
                # Replace every matching value, including with zero. The mask
                # and replacement use the same forest as the result.
                keep = forest.constant(one) - mask
                replacement = mask * forest.constant(rule.value)
                result = result * keep + replacement
        return result
