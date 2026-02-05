# src/lexer/tokens.py  (renamed from token.py)
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any


class TokenType(Enum):
    # Literals
    INTEGER = auto()
    FLOAT = auto()
    STRING = auto()

    # Identifiers
    IDENTIFIER = auto()

    # Keywords
    MAIN = auto()
    END = auto()
    DEFINE = auto()
    ARRAY = auto()
    INTEGER_KW = auto()
    CHAR_KW = auto()
    SMALLINT = auto()
    FLOAT_KW = auto()
    DECIMAL = auto()
    DEC = auto()
    NUMERIC = auto()
    MONEY = auto()
    DOUBLE = auto()
    PRECISION = auto()
    REAL = auto()
    SMALLFLOAT = auto()
    VARCHAR = auto()
    NVARCHAR = auto()
    NCHAR = auto()
    TEXT = auto()
    DATE = auto()
    OF = auto()
    IF = auto()
    THEN = auto()
    ELSE = auto()
    WHILE = auto()
    FOR = auto()
    TO = auto()
    FUNCTION = auto()
    RETURN = auto()
    DISPLAY = auto()
    PROMPT = auto()
    AT = auto()
    FORM = auto()
    LET = auto()
    CALL = auto()
    RECORD = auto()
    # STORAGE keywords removed to follow reference semantics

    # Operators
    PLUS = auto()
    MINUS = auto()
    MULTIPLY = auto()
    DIVIDE = auto()
    ASSIGN = auto()
    EQ = auto()
    NE = auto()
    LT = auto()
    GT = auto()
    LE = auto()
    GE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()

    # Delimiters
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    DOT = auto()
    NEWLINE = auto()
    CLIPPED = auto()

    # Special
    EOF = auto()


@dataclass
class Token:
    type: TokenType
    value: Any
    line: int
    column: int

    def __repr__(self) -> str:
        return f"Token({self.type.name}, {self.value!r}, {self.line}:{self.column})"
