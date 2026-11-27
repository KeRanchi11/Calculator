"""Unit tests for the expression tokenizer and recursive-descent parser."""

from decimal import Decimal, localcontext
import unittest

from calculator.errors import DivisionByZeroError, DomainError, InvalidExpressionError
from calculator.operations import format_decimal
from calculator.parser import MAX_DEPTH, evaluate_expression


class TestParser(unittest.TestCase):
    def test_precedence_and_parentheses(self) -> None:
        self.assertEqual(evaluate_expression("2 + 3 * 4"), Decimal("14"))
        self.assertEqual(evaluate_expression("(2 + 3) * 4"), Decimal("20"))
        self.assertEqual(evaluate_expression("10 - 3 - 2"), Decimal("5"))
        self.assertEqual(evaluate_expression("20 / 5 * 2"), Decimal("8"))
        self.assertEqual(evaluate_expression("17 // 5 + 17 % 5"), Decimal("5"))

    def test_unary_and_exponentiation_precedence(self) -> None:
        self.assertEqual(evaluate_expression("--5"), Decimal("5"))
        self.assertEqual(evaluate_expression("-2^2"), Decimal("-4"))
        self.assertEqual(evaluate_expression("(-2)^2"), Decimal("4"))
        self.assertEqual(evaluate_expression("2^-2"), Decimal("0.25"))
        self.assertEqual(evaluate_expression("2 ^ 3 ^ 2"), Decimal("512"))
        self.assertEqual(evaluate_expression("2 ** 3 ** 2"), Decimal("512"))

    def test_unary_negation_uses_parser_precision_context(self) -> None:
        with localcontext() as ctx:
            ctx.prec = 3
            result = evaluate_expression("-1.23456789", precision=28)
        self.assertEqual(result, Decimal("-1.23456789"))

    def test_scientific_notation_and_decimals(self) -> None:
        self.assertEqual(format_decimal(evaluate_expression("1e3 + 2.5e-1")), "1000.25")
        self.assertEqual(format_decimal(evaluate_expression(".5 + .25")), "0.75")

    def test_functions_and_constants(self) -> None:
        self.assertEqual(evaluate_expression("sqrt(81) + abs(-4)"), Decimal("13"))
        self.assertEqual(evaluate_expression("round(pi, 2)"), Decimal("3.14"))
        self.assertEqual(evaluate_expression("round(e, 3)"), Decimal("2.718"))
        self.assertEqual(evaluate_expression("round(1234, -2)"), Decimal("1200"))

    def test_high_precision_constants(self) -> None:
        pi_100 = format_decimal(evaluate_expression("pi", precision=100))
        e_100 = format_decimal(evaluate_expression("e", precision=100))
        self.assertTrue(pi_100.startswith("3.14159265358979323846264338327950288419716939937510"))
        self.assertTrue(pi_100.endswith("17068"))
        self.assertEqual(len(pi_100.replace(".", "")), 100)
        self.assertTrue(e_100.startswith("2.71828182845904523536028747135266249775724709369995"))
        self.assertEqual(len(e_100.replace(".", "")), 100)

    def test_variables(self) -> None:
        result = evaluate_expression("ans * 2 + 1", variables={"ans": Decimal("7")})
        self.assertEqual(result, Decimal("15"))

    def test_recursion_depth_cap(self) -> None:
        deep_parens = "(" * 1500 + "1" + ")" * 1500
        deep_unary = "-" * 1500 + "1"
        deep_power = "2^" * (MAX_DEPTH + 5) + "2"
        deep_funcs = "abs(" * (MAX_DEPTH + 5) + "1" + ")" * (MAX_DEPTH + 5)

        for expr in (deep_parens, deep_unary, deep_power, deep_funcs):
            with self.subTest(expr_prefix=expr[:12]):
                with self.assertRaises(InvalidExpressionError):
                    evaluate_expression(expr)

    def test_precision_validation_in_evaluate_expression(self) -> None:
        for bad_prec in (0, -5, 101, True):
            with self.assertRaises(ValueError):
                evaluate_expression("1 + 1", precision=bad_prec)

    def test_syntax_and_runtime_errors(self) -> None:
        invalid_expressions = [
            "",
            "   ",
            "2 +",
            "* 3",
            "(2 + 3",
            "2 + 3)",
            "2 @ 3",
            "1.2.3",
            "1e",
            "unknown(5)",
            "unknown_var + 1",
            "sqrt()",
            "sqrt(1, 2)",
            "round(1, 2, 3)",
        ]
        for expr in invalid_expressions:
            with self.subTest(expr=expr):
                with self.assertRaises(InvalidExpressionError):
                    evaluate_expression(expr)

        with self.assertRaises(DivisionByZeroError):
            evaluate_expression("10 / (5 - 5)")
        with self.assertRaises(DomainError):
            evaluate_expression("sqrt(-9)")
        with self.assertRaises(DomainError):
            evaluate_expression("1e100 // 1")
        with self.assertRaises(DomainError):
            evaluate_expression("1e999999999 * 1e999999999")


if __name__ == "__main__":
    unittest.main()
