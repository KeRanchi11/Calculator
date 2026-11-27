"""Tokenizer and recursive-descent parser for arithmetic expressions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum, auto

from .errors import InvalidExpressionError
from .operations import (
    BINARY_OPERATORS,
    CONSTANTS,
    DEFAULT_PRECISION,
    FUNCTIONS,
    negate,
    positive,
    to_decimal,
    validate_precision,
)

MAX_DEPTH = 100


class TokenType(Enum):
    """Lexical token kinds produced by the expression tokenizer."""

    NUMBER = auto()
    IDENT = auto()
    OP = auto()
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    EOF = auto()


@dataclass(frozen=True)
class Token:
    """A single lexical token with its source position."""

    kind: TokenType
    value: str
    position: int


_TWO_CHAR_OPS = ("**", "//")
_SINGLE_CHAR_OPS = set("+-*/%^")


def tokenize(expression: str) -> list[Token]:
    """Convert an arithmetic expression string into a list of tokens."""
    if not isinstance(expression, str) or not expression.strip():
        raise InvalidExpressionError("Expression cannot be empty.")

    tokens: list[Token] = []
    idx = 0
    length = len(expression)

    while idx < length:
        ch = expression[idx]

        if ch.isspace():
            idx += 1
            continue

        if ch.isdigit() or ch == ".":
            start = idx
            token_text, idx = _read_number(expression, idx)
            tokens.append(Token(TokenType.NUMBER, token_text, start))
            continue

        if ch.isalpha() or ch == "_":
            start = idx
            while idx < length and (expression[idx].isalnum() or expression[idx] == "_"):
                idx += 1
            tokens.append(Token(TokenType.IDENT, expression[start:idx], start))
            continue

        if expression[idx : idx + 2] in _TWO_CHAR_OPS:
            tokens.append(Token(TokenType.OP, expression[idx : idx + 2], idx))
            idx += 2
            continue

        if ch in _SINGLE_CHAR_OPS:
            tokens.append(Token(TokenType.OP, ch, idx))
            idx += 1
            continue

        if ch == "(":
            tokens.append(Token(TokenType.LPAREN, ch, idx))
            idx += 1
            continue

        if ch == ")":
            tokens.append(Token(TokenType.RPAREN, ch, idx))
            idx += 1
            continue

        if ch == ",":
            tokens.append(Token(TokenType.COMMA, ch, idx))
            idx += 1
            continue

        raise InvalidExpressionError(f"Unexpected character {ch!r} at position {idx}.")

    tokens.append(Token(TokenType.EOF, "", length))
    return tokens


def _read_number(expression: str, start: int) -> tuple[str, int]:
    """Scan a decimal or scientific-notation number literal."""
    idx = start
    length = len(expression)
    saw_digit = False
    saw_dot = False

    while idx < length:
        ch = expression[idx]
        if ch.isdigit():
            saw_digit = True
            idx += 1
        elif ch == ".":
            if saw_dot:
                raise InvalidExpressionError(f"Multiple decimal points in number at position {start}.")
            saw_dot = True
            idx += 1
        else:
            break

    if not saw_digit:
        raise InvalidExpressionError(f"Invalid number literal at position {start}.")

    # Optional scientific notation suffix: e.g. 1e-5, 2.5E+3
    if idx < length and expression[idx] in ("e", "E"):
        exp_start = idx
        idx += 1
        if idx < length and expression[idx] in ("+", "-"):
            idx += 1
        exp_digits_start = idx
        while idx < length and expression[idx].isdigit():
            idx += 1
        if idx == exp_digits_start:
            raise InvalidExpressionError(f"Malformed exponent in number at position {exp_start}.")

    return expression[start:idx], idx


class ExpressionParser:
    """Recursive-descent evaluator respecting standard mathematical precedence."""

    def __init__(
        self,
        tokens: list[Token],
        variables: Mapping[str, Decimal] | None = None,
        precision: int = DEFAULT_PRECISION,
        max_depth: int = MAX_DEPTH,
    ) -> None:
        self._tokens = tokens
        self._pos = 0
        self._variables = {k.lower(): v for k, v in (variables or {}).items()}
        self._precision = validate_precision(precision)
        self._max_depth = max_depth
        self._depth = 0

    @property
    def _current(self) -> Token:
        return self._tokens[self._pos]

    def _advance(self) -> Token:
        token = self._tokens[self._pos]
        self._pos += 1
        return token

    def _enter_depth(self) -> None:
        self._depth += 1
        if self._depth > self._max_depth:
            raise InvalidExpressionError(
                f"Expression exceeds maximum nesting depth ({self._max_depth})."
            )

    def _exit_depth(self) -> None:
        self._depth -= 1

    def parse(self) -> Decimal:
        """Parse and evaluate the full token stream."""
        result = self._parse_additive()
        if self._current.kind != TokenType.EOF:
            raise InvalidExpressionError(
                f"Unexpected token {self._current.value!r} at position {self._current.position}."
            )
        return result

    def _parse_additive(self) -> Decimal:
        value = self._parse_multiplicative()
        while self._current.kind == TokenType.OP and self._current.value in ("+", "-"):
            op = self._advance().value
            right = self._parse_multiplicative()
            value = BINARY_OPERATORS[op](value, right, self._precision)
        return value

    def _parse_multiplicative(self) -> Decimal:
        value = self._parse_unary()
        while self._current.kind == TokenType.OP and self._current.value in ("*", "/", "//", "%"):
            op = self._advance().value
            right = self._parse_unary()
            value = BINARY_OPERATORS[op](value, right, self._precision)
        return value

    def _parse_unary(self) -> Decimal:
        if self._current.kind == TokenType.OP and self._current.value in ("+", "-"):
            op = self._advance().value
            self._enter_depth()
            try:
                operand = self._parse_unary()
            finally:
                self._exit_depth()
            return negate(operand, self._precision) if op == "-" else positive(operand, self._precision)
        return self._parse_power()

    def _parse_power(self) -> Decimal:
        base = self._parse_primary()
        if self._current.kind == TokenType.OP and self._current.value in ("^", "**"):
            op = self._advance().value
            # Right-associative exponentiation; unary sign allowed in exponent (e.g. 2^-2).
            self._enter_depth()
            try:
                exponent = self._parse_unary()
            finally:
                self._exit_depth()
            return BINARY_OPERATORS[op](base, exponent, self._precision)
        return base

    def _parse_primary(self) -> Decimal:
        token = self._current

        if token.kind == TokenType.NUMBER:
            self._advance()
            return to_decimal(token.value)

        if token.kind == TokenType.IDENT:
            self._advance()
            return self._resolve_identifier(token)

        if token.kind == TokenType.LPAREN:
            self._advance()
            self._enter_depth()
            try:
                inner = self._parse_additive()
            finally:
                self._exit_depth()
            if self._current.kind != TokenType.RPAREN:
                raise InvalidExpressionError(
                    f"Missing closing parenthesis for '(' at position {token.position}."
                )
            self._advance()
            return inner

        raise InvalidExpressionError(
            f"Expected number, function, or '(' at position {token.position}, got {token.value or 'end of input'!r}."
        )

    def _resolve_identifier(self, token: Token) -> Decimal:
        name = token.value.lower()

        if self._current.kind == TokenType.LPAREN:
            if name not in FUNCTIONS:
                raise InvalidExpressionError(f"Unknown function {token.value!r} at position {token.position}.")
            return self._parse_function_call(name, token.position)

        if name in self._variables:
            return self._variables[name]
        if name in CONSTANTS:
            return positive(CONSTANTS[name], self._precision)

        raise InvalidExpressionError(f"Unknown identifier {token.value!r} at position {token.position}.")

    def _parse_function_call(self, name: str, pos: int) -> Decimal:
        self._advance()  # consume '('
        args: list[Decimal] = []
        self._enter_depth()
        try:
            if self._current.kind != TokenType.RPAREN:
                args.append(self._parse_additive())
                while self._current.kind == TokenType.COMMA:
                    self._advance()
                    args.append(self._parse_additive())
        finally:
            self._exit_depth()

        if self._current.kind != TokenType.RPAREN:
            raise InvalidExpressionError(f"Missing ')' after arguments to {name}() at position {pos}.")
        self._advance()

        func, (min_args, max_args) = FUNCTIONS[name]
        if not (min_args <= len(args) <= max_args):
            raise InvalidExpressionError(
                f"Function {name}() expects {min_args} to {max_args} argument(s), got {len(args)}."
            )
        return func(*args, precision=self._precision)


def evaluate_expression(
    expression: str,
    variables: Mapping[str, Decimal] | None = None,
    precision: int = DEFAULT_PRECISION,
) -> Decimal:
    """Tokenize, parse, and evaluate an arithmetic expression."""
    validate_precision(precision)
    tokens = tokenize(expression)
    return ExpressionParser(tokens, variables=variables, precision=precision).parse()
