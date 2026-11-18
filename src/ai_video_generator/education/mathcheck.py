"""Deterministic mathematics checks for the educational benchmark.

Supported problem families are deliberately small and explicit: rational
arithmetic, one-variable linear equations, substitution, rectangle/circle/
triangle geometry, coordinate distance, triangle angles, percentage, and a
small set of unit conversions. Anything else is marked ``needs_review`` rather
than guessed correct.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Mapping

_MISSING = object()


class MathCheckError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MathCheckOutcome:
    check_id: str
    status: str  # pass | fail | needs_review
    message: str
    expected: str | None = None
    observed: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "status": self.status,
            "message": self.message,
            "expected": self.expected,
            "observed": self.observed,
            "details": self.details,
        }


def _fraction(value: Any) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise MathCheckError("boolean is not a number")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise MathCheckError("non-finite number")
        return Fraction(str(value))
    if isinstance(value, str):
        text = value.strip().replace(" ", "")
        if not text:
            raise MathCheckError("empty number")
        try:
            return Fraction(text)
        except ValueError as exc:
            raise MathCheckError(f"not a finite number: {value!r}") from exc
    raise MathCheckError(f"unsupported numeric value: {type(value).__name__}")


def _format(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def _eval_ast(node: ast.AST, variables: Mapping[str, Fraction]) -> Fraction:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return _fraction(node.value)
        raise MathCheckError("only numeric constants are supported")
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise MathCheckError(f"unknown variable {node.id!r}")
        return variables[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval_ast(node.operand, variables)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp):
        left = _eval_ast(node.left, variables)
        right = _eval_ast(node.right, variables)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise MathCheckError("division by zero")
            return left / right
        if isinstance(node.op, ast.Pow):
            if right.denominator != 1:
                raise MathCheckError("only integer exponents are supported")
            exponent = int(right)
            if abs(exponent) > 32:
                raise MathCheckError("exponent is too large")
            return left**exponent
    raise MathCheckError("unsupported expression syntax")


def evaluate_expression(
    expression: str, variables: Mapping[str, Any] | None = None
) -> Fraction:
    if not isinstance(expression, str) or not expression.strip():
        raise MathCheckError("expression must not be blank")
    cleaned = expression.replace("^", "**")
    vars_fraction = {
        str(name): _fraction(value) for name, value in (variables or {}).items()
    }
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise MathCheckError(f"invalid expression: {expression!r}") from exc
    return _eval_ast(tree, vars_fraction)


def _linear_coefficients(expression: str) -> tuple[Fraction, Fraction]:
    """Return (a, b) for an expression that is linear in a single variable."""
    cleaned = expression.replace("^", "**")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise MathCheckError(f"invalid linear expression: {expression!r}") from exc

    def collect(node: ast.AST) -> dict[str, Fraction]:
        if isinstance(node, ast.Expression):
            return collect(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return {"": _fraction(node.value)}
            raise MathCheckError("unsupported constant")
        if isinstance(node, ast.Name):
            return {node.id: Fraction(1)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            values = collect(node.operand)
            return values if isinstance(node.op, ast.UAdd) else {
                key: -value for key, value in values.items()
            }
        if isinstance(node, ast.BinOp):
            left = collect(node.left)
            right = collect(node.right)
            left_var = {key for key in left if key}
            right_var = {key for key in right if key}
            if isinstance(node.op, ast.Add):
                result = dict(left)
                for key, value in right.items():
                    result[key] = result.get(key, Fraction(0)) + value
                return result
            if isinstance(node.op, ast.Sub):
                result = dict(left)
                for key, value in right.items():
                    result[key] = result.get(key, Fraction(0)) - value
                return result
            if isinstance(node.op, ast.Mult):
                if left_var and right_var:
                    raise MathCheckError("nonlinear multiplication")
                variable_side = left if left_var else right if right_var else None
                constant_side = right if left_var else left if right_var else None
                if variable_side is None:
                    return {"": left.get("", Fraction(0)) * right.get("", Fraction(0))}
                assert constant_side is not None
                factor = constant_side.get("", Fraction(0))
                return {key: value * factor for key, value in variable_side.items()}
            if isinstance(node.op, ast.Div):
                if right_var:
                    raise MathCheckError("division by a variable")
                divisor = right.get("", Fraction(0))
                if divisor == 0:
                    raise MathCheckError("division by zero")
                return {key: value / divisor for key, value in left.items()}
        raise MathCheckError("expression is not linear")

    coefficients = collect(tree)
    variables = {key for key in coefficients if key}
    if len(variables) > 1:
        raise MathCheckError("linear expression must use at most one variable")
    if not variables:
        return Fraction(0), coefficients.get("", Fraction(0))
    variable = next(iter(variables))
    return coefficients.get(variable, Fraction(0)), coefficients.get("", Fraction(0))


def solve_linear_equation(equation: str) -> tuple[str, Fraction, str]:
    if "=" not in equation:
        raise MathCheckError("linear equation must contain '='")
    left, right = (part.strip() for part in equation.split("=", 1))
    a1, b1 = _linear_coefficients(left)
    a2, b2 = _linear_coefficients(right)
    if a1 == a2:
        raise MathCheckError("equation is not solvable as a unique linear equation")
    solution = (b2 - b1) / (a1 - a2)
    # Identify the variable name from the original equations.
    names = {
        node.id
        for side in (left, right)
        for node in ast.walk(ast.parse(side.replace("^", "**"), mode="eval"))
        if isinstance(node, ast.Name)
    }
    if len(names) != 1:
        raise MathCheckError("linear equation must use exactly one variable")
    return next(iter(names)), solution, _format(solution)


_GEOMETRY = {
    "rectangle_area": lambda values: _fraction(values["width"]) * _fraction(values["height"]),
    "rectangle_perimeter": lambda values: 2
    * (_fraction(values["width"]) + _fraction(values["height"])),
    "triangle_area": lambda values: _fraction(values["base"])
    * _fraction(values["height"])
    / 2,
    "circle_area": lambda values: Fraction(
        str(math.pi * float(_fraction(values["radius"]) ** 2))
    ),
    "circle_circumference": lambda values: Fraction(
        str(2 * math.pi * float(_fraction(values["radius"])))
    ),
}

_UNIT_TO_BASE = {
    "mm": Fraction(1, 1000),
    "cm": Fraction(1, 100),
    "m": Fraction(1),
    "km": Fraction(1000),
    "mg": Fraction(1, 1000),
    "g": Fraction(1),
    "kg": Fraction(1000),
    "s": Fraction(1),
    "min": Fraction(60),
    "h": Fraction(3600),
}


def evaluate_math_check(spec: Mapping[str, Any]) -> MathCheckOutcome:
    """Evaluate one benchmark math specification."""
    if not isinstance(spec, Mapping):
        return MathCheckOutcome("?", "needs_review", "math check must be an object")
    check_id = str(spec.get("check_id") or "math-check")
    kind = str(spec.get("kind") or "")
    expected = spec.get("expected")
    try:
        if kind in {"arithmetic", "fraction_arithmetic", "expression_value"}:
            expression = str(spec.get("expression") or "")
            variables = spec.get("variables") or {}
            observed = evaluate_expression(expression, variables)
            return _compare(check_id, observed, expected, kind, expression)
        if kind == "linear_equation":
            equation = str(spec.get("equation") or "")
            variable, solution, formatted = solve_linear_equation(equation)
            return _compare(
                check_id,
                solution,
                expected,
                kind,
                equation,
                details={"variable": variable, "formatted_solution": formatted},
            )
        if kind == "equation_chain":
            steps = spec.get("steps") or []
            if not isinstance(steps, list) or not steps:
                raise MathCheckError("equation_chain requires steps")
            current = None
            for index, step in enumerate(steps):
                if not isinstance(step, Mapping):
                    raise MathCheckError("equation_chain steps must be objects")
                equation = str(step.get("equation") or "")
                result = step.get("result")
                if "=" not in equation:
                    raise MathCheckError("equation_chain steps need equations")
                variable, solution, formatted = solve_linear_equation(equation)
                current = (variable, solution, formatted)
                if result is not None:
                    result_text = str(result)
                    if "=" in result_text:
                        try:
                            r_var, r_solution, _ = solve_linear_equation(result_text)
                        except MathCheckError:
                            # Numeric equality such as 3/5 can still be checked
                            # against the left/right values of the current line.
                            left, right = equation.split("=", 1)
                            if evaluate_expression(left.strip()) != evaluate_expression(
                                result_text
                            ):
                                return MathCheckOutcome(
                                    check_id,
                                    "fail",
                                    f"step {index + 1} result does not match the equation",
                                    expected=equation,
                                    observed=result_text,
                                )
                        else:
                            if r_var != variable or r_solution != solution:
                                return MathCheckOutcome(
                                    check_id,
                                    "fail",
                                    f"step {index + 1} is not an equivalent transformation",
                                    expected=_format(solution),
                                    observed=_format(r_solution),
                                )
            if current is None:
                raise MathCheckError("equation_chain produced no solution")
            return _compare(
                check_id,
                current[1],
                expected,
                kind,
                str(steps[-1].get("equation") or ""),
                details={"variable": current[0], "formatted_solution": current[2]},
            )
        if kind == "rectangle_area":
            observed = _GEOMETRY["rectangle_area"](spec)
            return _compare(check_id, observed, expected, kind, "rectangle area")
        if kind == "rectangle_perimeter":
            observed = _GEOMETRY["rectangle_perimeter"](spec)
            return _compare(check_id, observed, expected, kind, "rectangle perimeter")
        if kind == "triangle_area":
            observed = _GEOMETRY["triangle_area"](spec)
            return _compare(check_id, observed, expected, kind, "triangle area")
        if kind in {"circle_area", "circle_circumference"}:
            observed = _GEOMETRY[kind](spec)
            target = _fraction(expected)
            tolerance = spec.get("tolerance")
            if tolerance is None:
                tolerance = max(Fraction(1, 100), abs(target) * Fraction(1, 100))
            delta = abs(observed - target)
            status = "pass" if delta <= _fraction(tolerance) else "fail"
            return MathCheckOutcome(
                check_id,
                status,
                f"computed {kind} is {float(observed):.6f}",
                expected=_format(target),
                observed=f"{float(observed):.6f}",
                details={"absolute_delta": float(delta)},
            )
        if kind == "coordinate_distance":
            points = spec.get("points") or []
            if not isinstance(points, list) or len(points) != 2:
                raise MathCheckError("coordinate_distance requires two points")
            (x1, y1), (x2, y2) = points
            dx = _fraction(x2) - _fraction(x1)
            dy = _fraction(y2) - _fraction(y1)
            squared = dx * dx + dy * dy
            if squared < 0:
                raise MathCheckError("negative squared distance")
            observed = Fraction(str(math.sqrt(float(squared))))
            target = _fraction(expected)
            tolerance = _fraction(spec.get("tolerance", "0.000001"))
            delta = abs(observed - target)
            return MathCheckOutcome(
                check_id,
                "pass" if delta <= tolerance else "fail",
                "coordinate distance computed",
                expected=_format(target),
                observed=f"{float(observed):.9f}",
                details={"absolute_delta": float(delta)},
            )
        if kind == "triangle_angles":
            angles = spec.get("angles") or []
            if not isinstance(angles, list):
                raise MathCheckError("triangle_angles requires a list")
            observed = Fraction(180) - sum((_fraction(item) for item in angles), Fraction(0))
            return _compare(check_id, observed, expected, kind, "triangle angle sum")
        if kind == "percentage":
            value = _fraction(spec.get("value"))
            whole = _fraction(spec.get("whole"))
            observed = value * whole / 100
            return _compare(check_id, observed, expected, kind, "percentage")
        if kind == "unit_conversion":
            value = _fraction(spec.get("value"))
            source = str(spec.get("from") or "")
            target = str(spec.get("to") or "")
            if source not in _UNIT_TO_BASE or target not in _UNIT_TO_BASE:
                raise MathCheckError("unsupported unit conversion")
            observed = value * _UNIT_TO_BASE[source] / _UNIT_TO_BASE[target]
            return _compare(check_id, observed, expected, kind, f"{source}->{target}")
    except MathCheckError as exc:
        return MathCheckOutcome(
            check_id,
            "needs_review",
            f"unsupported or unverifiable math check: {exc}",
            expected=str(expected) if expected is not None else None,
            details={"kind": kind},
        )
    return MathCheckOutcome(
        check_id,
        "needs_review",
        f"unsupported math check kind: {kind!r}",
        expected=str(expected) if expected is not None else None,
    )


def _compare(
    check_id: str,
    observed: Fraction,
    expected: Any,
    kind: str,
    expression: str,
    *,
    details: dict[str, Any] | None = None,
) -> MathCheckOutcome:
    if expected is _MISSING or expected is None:
        return MathCheckOutcome(
            check_id,
            "needs_review",
            "no expected value was supplied",
            observed=_format(observed),
        )
    try:
        target = _fraction(expected)
    except MathCheckError as exc:
        return MathCheckOutcome(
            check_id,
            "needs_review",
            f"expected value is not numeric: {exc}",
            observed=_format(observed),
        )
    status = "pass" if observed == target else "fail"
    return MathCheckOutcome(
        check_id,
        status,
        f"{kind} check {'matched' if status == 'pass' else 'did not match'}",
        expected=_format(target),
        observed=_format(observed),
        details={"expression": expression, **(details or {})},
    )


__all__ = [
    "MathCheckError",
    "MathCheckOutcome",
    "evaluate_expression",
    "evaluate_math_check",
    "solve_linear_equation",
]
