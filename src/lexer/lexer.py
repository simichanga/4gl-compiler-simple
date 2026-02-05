# src/lexer/lexer.py
"""This module implements a lexer for the 4GL language."""
from typing import Dict, List

from src.diagnostics import Diagnostic
from src.logging_config import get_logger

logger = get_logger(__name__)

from src.lexer.tokens import Token, TokenType


class Lexer:
    """A lexical analyzer for the 4GL language."""

    KEYWORDS: Dict[str, TokenType] = {
        "MAIN": TokenType.MAIN,
        "END": TokenType.END,
        "DEFINE": TokenType.DEFINE,
        "INTEGER": TokenType.INTEGER_KW,
        "CHAR": TokenType.CHAR_KW,
        "SMALLINT": TokenType.SMALLINT,
        "FLOAT": TokenType.FLOAT_KW,
        "CHARACTER": TokenType.CHAR_KW,
        "DECIMAL": TokenType.DECIMAL,
        "DEC": TokenType.DEC,
        "NUMERIC": TokenType.NUMERIC,
        "MONEY": TokenType.MONEY,
        "DOUBLE": TokenType.DOUBLE,
        "PRECISION": TokenType.PRECISION,
        "REAL": TokenType.REAL,
        "SMALLFLOAT": TokenType.SMALLFLOAT,
        "VARCHAR": TokenType.VARCHAR,
        "NVARCHAR": TokenType.NVARCHAR,
        "NCHAR": TokenType.NCHAR,
        "TEXT": TokenType.TEXT,
        "CLIPPED": TokenType.CLIPPED,
        "DATE": TokenType.DATE,
        "ARRAY": TokenType.ARRAY,
        "OF": TokenType.OF,
        "IF": TokenType.IF,
        "THEN": TokenType.THEN,
        "ELSE": TokenType.ELSE,
        "WHILE": TokenType.WHILE,
        "FOR": TokenType.FOR,
        "TO": TokenType.TO,
        "FUNCTION": TokenType.FUNCTION,
        "RETURN": TokenType.RETURN,
        "DISPLAY": TokenType.DISPLAY,
        "PROMPT": TokenType.PROMPT,
        "AT": TokenType.AT,
        "FORM": TokenType.FORM,
        "LET": TokenType.LET,
        "CALL": TokenType.CALL,
        "AND": TokenType.AND,
        "OR": TokenType.OR,
        "NOT": TokenType.NOT,
        "RECORD": TokenType.RECORD,
        # STORAGE keywords removed; storage inferred from DEFINE location
    }

    def __init__(self, source: str) -> None:
        """Initialize the lexer with source code.

        Args:
            source: The 4GL source code to tokenize
        """
        self.source: str = source
        self.pos: int = 0
        self.line: int = 1
        self.column: int = 1
        self.tokens: List[Token] = []
        # Structured diagnostics collected during lexing
        self.diagnostics: List[Dict] = []

    def current_char(self) -> str | None:
        if self.pos >= len(self.source):
            return None
        return self.source[self.pos]

    def peek(self, offset: int = 1) -> str | None:
        pos = self.pos + offset
        if pos >= len(self.source):
            return None
        return self.source[pos]

    def advance(self) -> None:
        if self.pos < len(self.source):
            if self.source[self.pos] == "\n":
                self.line += 1
                self.column = 1
            else:
                self.column += 1
            self.pos += 1

    def skip_whitespace(self) -> None:
        current = self.current_char()
        while current and current in " \t\r":
            self.advance()
            current = self.current_char()

    def skip_comment(self) -> None:
        current = self.current_char()
        if current == "#":
            while True:
                current = self.current_char()
                if not current or current == "\n":
                    break
                self.advance()
        elif current == "{":
            # Block comment
            self.advance()
            closed = False
            while True:
                current = self.current_char()
                if not current:
                    break
                if current == "}":
                    self.advance()
                    closed = True
                    break
                self.advance()
            if not closed:
                msg = "Unterminated block comment"
                diag = Diagnostic('ERROR', msg, metadata={'event': 'unterminated_block_comment'})
                self.diagnostics.append(diag.to_dict())
                try:
                    logger.warning(msg, extra={'diagnostic': diag.to_dict()})
                except Exception:
                    pass

    def read_number(self) -> Token:
        """Read a numeric token from the input.

        Returns:
            Token: A numeric token with its value stored as a string.

        Raises:
            SyntaxError: If a float number contains more than one decimal point.
        """
        start_line, start_col = self.line, self.column
        num_str = ""
        has_dot = False

        # First gather all digits and at most one dot
        current = self.current_char()
        while current and (current.isdigit() or current == "."):
            if current == ".":
                if has_dot:
                    break  # Handle invalid float by stopping at first invalid dot
                has_dot = True
            num_str += current
            self.advance()
            current = self.current_char()

        # Keep the value as a string to match test expectations
        return Token(
            TokenType.FLOAT if has_dot else TokenType.INTEGER,
            num_str,  # Store as string instead of converting to int/float
            start_line,
            start_col,
        )

    def read_string(self) -> Token:
        start_line, start_col = self.line, self.column
        quote = self.current_char()
        if not quote:
            raise SyntaxError("Expected quote character")
        self.advance()  # Skip opening quote

        string_val = ""
        while True:
            current = self.current_char()
            if not current or current == quote:
                break
            string_val += current
            self.advance()

        if self.current_char() == quote:
            self.advance()  # Skip closing quote

        return Token(TokenType.STRING, string_val, start_line, start_col)

    def read_identifier(self) -> Token:
        start_line, start_col = self.line, self.column
        ident = ""

        current = self.current_char()
        while current and (current.isalnum() or current == "_"):
            ident += current
            self.advance()
            current = self.current_char()

        # Check if it's a keyword
        token_type = self.KEYWORDS.get(ident.upper(), TokenType.IDENTIFIER)
        return Token(token_type, ident, start_line, start_col)

    def tokenize(self) -> List[Token]:
        """Tokenize the source code into a list of tokens.

        Returns:
            List[Token]: List of tokens from the source code, excluding EOF token.
        """
        while True:
            current = self.current_char()
            if not current:
                break

            # Skip whitespace
            if current in " \t\r":
                self.skip_whitespace()
                continue

            # Comments
            if current == "#":
                self.skip_comment()
                continue

            if current == "{":
                self.skip_comment()
                continue

            # Newlines (significant in 4GL)
            if current == "\n":
                token = Token(TokenType.NEWLINE, "\n", self.line, self.column)
                self.tokens.append(token)
                self.advance()
                continue

            # Numbers
            if current.isdigit():
                self.tokens.append(self.read_number())
                continue

            # Strings
            if current in "\"'":
                token = self.read_string()
                # Preserve quotes in string token value
                quote = current
                token.value = f"{quote}{token.value}{quote}"
                self.tokens.append(token)
                continue

            # Identifiers and keywords
            if current.isalpha() or current == "_":
                token = self.read_identifier()
                if token.type == TokenType.INTEGER:
                    # Convert token value to string for test compatibility
                    token.value = str(token.value)
                self.tokens.append(token)
                continue

            # Operators and delimiters
            start_line, start_col = self.line, self.column

            if current == "+":
                self.tokens.append(Token(TokenType.PLUS, "+", start_line, start_col))
                self.advance()
            elif current == "-":
                self.tokens.append(Token(TokenType.MINUS, "-", start_line, start_col))
                self.advance()
            elif current == "*":
                self.tokens.append(
                    Token(TokenType.MULTIPLY, "*", start_line, start_col)
                )
                self.advance()
            elif current == "/":
                self.tokens.append(Token(TokenType.DIVIDE, "/", start_line, start_col))
                self.advance()
            elif current == "=":
                next_char = self.peek()
                if next_char == "=":
                    self.advance()
                    self.advance()
                    self.tokens.append(Token(TokenType.EQ, "==", start_line, start_col))
                else:
                    self.tokens.append(
                        Token(TokenType.ASSIGN, "=", start_line, start_col)
                    )
                    self.advance()
            elif current == "<":
                next_char = self.peek()
                if next_char == "=":
                    self.advance()
                    self.advance()
                    self.tokens.append(Token(TokenType.LE, "<=", start_line, start_col))
                elif next_char == ">":
                    self.advance()
                    self.advance()
                    self.tokens.append(Token(TokenType.NE, "<>", start_line, start_col))
                else:
                    self.tokens.append(Token(TokenType.LT, "<", start_line, start_col))
                    self.advance()
            elif current == ">":
                next_char = self.peek()
                if next_char == "=":
                    self.advance()
                    self.advance()
                    self.tokens.append(Token(TokenType.GE, ">=", start_line, start_col))
                else:
                    self.tokens.append(Token(TokenType.GT, ">", start_line, start_col))
                    self.advance()
            elif current == "(":
                self.tokens.append(Token(TokenType.LPAREN, "(", start_line, start_col))
                self.advance()
            elif current == ")":
                self.tokens.append(Token(TokenType.RPAREN, ")", start_line, start_col))
                self.advance()
            elif current == ",":
                self.tokens.append(Token(TokenType.COMMA, ",", start_line, start_col))
                self.advance()
            elif current == ".":
                self.tokens.append(Token(TokenType.DOT, ".", start_line, start_col))
                self.advance()
            elif current == "[":
                self.tokens.append(Token(TokenType.LBRACKET, "[", start_line, start_col))
                self.advance()
            elif current == "]":
                self.tokens.append(Token(TokenType.RBRACKET, "]", start_line, start_col))
                self.advance()
            else:
                    msg = f"Unexpected character '{current}' at {start_line}:{start_col}"
                    diag = Diagnostic('ERROR', msg, metadata={'char': current, 'line': start_line, 'column': start_col})
                    self.diagnostics.append(diag.to_dict())
                    try:
                        logger.warning(msg, extra={'diagnostic': diag.to_dict()})
                    except Exception:
                        pass
                    raise SyntaxError(msg)

        # Append EOF token to simplify parser logic (parser expects a final token)
        eof_line = self.line
        eof_col = self.column
        self.tokens.append(Token(TokenType.EOF, "", eof_line, eof_col))
        return self.tokens
