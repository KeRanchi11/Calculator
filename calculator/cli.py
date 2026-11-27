"""Command-line interface, interactive REPL, and local Web UI launcher."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence, TextIO

from .engine import CalculatorEngine
from .errors import CalculatorError
from .operations import DEFAULT_PRECISION, format_decimal
from .web_ui import run_web_ui

HELP_TEXT = """\
Supported operators: +, -, *, /, // (floor div), % (modulo), ^ or ** (power)
Supported functions: sqrt(x), abs(x), round(x[, digits])
Constants & variables: pi, e, ans (previous result)
REPL commands: help, history, clear, reset, exit, quit"""

_KNOWN_ZERO_ARG_FLAGS = ("-h", "--help", "--json", "--ui", "--no-browser")
_KNOWN_VALUE_FLAGS = ("-p", "--precision", "--port")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="calculator",
        description="Modular calculator with Web UI, interactive REPL, and exact Decimal arithmetic.",
    )
    parser.add_argument(
        "expression",
        nargs="?",
        help="Arithmetic expression to evaluate in one-shot mode (omit for interactive REPL).",
    )
    parser.add_argument(
        "-p",
        "--precision",
        type=int,
        default=DEFAULT_PRECISION,
        help=f"Decimal precision between 1 and 100 (default: {DEFAULT_PRECISION}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output one-shot evaluation result or error as JSON.",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Start the local responsive Web UI server on 127.0.0.1.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for --ui web server (0 to 65535, default: 8000).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open a browser window in --ui mode.",
    )
    return parser


def _is_negative_expression(arg: str) -> bool:
    """Return True when an argument starting with '-' looks like math rather than a CLI flag."""
    if len(arg) < 2 or not arg.startswith("-") or arg == "--":
        return False
    if arg in _KNOWN_ZERO_ARG_FLAGS or arg in _KNOWN_VALUE_FLAGS:
        return False
    if arg.startswith("--precision=") or arg.startswith("--port="):
        return False
    if arg.startswith("-p") and len(arg) > 2 and arg[2:].isdigit():
        return False
    if arg.startswith("--"):
        rest = arg.lstrip("-")
        return bool(rest) and rest[0] in "0123456789.( "

    if arg[1] in "0123456789.( ":
        return True
    return any(ch in arg[1:] for ch in "+*/%^() ")


def _normalize_cli_args(argv: Sequence[str] | None) -> list[str] | None:
    """Place negative math expressions after '--' so argparse accepts '-5+2' without failing."""
    if argv is None:
        return None

    items = list(argv)
    options_and_args: list[str] = []
    negative_exprs: list[str] = []
    idx = 0

    while idx < len(items):
        arg = items[idx]
        if arg == "--":
            options_and_args.extend(items[idx:])
            break
        if arg in _KNOWN_VALUE_FLAGS:
            options_and_args.append(arg)
            if idx + 1 < len(items):
                options_and_args.append(items[idx + 1])
                idx += 2
                continue
        elif _is_negative_expression(arg):
            negative_exprs.append(arg)
            idx += 1
            continue
        else:
            options_and_args.append(arg)
        idx += 1

    if negative_exprs:
        if "--" not in options_and_args:
            options_and_args.append("--")
        options_and_args.extend(negative_exprs)

    return options_and_args


def run_one_shot(
    engine: CalculatorEngine,
    expression: str,
    *,
    as_json: bool = False,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Evaluate one expression and write the formatted output or error."""
    out_stream = sys.stdout if out is None else out
    err_stream = sys.stderr if err is None else err
    try:
        result = engine.evaluate(expression)
        formatted = format_decimal(result)
    except CalculatorError as exc:
        if as_json:
            print(json.dumps({"expression": expression, "error": str(exc)}, ensure_ascii=False), file=out_stream)
        else:
            print(f"Error: {exc}", file=err_stream)
        return 1

    if as_json:
        print(json.dumps({"expression": expression, "result": formatted}, ensure_ascii=False), file=out_stream)
    else:
        print(formatted, file=out_stream)
    return 0


def run_repl(
    engine: CalculatorEngine,
    *,
    inp: TextIO | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Run an interactive calculator session until quit/exit/EOF."""
    in_stream = sys.stdin if inp is None else inp
    out_stream = sys.stdout if out is None else out
    err_stream = sys.stderr if err is None else err
    print("Modular Calculator (type 'help' for commands, 'quit' to exit)", file=out_stream)

    while True:
        try:
            if in_stream is sys.stdin:
                line = input("calc> ")
            else:
                out_stream.write("calc> ")
                out_stream.flush()
                line = in_stream.readline()
                if line == "":
                    print("", file=out_stream)
                    break
        except (EOFError, KeyboardInterrupt):
            print("", file=out_stream)
            break

        text = line.strip()
        if not text:
            continue

        command = text.lower()
        if command in ("exit", "quit"):
            break
        if command == "help":
            print(HELP_TEXT, file=out_stream)
            continue
        if command == "history":
            _print_history(engine, out_stream)
            continue
        if command == "clear":
            engine.clear_history()
            print("History cleared.", file=out_stream)
            continue
        if command == "reset":
            engine.reset()
            print("Calculator reset.", file=out_stream)
            continue

        try:
            result = engine.evaluate(text)
            print(f"= {format_decimal(result)}", file=out_stream)
        except CalculatorError as exc:
            print(f"Error: {exc}", file=err_stream)

    return 0


def _print_history(engine: CalculatorEngine, out: TextIO) -> None:
    if not engine.history:
        print("(history is empty)", file=out)
        return
    for idx, entry in enumerate(engine.history, start=1):
        print(f"{idx}: {entry.expression} = {entry.formatted_result}", file=out)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for CLI execution."""
    parser = build_arg_parser()
    normalized_argv = _normalize_cli_args(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(normalized_argv)

    try:
        engine = CalculatorEngine(precision=args.precision)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.ui:
        if args.expression is not None:
            print("Error: --ui cannot be combined with a one-shot expression.", file=sys.stderr)
            return 2
        if args.json:
            print("Error: --json cannot be used with --ui.", file=sys.stderr)
            return 2
        return run_web_ui(engine, port=args.port, open_browser=not args.no_browser)

    if args.expression is not None:
        return run_one_shot(engine, args.expression, as_json=args.json)

    if args.json:
        print("Error: --json can only be used with a one-shot expression.", file=sys.stderr)
        return 2

    return run_repl(engine)
