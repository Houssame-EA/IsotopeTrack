"""Equations of isotopes, such as ``56Fe / 48Ti`` or ``(Fe + Al) / Si``."""

import ast
import operator
import re

import numpy as np

from results.utils_sort import extract_mass_and_element

OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.UAdd: operator.pos, ast.USub: operator.neg,
}

FUNCTIONS = {
    "log": np.log10, "ln": np.log, "sqrt": np.sqrt, "abs": np.abs, "pow": np.power,
    "min": lambda *values: np.minimum.reduce(np.broadcast_arrays(*values)),
    "max": lambda *values: np.maximum.reduce(np.broadcast_arrays(*values)),
}
"""What an equation can use besides ``+ - * /``, ``^`` and parentheses."""

ISOTOPE = re.compile(r"(?<![\w.])(\d{1,3}[A-Z][a-z]?|[A-Z][a-z]?)(?![\w(])")
"""An isotope or an element in an equation."""


class EquationError(ValueError):
    """An equation that cannot be worked out; the text says why."""


def isotopes_of(equation, known):
    """The isotopes in an equation.

    Args:
        equation (str): The equation. An element without a mass stands for its
            isotope, when only one of them was measured.
        known (Iterable[str]): The isotopes that were measured.

    Returns:
        dict: What stands in the equation → the isotope.

    Raises:
        EquationError: When something in it is not known.
    """
    names = {isotope: isotope for isotope in known}
    by_element = {}
    for isotope in names:
        by_element.setdefault(extract_mass_and_element(isotope)[1], []).append(isotope)
    found = {}
    for written in dict.fromkeys(ISOTOPE.findall(equation)):
        choices = [names[written]] if written in names else by_element.get(written, [])
        if len(choices) != 1:
            raise EquationError(f"{written} can be {' or '.join(choices)}" if choices
                                else f"{written} was not measured")
        found[written] = choices[0]
    return found


def work_out(equation, columns):
    """The value of an equation for each particle.

    Args:
        equation (str): The equation.
        columns (dict): Isotope → its value in each particle.

    Returns:
        numpy.ndarray: The values. NaN or infinite where there is none, such as
        after a division by zero.

    Raises:
        EquationError: When the equation cannot be worked out.
    """
    isotopes = isotopes_of(equation, columns)
    places = {written: f"_{place}" for place, written in enumerate(isotopes)}
    values = {places[written]: columns[isotope] for written, isotope in isotopes.items()}
    text = ISOTOPE.sub(lambda match: places[match.group(1)], equation).replace("^", "**").strip()
    try:
        tree = ast.parse(text, mode="eval").body
    except (SyntaxError, ValueError):
        raise EquationError("it is not complete or has a sign too much") from None
    with np.errstate(all="ignore"):
        found = _value_of(tree, values)
    size = len(next(iter(columns.values()), ()))
    return np.broadcast_to(np.asarray(found, dtype=float), size).copy()


def _value_of(node, values):
    """The value of a part of an equation."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_value_of(node.left, values), _value_of(node.right, values))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_value_of(node.operand, values))
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in FUNCTIONS and node.args and not node.keywords:
        try:
            return FUNCTIONS[node.func.id](*(_value_of(part, values) for part in node.args))
        except TypeError:
            raise EquationError(f"{node.func.id}() needs other values") from None
    raise EquationError(f"{ast.unparse(node)} is not understood")
