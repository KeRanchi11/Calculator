"""Unit tests for core arithmetic operations and formatting."""

from decimal import Decimal
import unittest

from calculator.errors import DivisionByZeroError, DomainError, InvalidOperationError
from calculator.operations import (
    absolute,
    add,
    divide,
    floor_divide,
    format_decimal,
    modulo,
    multiply,
    negate,
    power,
    round_value,
    sqrt,
    subtract,
    to_decimal,
)


class TestOperations(unittest.TestCase):
    def test_basic_arithmetic(self) -> None:
        self.assertEqual(add(2, 3), Decimal("5"))
        self.assertEqual(subtract(10, 4), Decimal("6"))
        self.assertEqual(multiply(3, 7), Decimal("21"))
        self.assertEqual(divide(9, 2), Decimal("4.5"))
        self.assertEqual(floor_divide(9, 2), Decimal("4"))
        self.assertEqual(modulo(10, 3), Decimal("1"))
        self.assertEqual(power(2, 5), Decimal("32"))
        self.assertEqual(negate(5), Decimal("-5"))

    def test_exact_decimal_precision(self) -> None:
        self.assertEqual(add(0.1, 0.2), Decimal("0.3"))
        self.assertEqual(format_decimal(Decimal("100.00")), "100")
        self.assertEqual(format_decimal(Decimal("2.500")), "2.5")
        self.assertEqual(format_decimal(Decimal("-0.0")), "0")

    def test_division_and_modulo_by_zero(self) -> None:
        with self.assertRaises(DivisionByZeroError):
            divide(5, 0)
        with self.assertRaises(DivisionByZeroError):
            floor_divide(5, "0.0")
        with self.assertRaises(DivisionByZeroError):
            modulo(5, 0)

    def test_power_domain_guards_and_unit_bases(self) -> None:
        self.assertEqual(power(0, 0), Decimal("1"))
        self.assertEqual(power(0, "1e10000000"), Decimal("0"))
        self.assertEqual(power(1, "1e10000000"), Decimal("1"))
        self.assertEqual(power(1, "0.5"), Decimal("1"))
        self.assertEqual(power(-1, "1e500000"), Decimal("1"))
        self.assertEqual(power(-1, "1000000000000000000000000000001"), Decimal("-1"))
        self.assertEqual(power(-1, "2.00"), Decimal("1"))
        self.assertEqual(power(-1, "3.00"), Decimal("-1"))
        self.assertEqual(power(2, -2), Decimal("0.25"))
        self.assertEqual(power(-2, 3), Decimal("-8"))
        self.assertEqual(power(9, "0.5"), Decimal("3"))

        with self.assertRaises(DomainError):
            power(0, -1)
        with self.assertRaises(DomainError):
            power(-4, "0.5")
        with self.assertRaises(DomainError):
            power(-1, "1.5")
        with self.assertRaises(DomainError):
            power(2, 5000)

    def test_functions_and_negative_rounding(self) -> None:
        self.assertEqual(sqrt(25), Decimal("5"))
        self.assertEqual(absolute(-12.5), Decimal("12.5"))
        self.assertEqual(round_value("3.14159", 2), Decimal("3.14"))
        self.assertEqual(round_value("2.5"), Decimal("3"))
        self.assertEqual(round_value(1234, -2), Decimal("1200"))
        self.assertEqual(format_decimal(round_value(1234, -2)), "1200")
        self.assertEqual(round_value(1250, -2), Decimal("1300"))
        self.assertEqual(round_value(-1234, -2), Decimal("-1200"))

        with self.assertRaises(DomainError):
            sqrt(-1)
        with self.assertRaises(DomainError):
            round_value("1.23", "1.5")
        with self.assertRaises(DomainError):
            round_value("1e50", 2)

    def test_decimal_overflow_and_invalid_op_mapped_to_domain_error(self) -> None:
        with self.assertRaises(DomainError):
            floor_divide("1e100", 1)
        with self.assertRaises(DomainError):
            modulo("1e100", 3)
        with self.assertRaises(DomainError):
            multiply("1e999999999", "1e999999999")
        with self.assertRaises(DomainError):
            add("1e999999999", "1e999999999")
        with self.assertRaises(DomainError):
            divide("1e999999999", "1e-10")

    def test_input_validation(self) -> None:
        with self.assertRaises(InvalidOperationError):
            to_decimal(True)
        with self.assertRaises(InvalidOperationError):
            to_decimal("abc")
        with self.assertRaises(DomainError):
            to_decimal("NaN")
        with self.assertRaises(DomainError):
            to_decimal("Infinity")


if __name__ == "__main__":
    unittest.main()
