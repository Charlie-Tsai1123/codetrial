"""Experimental numeric boundary testing.

NUMBER, SUBJECT and bound_value are reused from PR #829
by Patriciaath999, at commit 83bd90da67148439509b541a9ff8d26b8b6d6fae.

https://github.com/sysprog21/codetrial/pull/829

The structured range parser and boundary mutation support
are experimental extensions.
"""

import re
from dataclasses import dataclass


NUMBER = r"-?\d+(?:\^\d+)?(?: \* \d+(?:\^\d+)?)?"
SUBJECT = r"[A-Za-z_]\w*(?:\.length)?"


def bound_value(text: str) -> int:
    """The integer a bound such as `-3 * 10^4` or `-2^31` writes."""
    sign = -1 if text.startswith("-") else 1
    value = 1
    for factor in text.removeprefix("-").split(" * "):
        base, _, power = factor.partition("^")
        value *= int(base) ** int(power or 1)
    return sign * value


# Extend the original subject grammar with array elements.
ELEMENT_SUBJECT = r"[A-Za-z_]\w*\[i\]"
RANGE_SUBJECT = rf"(?:{SUBJECT}|{ELEMENT_SUBJECT})"

NUMERIC_RANGE = re.compile(rf"({NUMBER}) <= ({RANGE_SUBJECT}) <= ({NUMBER})")


@dataclass(frozen=True)
class NumericBound:
    parameter: str
    argument_index: int
    target: str
    lower: int
    upper: int


def parse_numeric_bound(constraint, judge):
    """Parse an independent inclusive numeric range."""
    match = NUMERIC_RANGE.fullmatch(constraint.strip())

    if match is None or judge.get("kind") != "function":
        return None

    lower_text, subject, upper_text = match.groups()

    if subject.endswith(".length"):
        parameter = subject.removesuffix(".length")
        target = "length"
    elif subject.endswith("[i]"):
        parameter = subject.removesuffix("[i]")
        target = "element"
    else:
        parameter = subject
        target = "scalar"

    names = judge.get("paramNames", [])
    types = judge.get("paramTypes", [])

    if parameter not in names:
        return None

    index = names.index(parameter)

    if index >= len(types):
        return None

    type_name = types[index]

    if target == "scalar" and type_name != "integer":
        return None

    if target == "element" and type_name != "integer[]":
        return None

    if target == "length" and not re.fullmatch(
        r"integer(?:\[\])+",
        type_name,
    ):
        return None

    lower = bound_value(lower_text)
    upper = bound_value(upper_text)

    if lower > upper:
        raise ValueError(f"inverted range: {constraint}")

    return NumericBound(
        parameter,
        index,
        target,
        lower,
        upper,
    )


def boundary_mutations(bound, args):
    """Generate one-slot mutations just outside a numeric range.

    The seed is an existing valid judge case. Length constraints
    are deliberately excluded from this experiment.
    """
    if bound.target == "length":
        return

    index = bound.argument_index
    original = args[index]

    boundaries = (
        ("below", bound.lower - 1),
        ("above", bound.upper + 1),
    )

    if bound.target == "scalar":
        if type(original) is not int:
            raise ValueError("expected an integer seed")

        if not bound.lower <= original <= bound.upper:
            raise ValueError("seed violates its numeric range")

        for side, replacement in boundaries:
            mutated = args.copy()
            mutated[index] = replacement

            yield side, (index,), mutated

    elif bound.target == "element":
        if type(original) is not list:
            raise ValueError("expected an array seed")

        for offset, item in enumerate(original):
            if type(item) is not int:
                raise ValueError("expected an integer element")

            if not bound.lower <= item <= bound.upper:
                raise ValueError("seed violates its element range")

            for side, replacement in boundaries:
                mutated = args.copy()
                array = original.copy()

                array[offset] = replacement
                mutated[index] = array

                yield side, (index, offset), mutated

    else:
        raise ValueError(f"unknown target: {bound.target}")
