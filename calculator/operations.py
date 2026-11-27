"""Core arithmetic operations and number formatting using exact Decimal math."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
from typing import Union

from .errors import DivisionByZeroError, DomainError, InvalidOperationError

NumberInput = Union[int, float, str, Decimal]

DEFAULT_PRECISION = 28
MIN_PRECISION = 1
MAX_PRECISION = 100
MAX_EXPONENT_ABS = 1000

PI = Decimal(
    "3.14159265358979323846264338327950288419716939937510"
    "582097494459230781640628620899862803482534211706798214808651328"
)
E = Decimal(
    "2.71828182845904523536028747135266249775724709369995"
    "957496696762772407663035354759457138217852516642742746639193200"
)

CONSTANTS: dict[str, Decimal] = {
    "pi": PI,
    "e": E,
}


def validate_precision(precision: int) -> int:
    """Validate that precision is an integer within [MIN_PRECISION, MAX_PRECISION]."""
    if isinstance(precision, bool) or not isinstance(precision, int):
        raise ValueError("Precision must be an integer between 1 and 100.")
    if precision < MIN_PRECISION or precision > MAX_PRECISION:
        raise ValueError(f"Precision must be between {MIN_PRECISION} and {MAX_PRECISION}.")
    return precision


def to_decimal(value: NumberInput) -> Decimal:
    """Convert a numeric input into a finite Decimal value."""
    if isinstance(value, bool):
        raise InvalidOperationError("Boolean values are not valid numeric operands.")

    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (DecimalException, ValueError) as exc:
        raise InvalidOperationError(f"Invalid numeric value: {value!r}") from exc

    if not dec.is_finite():
        raise DomainError(f"Non-finite numeric value is not supported: {value!r}")
    return dec


def format_decimal(value: Decimal) -> str:
    """Format a Decimal cleanly without unnecessary trailing zeros."""
    if not value.is_finite():
        raise DomainError("Cannot format non-finite numeric result.")
    if value == 0:
        return "0"

    digits = value.as_tuple().digits
    with localcontext() as ctx:
        # Preserve all significant digits regardless of the caller's global decimal context.
        ctx.prec = max(len(digits), 1)
        normalized = value.normalize()

    _, _, exponent = normalized.as_tuple()
    if isinstance(exponent, int) and -15 <= exponent <= 20:
        return format(normalized, "f")
    return str(normalized)


def _run_decimal_op(precision: int, op_name: str, fn: Callable[[], Decimal]) -> Decimal:
    """Execute a Decimal operation within precision context and map overflow/invalid errors."""
    validate_precision(precision)
    with localcontext() as ctx:
        ctx.prec = precision
        try:
            result = fn()
        except (DecimalException, OverflowError, ValueError) as exc:
            raise DomainError(f"{op_name} is out of domain or numeric range.") from exc

    if not result.is_finite():
        raise DomainError(f"{op_name} resulted in a non-finite number.")
    return result


def _inspect_integral_decimal(value: Decimal) -> tuple[bool, bool]:
    """Return (is_integer, is_odd) without precision truncation or huge int conversion."""
    _, digits, exp = value.as_tuple()
    if not isinstance(exp, int):
        return False, False
    if exp > 0:
        return True, False
    if exp == 0:
        return True, bool(digits) and (digits[-1] % 2 == 1)

    frac_len = -exp
    if frac_len >= len(digits):
        return all(d == 0 for d in digits), False
    if not all(d == 0 for d in digits[-frac_len:]):
        return False, False
    return True, digits[-frac_len - 1] % 2 == 1


def positive(value: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Apply unary plus within the active precision context."""
    num = to_decimal(value)
    return _run_decimal_op(precision, "Unary positive", lambda: +num)


