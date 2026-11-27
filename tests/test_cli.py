"""Integration tests for the calculator CLI, Web UI launcher flags, and REPL."""

import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from calculator.cli import main, run_one_shot, run_repl
from calculator.engine import CalculatorEngine

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestCLI(unittest.TestCase):
    def test_one_shot_plain_and_json(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        code = run_one_shot(CalculatorEngine(), "0.1 + 0.2", out=out, err=err)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "0.3")
        self.assertEqual(err.getvalue(), "")

        out_json = io.StringIO()
        err_json = io.StringIO()
        code_json = run_one_shot(CalculatorEngine(), "10 / 4", as_json=True, out=out_json, err=err_json)
        self.assertEqual(code_json, 0)
        payload = json.loads(out_json.getvalue())
        self.assertEqual(payload, {"expression": "10 / 4", "result": "2.5"})

    def test_one_shot_error_handling(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        code = run_one_shot(CalculatorEngine(), "5 / 0", out=out, err=err)
        self.assertEqual(code, 1)
        self.assertIn("Division by zero", err.getvalue())

        out_json = io.StringIO()
        code_json = run_one_shot(CalculatorEngine(), "5 / 0", as_json=True, out=out_json, err=io.StringIO())
        self.assertEqual(code_json, 1)
        payload = json.loads(out_json.getvalue())
        self.assertIn("error", payload)

    def test_repl_session(self) -> None:
        inp = io.StringIO("2 + 3\nans * 10\nhistory\n1 / 0\nclear\nhistory\nreset\nhelp\nquit\n")
        out = io.StringIO()
        err = io.StringIO()
        code = run_repl(CalculatorEngine(), inp=inp, out=out, err=err)

        self.assertEqual(code, 0)
        stdout_text = out.getvalue()
        self.assertIn("= 5", stdout_text)
        self.assertIn("= 50", stdout_text)
        self.assertIn("1: 2 + 3 = 5", stdout_text)
        self.assertIn("History cleared.", stdout_text)
        self.assertIn("(history is empty)", stdout_text)
        self.assertIn("Calculator reset.", stdout_text)
        self.assertIn("Supported operators", stdout_text)
        self.assertIn("Division by zero", err.getvalue())

    def test_invalid_cli_flags(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["--precision", "0", "1+1"]), 2)
            self.assertEqual(main(["--json"]), 2)
            self.assertEqual(main(["--ui", "1+1"]), 2)
            self.assertEqual(main(["--ui", "--json"]), 2)
            with self.assertRaises(SystemExit) as unknown_flag_exit:
                main(["--unknown-flag"])
            self.assertEqual(unknown_flag_exit.exception.code, 2)
        self.assertIn("Precision must be between 1 and 100", err.getvalue())
        self.assertIn("--json can only be used", err.getvalue())
        self.assertIn("--ui cannot be combined", err.getvalue())
        self.assertIn("--json cannot be used with --ui", err.getvalue())

    def test_ui_cli_flags_dispatch_to_web_ui(self) -> None:
        with mock.patch("calculator.cli.run_web_ui", return_value=0) as mocked_run:
            rc = main(["--ui", "--port", "9090", "--no-browser", "--precision", "12"])
        self.assertEqual(rc, 0)
        mocked_run.assert_called_once()
        called_engine = mocked_run.call_args.args[0]
        self.assertEqual(called_engine.precision, 12)
        self.assertEqual(mocked_run.call_args.kwargs, {"port": 9090, "open_browser": False})

    def test_negative_expressions_without_spaces(self) -> None:
        for argv, expected in (
            (["-5+2"], "-3"),
            (["-p", "10", "-5+2"], "-3"),
            (["--5"], "5"),
            (["-pi + pi"], "0"),
        ):
            out = io.StringIO()
            with self.subTest(argv=argv), contextlib.redirect_stdout(out):
                self.assertEqual(main(argv), 0)
            self.assertEqual(out.getvalue().strip(), expected)

        out_json = io.StringIO()
        with contextlib.redirect_stdout(out_json):
            self.assertEqual(main(["-5+2", "--json"]), 0)
        self.assertEqual(json.loads(out_json.getvalue()), {"expression": "-5+2", "result": "-3"})

    def test_subprocess_entrypoints(self) -> None:
        res_module = subprocess.run(
            [sys.executable, "-m", "calculator", "sqrt(144) + 2^3"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_module.returncode, 0)
        self.assertEqual(res_module.stdout.strip(), "20")

        res_negative = subprocess.run(
            [sys.executable, "-m", "calculator", "-5+2"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_negative.returncode, 0)
        self.assertEqual(res_negative.stdout.strip(), "-3")

        res_main = subprocess.run(
            [sys.executable, "main.py", "--precision", "6", "1 / 3"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_main.returncode, 0)
        self.assertEqual(res_main.stdout.strip(), "0.333333")

        res_domain = subprocess.run(
            [sys.executable, "-m", "calculator", "1e100 // 1"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_domain.returncode, 1)
        self.assertIn("Error:", res_domain.stderr)


if __name__ == "__main__":
    unittest.main()
