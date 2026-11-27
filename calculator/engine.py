"""Stateful calculator engine managing evaluation, history, and last result."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import InvalidOperationError
from .operations import BINARY_OPERATORS, DEFAULT_PRECISION, NumberInput, format_decimal, validate_precision
from .parser import evaluate_expression


@dataclass(frozen=True)
class HistoryEntry:
    """Immutable record of a completed calculation."""

    expression: str
    result: Decimal
    formatted_result: str


class CalculatorEngine:
    """Evaluates expressions and binary operations while keeping history."""

    def __init__(self, precision: int = DEFAULT_PRECISION) -> None:
        self._precision = validate_precision(precision)
        self._history: list[HistoryEntry] = []
        self._last_result: Decimal | None = None

    @property
    def precision(self) -> int:
        return self._precision

    def set_precision(self, precision: int) -> None:
        """Update calculation precision while preserving existing history and last_result."""
        self._precision = validate_precision(precision)

    @property
    def last_result(self) -> Decimal | None:
        return self._last_result

    @property
    def history(self) -> tuple[HistoryEntry, ...]:
        return tuple(self._history)

    def evaluate(self, expression: str) -> Decimal:
        """Evaluate an expression string and record the result in history."""
        variables: dict[str, Decimal] = {}
        if self._last_result is not None:
            variables["ans"] = self._last_result

        result = evaluate_expression(expression, variables=variables, precision=self._precision)
        self._record(expression.strip(), result)
        return result

    def calculate(self, operator: str, left: NumberInput, right: NumberInput) -> Decimal:
        """Execute a single binary operation directly and record it in history."""
        op_func = BINARY_OPERATORS.get(operator)
        if op_func is None:
            supported = ", ".join(BINARY_OPERATORS)
            raise InvalidOperationError(f"Unsupported operator {operator!r}. Supported: {supported}")

        result = op_func(left, right, self._precision)
        self._record(f"{left} {operator} {right}", result)
        return result

    def clear_history(self) -> None:
        """Clear saved history entries while keeping last_result intact."""
        self._history.clear()

    def reset(self) -> None:
        """Clear both saved history and last_result."""
        self._history.clear()
        self._last_result = None

    def _record(self, expression: str, result: Decimal) -> None:
        self._last_result = result
        self._history.append(
            HistoryEntry(
                expression=expression,
                result=result,
                formatted_result=format_decimal(result),
            )
        )