def negate(value: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Apply unary negation within the active precision context."""
    num = to_decimal(value)
    return _run_decimal_op(precision, "Unary negation", lambda: -num)


def add(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the sum of two numbers."""
    a = to_decimal(left)
    b = to_decimal(right)
    return _run_decimal_op(precision, "Addition", lambda: a + b)


def subtract(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the difference between two numbers."""
    a = to_decimal(left)
    b = to_decimal(right)
    return _run_decimal_op(precision, "Subtraction", lambda: a - b)


def multiply(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the product of two numbers."""
    a = to_decimal(left)
    b = to_decimal(right)
    return _run_decimal_op(precision, "Multiplication", lambda: a * b)


def divide(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return left divided by right, raising DivisionByZeroError on zero divisor."""
    a = to_decimal(left)
    b = to_decimal(right)
    if b == 0:
        raise DivisionByZeroError("Division by zero is not allowed.")
    return _run_decimal_op(precision, "Division", lambda: a / b)


def floor_divide(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return integer floor division left // right."""
    a = to_decimal(left)
    b = to_decimal(right)
    if b == 0:
        raise DivisionByZeroError("Floor division by zero is not allowed.")
    return _run_decimal_op(precision, "Floor division", lambda: a // b)


def modulo(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the remainder of left divided by right."""
    a = to_decimal(left)
    b = to_decimal(right)
    if b == 0:
        raise DivisionByZeroError("Modulo by zero is not allowed.")
    return _run_decimal_op(precision, "Modulo", lambda: a % b)


def power(left: NumberInput, right: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Raise left to the power of right with domain, O(1) unit-base, and overflow guards."""
    validate_precision(precision)
    base = to_decimal(left)
    exponent = to_decimal(right)

    if base == 0:
        if exponent == 0:
            return Decimal(1)
        if exponent < 0:
            raise DomainError("Zero cannot be raised to a negative power.")
        return Decimal(0)

    if base == 1:
        return Decimal(1)

    is_integer_exp, is_odd_exp = _inspect_integral_decimal(exponent)

    if base == -1:
        if not is_integer_exp:
            raise DomainError("Negative base cannot be raised to a non-integer power.")
        return Decimal(-1) if is_odd_exp else Decimal(1)

    if abs(exponent) > MAX_EXPONENT_ABS:
        raise DomainError(f"Exponent {exponent} exceeds safe calculation bounds.")

    if base < 0 and not is_integer_exp:
        raise DomainError("Negative base cannot be raised to a non-integer power.")

    return _run_decimal_op(
        precision,
        f"Power operation ({base} ^ {exponent})",
        lambda: base ** int(exponent) if is_integer_exp else base ** exponent,
    )


def sqrt(value: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the non-negative square root of value."""
    num = to_decimal(value)
    if num < 0:
        raise DomainError("Square root of a negative number is not defined in real numbers.")
    return _run_decimal_op(precision, "Square root", num.sqrt)


def absolute(value: NumberInput, precision: int = DEFAULT_PRECISION) -> Decimal:
    """Return the absolute value."""
    num = to_decimal(value)
    return _run_decimal_op(precision, "Absolute value", lambda: +abs(num))


def round_value(
    value: NumberInput,
    digits: NumberInput = 0,
    precision: int = DEFAULT_PRECISION,
) -> Decimal:
    """Round value to the requested number of decimal places (half away from zero)."""
    num = to_decimal(value)
    digits_dec = to_decimal(digits)
    is_int_digits, _ = _inspect_integral_decimal(digits_dec)
    if not is_int_digits:
        raise DomainError("Rounding digits must be an integer.")
    if abs(digits_dec) > 20:
        raise DomainError("Rounding digits must be between -20 and 20.")
    places = int(digits_dec)

    # Construct the exact power-of-10 quantum so negative places (e.g. -2 -> 1E+2) round properly.
    quant = Decimal((0, (1,), -places))
    return _run_decimal_op(
        precision,
        "Rounding",
        lambda: num.quantize(quant, rounding=ROUND_HALF_UP),
    )


BinaryOp = Callable[[NumberInput, NumberInput, int], Decimal]

BINARY_OPERATORS: dict[str, BinaryOp] = {
    "+": add,
    "-": subtract,
    "*": multiply,
    "/": divide,
    "//": floor_divide,
    "%": modulo,
    "^": power,
    "**": power,
}

FUNCTIONS: dict[str, tuple[Callable[..., Decimal], tuple[int, int]]] = {
    "sqrt": (sqrt, (1, 1)),
    "abs": (absolute, (1, 1)),
    "round": (round_value, (1, 2)),
}
