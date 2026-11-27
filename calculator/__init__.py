"""Modular calculator package exposing exact Decimal evaluation and CLI."""

from .engine import CalculatorEngine, HistoryEntry
from .errors import (
    CalculatorError,
    DivisionByZeroError,
    DomainError,
    InvalidExpressionError,
    InvalidOperationError,
)
from .operations import BINARY_OPERATORS, CONSTANTS, FUNCTIONS, format_decimal
from .parser import evaluate_expression

__all__ = [
    "BINARY_OPERATORS",
    "CONSTANTS",
    "CalculatorEngine",
    "CalculatorError",
    "DivisionByZeroError",
    "DomainError",
    "FUNCTIONS",
    "HistoryEntry",
    "InvalidExpressionError",
    "InvalidOperationError",
    "evaluate_expression",
    "format_decimal",
]
