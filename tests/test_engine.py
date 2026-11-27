"""Unit tests for CalculatorEngine state, history, and direct calculations."""

from decimal import Decimal
import unittest

from calculator.engine import CalculatorEngine
from calculator.errors import DivisionByZeroError, InvalidExpressionError, InvalidOperationError


class TestCalculatorEngine(unittest.TestCase):
    def test_evaluate_history_and_ans(self) -> None:
        engine = CalculatorEngine()
        self.assertIsNone(engine.last_result)
        self.assertEqual(engine.history, ())

        first = engine.evaluate("2 + 3")
        self.assertEqual(first, Decimal("5"))
        self.assertEqual(engine.last_result, Decimal("5"))

        second = engine.evaluate("ans * 4")
        self.assertEqual(second, Decimal("20"))
        self.assertEqual(len(engine.history), 2)
        self.assertEqual(engine.history[0].formatted_result, "5")
        self.assertEqual(engine.history[1].expression, "ans * 4")

    def test_ans_before_any_calculation_raises(self) -> None:
        engine = CalculatorEngine()
        with self.assertRaises(InvalidExpressionError):
            engine.evaluate("ans + 1")

    def test_direct_calculate(self) -> None:
        engine = CalculatorEngine()
        self.assertEqual(engine.calculate("+", 1.5, 2.5), Decimal("4.0"))
        self.assertEqual(engine.calculate("^", 3, 3), Decimal("27"))

        with self.assertRaises(InvalidOperationError):
            engine.calculate("&", 1, 2)
        with self.assertRaises(DivisionByZeroError):
            engine.calculate("/", 10, 0)

    def test_clear_history_and_reset(self) -> None:
        engine = CalculatorEngine()
        engine.evaluate("6 * 7")
        engine.clear_history()
        self.assertEqual(engine.history, ())
        self.assertEqual(engine.evaluate("ans + 8"), Decimal("50"))

        engine.reset()
        self.assertEqual(engine.history, ())
        self.assertIsNone(engine.last_result)

    def test_precision_validation(self) -> None:
        with self.assertRaises(ValueError):
            CalculatorEngine(precision=0)
        with self.assertRaises(ValueError):
            CalculatorEngine(precision=101)


if __name__ == "__main__":
    unittest.main()
