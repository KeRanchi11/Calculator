"""Custom exception hierarchy for the calculator package."""


class CalculatorError(Exception):
    """Base exception for all calculator errors."""


class DivisionByZeroError(CalculatorError):
    """Raised when attempting to divide or take modulo by zero."""


class DomainError(CalculatorError):
    """Raised when an input value falls outside an operation's valid domain."""


class InvalidOperationError(CalculatorError):
    """Raised when an unsupported operator or invalid operand is requested."""


class InvalidExpressionError(CalculatorError):
    """Raised when a mathematical expression cannot be tokenized or parsed."""
