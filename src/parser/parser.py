"""4GL parser module.

Transforms token streams from lexer output into Abstract Syntax Trees (ASTs).

This is an LL(1) recursive descent parser for the Informix 4GL language.
It handles:

1. Program structures like functions, globals, and main blocks
2. Basic statements (LET, DISPLAY, IF, WHILE, FOR, etc.)
3. Expressions and operators
4. Type specifications
"""
from typing import List, Optional

from src.lexer.tokens import Token, TokenType
from src.parser.ast_nodes import (BinaryOp, CallStatement, Definition,
                                  DisplayStatement, Expression, ForStatement,
                                  FunctionCall, FunctionDef, IfStatement,
                                  LetStatement, Literal, MainBlock, Program,
                                  ReturnStatement, Statement, UnaryOp,
                                  Variable, VariableDecl, WhileStatement, RecordDef,
                                  PromptStatement)
from src.diagnostics import Diagnostic
from src.logging_config import get_logger

logger = get_logger(__name__)


class ParseError(Exception):
    """Exception raised for parsing errors."""

    def __init__(self, message: str, token: Token):
        """Initialize the parse error with a message and token context."""
        self.message = message
        self.token = token
        super().__init__(f"{message} at line {token.line}, column {token.column}")


class Parser:
    """Parser for 4GL source code that produces an Abstract Syntax Tree."""

    def __init__(self, tokens: List[Token]):
        """Initialize parser with a list of tokens to parse."""
        if not tokens:
            raise ValueError("Cannot initialize Parser with empty token list")
        self.tokens = tokens
        self.pos = 0
        self.current_token = self.tokens[0]
        # Structured diagnostics collected during parsing
        self.diagnostics: List[Dict] = []

    def error(self, message: str) -> ParseError:
        """Create a parse error with current token context."""
        if not self.current_token:
            # This shouldn't happen since we validate in __init__
            raise ValueError("Parser in invalid state - no current token")
        # Record diagnostic and log
        diag = Diagnostic('ERROR', message, metadata={'token': {'type': self.current_token.type.name, 'line': self.current_token.line, 'column': self.current_token.column}})
        try:
            self.diagnostics.append(diag.to_dict())
            logger.error(message, extra={'diagnostic': diag.to_dict()})
        except Exception:
            pass
        return ParseError(message, self.current_token)

    def advance(self):
        """Move to the next token, skipping newlines."""
        self.pos += 1
        while (
            self.pos < len(self.tokens)
            and self.tokens[self.pos].type == TokenType.NEWLINE
        ):
            self.pos += 1

        if self.pos < len(self.tokens):
            self.current_token = self.tokens[self.pos]
        else:
            # Always use last token (EOF) instead of None
            self.current_token = self.tokens[-1]

    def peek(self, offset: int = 1) -> Token:
        """Look ahead at the next token without advancing.

        Since we always have at least one token (EOF), this can't return None.
        """
        pos = self.pos + offset
        # Skip newlines
        while pos < len(self.tokens) and self.tokens[pos].type == TokenType.NEWLINE:
            pos += 1
        return self.tokens[min(pos, len(self.tokens) - 1)]

    def expect(self, token_type: TokenType) -> Token:
        """Consume a token of the expected type or raise an error."""
        if self.current_token.type != token_type:
            raise self.error(
                (f"Expected {token_type.name}, " f"got {self.current_token.type.name}")
            )
        token = self.current_token
        self.advance()
        return token

    def match(self, *token_types: TokenType) -> bool:
        """Check if current token matches any of the given types."""
        return self.current_token.type in token_types

    # ========== Top Level Parsing ==========

    def parse(self) -> Program:
        """Parse the entire program.

        Allow flexible ordering so `MAIN` may appear before or after
        function definitions (supports forward-declared calls).
        """
        definitions: List[Definition] = []
        main_block: Optional[MainBlock] = None

        # Skip initial newlines
        while self.match(TokenType.NEWLINE):
            self.advance()

        # Parse everything until EOF. MAIN may appear anywhere.
        while not self.match(TokenType.EOF):
            # Skip blank lines
            if self.match(TokenType.NEWLINE):
                self.advance()
                continue

            if self.match(TokenType.FUNCTION):
                definitions.append(self.parse_function_def())
                continue

            if self.match(TokenType.DEFINE):
                decls = self.parse_variable_decl()
                definitions.extend(decls)
                continue

            if self.match(TokenType.RECORD):
                definitions.append(self.parse_record_def())
                continue

            if self.match(TokenType.MAIN):
                if main_block is not None:
                    raise self.error("Multiple MAIN blocks not allowed")
                main_block = self.parse_main_block()
                continue

            # Unknown top-level token
            raise self.error(f"Unexpected token {self.current_token.type.name}")

        return Program(definitions=definitions, main=main_block, line=1, column=1)

    def parse_main_block(self) -> MainBlock:
        """Parse MAIN ... END MAIN block."""
        start_token = self.expect(TokenType.MAIN)

        # Parse local variable declarations
        locals_list: List[VariableDecl] = []
        while self.match(TokenType.DEFINE):
            decls = self.parse_variable_decl()
            locals_list.extend(decls)

        # Parse statements
        body_list: List[Statement] = []
        while not self.match(TokenType.END, TokenType.EOF):
            # Skip blank lines between statements
            if self.match(TokenType.NEWLINE):
                self.advance()
                continue
            body_list.append(self.parse_statement())

        self.expect(TokenType.END)
        self.expect(TokenType.MAIN)

        return MainBlock(
            locals=locals_list,
            body=body_list,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_function_def(self) -> FunctionDef:
        """Parse FUNCTION name(params) ... END FUNCTION."""
        start_token = self.expect(TokenType.FUNCTION)
        name_token = self.expect(TokenType.IDENTIFIER)
        name = name_token.value

        # Parse parameters
        params: List[VariableDecl] = []
        if self.match(TokenType.LPAREN):
            self.advance()
            if not self.match(TokenType.RPAREN):
                params.append(self.parse_parameter())
                while self.match(TokenType.COMMA):
                    self.advance()
                    params.append(self.parse_parameter())
            self.expect(TokenType.RPAREN)

        # Parse local variables. If a DEFINE matches a parameter name,
        # update the parameter's type/size instead of adding a separate local.
        locals_list: List[VariableDecl] = []
        while self.match(TokenType.DEFINE):
            decls = self.parse_variable_decl()
            for var_decl in decls:
                updated = False
                for p in params:
                    if p.name == var_decl.name:
                        p.type_name = var_decl.type_name
                        p.size = var_decl.size
                        updated = True
                        break
                if not updated:
                    locals_list.append(var_decl)

        # Parse function body
        body_list: List[Statement] = []
        while not self.match(TokenType.END, TokenType.EOF):
            # Skip blank lines between statements inside functions
            if self.match(TokenType.NEWLINE):
                self.advance()
                continue
            body_list.append(self.parse_statement())

        self.expect(TokenType.END)
        self.expect(TokenType.FUNCTION)

        return FunctionDef(
            name=name,
            params=params,
            locals=locals_list,
            body=body_list,
            return_type=None,  # 4GL doesn't explicitly declare return types
            line=start_token.line,
            column=start_token.column,
        )

    def parse_parameter(self) -> VariableDecl:
        """Parse a function parameter."""
        # Support three forms:
        # 1) identifier (type declared later with DEFINE inside function)
        # 2) identifier type
        # 3) type identifier
        type_tokens = (
            TokenType.INTEGER_KW,
            TokenType.SMALLINT,
            TokenType.FLOAT_KW,
            TokenType.DOUBLE,
            TokenType.REAL,
            TokenType.SMALLFLOAT,
            TokenType.DECIMAL,
            TokenType.DEC,
            TokenType.NUMERIC,
            TokenType.MONEY,
            TokenType.DATE,
            TokenType.CHAR_KW,
            TokenType.VARCHAR,
            TokenType.NVARCHAR,
            TokenType.NCHAR,
            TokenType.TEXT,
        )

        # Case: type first (e.g., CHAR a or CHAR(2) a)
        if self.match(*type_tokens):
            type_name, size = self.parse_type()
            name_token = self.expect(TokenType.IDENTIFIER)
            return VariableDecl(
                name=name_token.value,
                type_name=type_name,
                size=size,
                line=name_token.line,
                column=name_token.column,
            )

        # Case: identifier first (maybe followed by type, or not)
        if self.match(TokenType.IDENTIFIER):
            name_token = self.expect(TokenType.IDENTIFIER)

            # If a type follows, consume it; otherwise leave type empty
            if self.match(*type_tokens):
                type_name, size = self.parse_type()
            else:
                type_name, size = "", None

            return VariableDecl(
                name=name_token.value,
                type_name=type_name,
                size=size,
                line=name_token.line,
                column=name_token.column,
            )

        raise self.error("Expected parameter name or type")

    def parse_record_def(self) -> RecordDef:
        """Parse RECORD Name ... END RECORD

        Fields are specified as lines with `identifier type` pairs, one per line.
        """
        start_token = self.expect(TokenType.RECORD)

        name_token = self.expect(TokenType.IDENTIFIER)
        record_name = name_token.value

        fields: List[VariableDecl] = []

        # Fields until END RECORD
        while not self.match(TokenType.END, TokenType.EOF):
            # Skip blank lines
            if self.match(TokenType.NEWLINE):
                self.advance()
                continue

            # Expect field name
            field_name_token = self.expect(TokenType.IDENTIFIER)
            # Field type (reuse parse_type)
            type_name, size = self.parse_type()

            fields.append(
                VariableDecl(
                    name=field_name_token.value,
                    type_name=type_name,
                    size=size,
                    line=field_name_token.line,
                    column=field_name_token.column,
                )
            )

        # Consume END and RECORD
        self.expect(TokenType.END)
        # Some sources may write END RECORD or ENDRECORD; parser expects RECORD token
        if self.match(TokenType.RECORD):
            self.advance()

        return RecordDef(name=record_name, fields=fields, line=start_token.line, column=start_token.column)

    def parse_variable_decl(self) -> List[VariableDecl]:
        """Parse DEFINE variable_name type[(size)][, var2 type2, ...].

        Returns a list of VariableDecl for each name/type pair on the DEFINE line.
        """
        start_token = self.expect(TokenType.DEFINE)
        # Storage is inferred by location: module-level DEFINE -> static global; inside functions/main -> local
        decls: List[VariableDecl] = []

        # Support shared-type declarations like: DEFINE a, b, c TYPE(...)
        first_name = self.expect(TokenType.IDENTIFIER)
        names = [(first_name.value, first_name.line, first_name.column)]

        # If there are additional identifiers separated by commas, collect them
        if self.match(TokenType.COMMA):
            while self.match(TokenType.COMMA):
                self.advance()
                nt = self.expect(TokenType.IDENTIFIER)
                names.append((nt.value, nt.line, nt.column))

            # After the identifier list, parse a single shared type for all names
            type_name, size = self.parse_type()
            for nm, ln, col in names:
                decls.append(
                    VariableDecl(
                        name=nm,
                        type_name=type_name,
                        size=size,
                        line=start_token.line,
                        column=col,
                    )
                )
            return decls

        # No shared-type comma list: handle single declaration and possibly more
        name_token = first_name

        while True:
            # Support array syntax: ARRAY [n] OF type
            if self.match(TokenType.ARRAY):
                self.advance()
                # Expect [ integer ]
                self.expect(TokenType.LBRACKET)
                size_token = self.expect(TokenType.INTEGER)
                length = int(size_token.value)
                self.expect(TokenType.RBRACKET)
                # Expect OF
                self.expect(TokenType.OF)
                # Element type
                elem_type, elem_size = self.parse_type()

                decls.append(
                    VariableDecl(
                        name=name_token.value,
                        type_name=elem_type,
                        size=elem_size,
                        is_array=True,
                        lower_bound=1,
                        upper_bound=length,
                        line=start_token.line,
                        column=name_token.column,
                    )
                )
            else:
                type_name, size = self.parse_type()

                decls.append(
                    VariableDecl(
                        name=name_token.value,
                        type_name=type_name,
                        size=size,
                        line=start_token.line,
                        column=name_token.column,
                    )
                )

            # If there's a comma, consume it and continue parsing more declarations
            if self.match(TokenType.COMMA):
                self.advance()
                name_token = self.expect(TokenType.IDENTIFIER)
                continue

            break

        return decls

    def parse_type(self) -> tuple[str, Optional[int]]:
        """Parse a type specification, returns (type_name, size)."""
        size = None

        if self.match(TokenType.INTEGER_KW):
            type_name = "INTEGER"
            self.advance()
        elif self.match(TokenType.SMALLINT):
            type_name = "SMALLINT"
            self.advance()
        elif self.match(TokenType.FLOAT_KW):
            type_name = "FLOAT"
            self.advance()
        elif self.match(TokenType.DOUBLE):
            # DOUBLE PRECISION maps to FLOAT
            self.advance()
            if self.match(TokenType.PRECISION):
                self.advance()
            type_name = "FLOAT"
        elif self.match(TokenType.REAL) or self.match(TokenType.SMALLFLOAT):
            type_name = "SMALLFLOAT"
            self.advance()
        elif self.match(TokenType.DECIMAL) or self.match(TokenType.DEC) or self.match(TokenType.NUMERIC):
            # DECIMAL(p,s) or DEC p,s
            tok = self.current_token
            # consume the keyword
            self.advance()
            if self.match(TokenType.LPAREN):
                self.advance()
                p_token = self.expect(TokenType.INTEGER)
                p = int(p_token.value)
                s = 0
                if self.match(TokenType.COMMA):
                    self.advance()
                    s_token = self.expect(TokenType.INTEGER)
                    s = int(s_token.value)
                self.expect(TokenType.RPAREN)
                size = (p, s)
            type_name = "DECIMAL"
        elif self.match(TokenType.MONEY):
            # MONEY or MONEY(p) or MONEY(p,s)
            self.advance()
            p = None
            s = None
            if self.match(TokenType.LPAREN):
                self.advance()
                p_token = self.expect(TokenType.INTEGER)
                p = int(p_token.value)
                if self.match(TokenType.COMMA):
                    self.advance()
                    s_token = self.expect(TokenType.INTEGER)
                    s = int(s_token.value)
                self.expect(TokenType.RPAREN)
            if p is not None:
                if s is None:
                    s = 2
                size = (p, s)
            type_name = "MONEY"
        elif self.match(TokenType.DATE):
            type_name = "DATE"
            self.advance()
        elif self.match(TokenType.CHAR_KW):
            type_name = "CHAR"
            self.advance()
            # CHAR(size)
            if self.match(TokenType.LPAREN):
                self.advance()
                size_token = self.expect(TokenType.INTEGER)
                size = size_token.value
                self.expect(TokenType.RPAREN)
        elif self.match(TokenType.VARCHAR) or self.match(TokenType.NVARCHAR):
            # VARCHAR(length) or NVARCHAR(length)
            tok = self.current_token
            self.advance()
            if self.match(TokenType.LPAREN):
                self.advance()
                size_token = self.expect(TokenType.INTEGER)
                size = int(size_token.value)
                self.expect(TokenType.RPAREN)
            type_name = "VARCHAR"
        elif self.match(TokenType.NCHAR):
            # NCHAR maps to CHAR(size)
            self.advance()
            type_name = "CHAR"
            if self.match(TokenType.LPAREN):
                self.advance()
                size_token = self.expect(TokenType.INTEGER)
                size = int(size_token.value)
                self.expect(TokenType.RPAREN)
        elif self.match(TokenType.TEXT):
            self.advance()
            type_name = "TEXT"
        elif self.match(TokenType.IDENTIFIER):
            # User-defined type name (e.g., a RECORD type)
            id_token = self.expect(TokenType.IDENTIFIER)
            type_name = id_token.value
        else:
            msg = f"Expected type, got {self.current_token.type.name}"
            raise self.error(msg)

        return type_name, size

    # ========== Statement Parsing ==========

    def parse_statement(self) -> Statement:
        """Parse a single statement."""
        if self.match(TokenType.LET):
            return self.parse_let_statement()
        elif self.match(TokenType.DISPLAY):
            return self.parse_display_statement()
        elif self.match(TokenType.PROMPT):
            return self.parse_prompt_statement()
        elif self.match(TokenType.IF):
            return self.parse_if_statement()
        elif self.match(TokenType.WHILE):
            return self.parse_while_statement()
        elif self.match(TokenType.FOR):
            return self.parse_for_statement()
        elif self.match(TokenType.RETURN):
            return self.parse_return_statement()
        elif self.match(TokenType.CALL):
            return self.parse_call_statement()
        else:
            raise self.error(
                (
                    f"Unexpected statement starting with "
                    f"{self.current_token.type.name}"
                )
            )

    def parse_let_statement(self) -> LetStatement:
        """Parse LET variable = expression."""
        start_token = self.expect(TokenType.LET)

        # Parse LHS as a primary expression but only accept Variable or FieldAccess
        lhs = self.parse_primary_expression()
        # Expect assignment after LHS
        self.expect(TokenType.ASSIGN)
        expr = self.parse_expression()

        # Validate LHS is a Variable or FieldAccess
        from src.parser.ast_nodes import Variable, FieldAccess, ArrayAccess, SubstringAccess
        if not isinstance(lhs, (Variable, FieldAccess, ArrayAccess, SubstringAccess)):
            raise self.error("Invalid left-hand side for assignment")

        return LetStatement(
            variable=lhs,
            expression=expr,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_display_statement(self) -> DisplayStatement:
        """Parse DISPLAY expr1, expr2, etc."""
        start_token = self.expect(TokenType.DISPLAY)
        expressions: List[Expression] = []

        expressions.append(self.parse_expression())
        while self.match(TokenType.COMMA):
            self.advance()
            expressions.append(self.parse_expression())

        # Optional formatted-mode: DISPLAY ... AT row,col
        row = None
        col = None
        if self.match(TokenType.AT):
            self.advance()
            # allow numeric literals or expressions for row/col
            row = self.parse_expression()
            self.expect(TokenType.COMMA)
            col = self.parse_expression()

        return DisplayStatement(
            expressions=expressions,
            row=row,
            col=col,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_prompt_statement(self) -> 'PromptStatement':
        """Parse PROMPT expr FOR var or PROMPT expr FOR CHAR var"""
        start_token = self.expect(TokenType.PROMPT)
        prompts: List[Expression] = []
        variables: List[Expression] = []

        # Parse one or more prompt expressions separated by commas until FOR
        prompts.append(self.parse_expression())
        while self.match(TokenType.COMMA):
            self.advance()
            prompts.append(self.parse_expression())

        # Expect FOR keyword
        self.expect(TokenType.TO) if False else None
        # The grammar uses 'FOR' keyword; if lexer uses TO for 'FOR', adapt accordingly
        # Prefer TokenType.FOR
        self.expect(TokenType.FOR)

        # Variables: possibly prefixed by CHAR keyword
        if self.match(TokenType.CHAR_KW):
            self.advance()
            var_tok = self.expect(TokenType.IDENTIFIER)
            variables.append(Variable(name=var_tok.value, line=var_tok.line, column=var_tok.column))
        else:
            # allow one or more identifiers separated by commas
            var_tok = self.expect(TokenType.IDENTIFIER)
            variables.append(Variable(name=var_tok.value, line=var_tok.line, column=var_tok.column))
            while self.match(TokenType.COMMA):
                self.advance()
                var_tok = self.expect(TokenType.IDENTIFIER)
                variables.append(Variable(name=var_tok.value, line=var_tok.line, column=var_tok.column))

        from src.parser.ast_nodes import PromptStatement
        return PromptStatement(prompts=prompts, variables=variables, line=start_token.line, column=start_token.column)

    def parse_if_statement(self) -> IfStatement:
        """Parse IF condition THEN ... [ELSE ...] END IF."""
        start_token = self.expect(TokenType.IF)
        condition = self.parse_expression()
        self.expect(TokenType.THEN)

        # Parse THEN body
        then_body: List[Statement] = []
        while not self.match(TokenType.ELSE, TokenType.END, TokenType.EOF):
            then_body.append(self.parse_statement())

        # Parse optional ELSE body
        else_body: Optional[List[Statement]] = None
        if self.match(TokenType.ELSE):
            self.advance()
            else_body = []
            while not self.match(TokenType.END, TokenType.EOF):
                else_body.append(self.parse_statement())

        self.expect(TokenType.END)
        self.expect(TokenType.IF)

        return IfStatement(
            condition=condition,
            then_body=then_body,
            else_body=else_body,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_while_statement(self) -> WhileStatement:
        """Parse WHILE condition ... END WHILE."""
        start_token = self.expect(TokenType.WHILE)
        condition = self.parse_expression()

        body: List[Statement] = []
        while not self.match(TokenType.END, TokenType.EOF):
            body.append(self.parse_statement())

        self.expect(TokenType.END)
        self.expect(TokenType.WHILE)

        return WhileStatement(
            condition=condition,
            body=body,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_for_statement(self) -> ForStatement:
        """Parse FOR variable = start TO end ... END FOR."""
        start_token = self.expect(TokenType.FOR)
        var_token = self.expect(TokenType.IDENTIFIER)
        self.expect(TokenType.ASSIGN)
        start_expr = self.parse_expression()
        self.expect(TokenType.TO)
        end_expr = self.parse_expression()

        body: List[Statement] = []
        while not self.match(TokenType.END, TokenType.EOF):
            body.append(self.parse_statement())

        self.expect(TokenType.END)
        self.expect(TokenType.FOR)

        return ForStatement(
            variable=var_token.value,
            start=start_expr,
            end=end_expr,
            body=body,
            line=start_token.line,
            column=start_token.column,
        )

    def parse_return_statement(self) -> ReturnStatement:
        """Parse RETURN [expression]."""
        start_token = self.expect(TokenType.RETURN)

        # Check if there's an expression to return
        expr = None
        if not self.match(TokenType.NEWLINE, TokenType.EOF):
            expr = self.parse_expression()

        return ReturnStatement(
            expression=expr, line=start_token.line, column=start_token.column
        )

    def parse_call_statement(self) -> CallStatement:
        """Parse CALL function_name(args)."""
        start_token = self.expect(TokenType.CALL)
        func_token = self.expect(TokenType.IDENTIFIER)

        arguments: List[Expression] = []
        if self.match(TokenType.LPAREN):
            self.advance()
            if not self.match(TokenType.RPAREN):
                arguments.append(self.parse_expression())
                while self.match(TokenType.COMMA):
                    self.advance()
                    arguments.append(self.parse_expression())
            self.expect(TokenType.RPAREN)

        return CallStatement(
            function=func_token.value,
            arguments=arguments,
            line=start_token.line,
            column=start_token.column,
        )

    # ========== Expression Parsing (with precedence) ==========

    def parse_expression(self) -> Expression:
        """Parse an expression (entry point)."""
        return self.parse_or_expression()

    def parse_or_expression(self) -> Expression:
        """Parse OR expressions (lowest precedence)."""
        left = self.parse_and_expression()

        while self.match(TokenType.OR):
            op_token = self.current_token
            self.advance()
            right = self.parse_and_expression()
            left = BinaryOp(
                left=left,
                operator="OR",
                right=right,
                line=op_token.line,
                column=op_token.column,
            )

        return left

    def parse_and_expression(self) -> Expression:
        """Parse AND expressions."""
        left = self.parse_comparison_expression()

        while self.match(TokenType.AND):
            op_token = self.current_token
            self.advance()
            right = self.parse_comparison_expression()
            left = BinaryOp(
                left=left,
                operator="AND",
                right=right,
                line=op_token.line,
                column=op_token.column,
            )

        return left

    def parse_comparison_expression(self) -> Expression:
        """Parse comparison expressions (==, <>, <, >, <=, >=)."""
        left = self.parse_additive_expression()

        if self.match(
            TokenType.EQ,
            TokenType.NE,
            TokenType.LT,
            TokenType.GT,
            TokenType.LE,
            TokenType.GE,
        ):
            op_token = self.current_token
            op_map = {
                TokenType.EQ: "==",
                TokenType.NE: "<>",
                TokenType.LT: "<",
                TokenType.GT: ">",
                TokenType.LE: "<=",
                TokenType.GE: ">=",
            }
            self.advance()
            right = self.parse_additive_expression()
            return BinaryOp(
                left=left,
                operator=op_map[op_token.type],
                right=right,
                line=op_token.line,
                column=op_token.column,
            )

        return left

    def parse_additive_expression(self) -> Expression:
        """Parse addition and subtraction."""
        left = self.parse_multiplicative_expression()

        while self.match(TokenType.PLUS, TokenType.MINUS):
            op_token = self.current_token
            op = "+" if op_token.type == TokenType.PLUS else "-"
            self.advance()
            right = self.parse_multiplicative_expression()
            left = BinaryOp(
                left=left,
                operator=op,
                right=right,
                line=op_token.line,
                column=op_token.column,
            )

        return left

    def parse_multiplicative_expression(self) -> Expression:
        """Parse multiplication and division."""
        left = self.parse_unary_expression()

        while self.match(TokenType.MULTIPLY, TokenType.DIVIDE):
            op_token = self.current_token
            op = "*" if op_token.type == TokenType.MULTIPLY else "/"
            self.advance()
            right = self.parse_unary_expression()
            left = BinaryOp(
                left=left,
                operator=op,
                right=right,
                line=op_token.line,
                column=op_token.column,
            )

        return left

    def parse_unary_expression(self) -> Expression:
        """Parse unary expressions (NOT, -, +)."""
        if self.match(TokenType.NOT, TokenType.MINUS, TokenType.PLUS):
            op_token = self.current_token
            op_map = {
                TokenType.NOT: "NOT",
                TokenType.MINUS: "-",
                TokenType.PLUS: "+",
            }
            self.advance()
            operand = self.parse_unary_expression()
            return UnaryOp(
                operator=op_map[op_token.type],
                operand=operand,
                line=op_token.line,
                column=op_token.column,
            )

        return self.parse_primary_expression()

    def parse_primary_expression(self) -> Expression:
        """Parse primary expressions.

        Handles literals, variables, function calls, and parentheses.
        """
        # Integer literal
        if self.match(TokenType.INTEGER):
            token = self.current_token
            self.advance()
            return Literal(
                value=token.value,
                type_name="INTEGER",
                line=token.line,
                column=token.column,
            )

        # Float literal
        if self.match(TokenType.FLOAT):
            token = self.current_token
            self.advance()
            return Literal(
                value=token.value,
                type_name="FLOAT",
                line=token.line,
                column=token.column,
            )

        # String literal
        if self.match(TokenType.STRING):
            token = self.current_token
            self.advance()
            return Literal(
                value=token.value,
                type_name="STRING",
                line=token.line,
                column=token.column,
            )

        # Variable or function call
        if self.match(TokenType.IDENTIFIER):
            token = self.current_token
            self.advance()

            # Function call
            if self.match(TokenType.LPAREN):
                self.advance()
                arguments: List[Expression] = []
                if not self.match(TokenType.RPAREN):
                    arguments.append(self.parse_expression())
                    while self.match(TokenType.COMMA):
                        self.advance()
                        arguments.append(self.parse_expression())
                self.expect(TokenType.RPAREN)

                return FunctionCall(
                    name=token.value,
                    arguments=arguments,
                    line=token.line,
                    column=token.column,
                )

            # Variable (possibly followed by dotted field accesses and/or array indexing)
            expr: Expression = Variable(name=token.value, line=token.line, column=token.column)

            # Handle suffixes: field access (.) or array index ([index]) repeatedly
            from src.parser.ast_nodes import FieldAccess, ArrayAccess
            while True:
                if self.match(TokenType.DOT):
                    self.advance()
                    field_tok = self.expect(TokenType.IDENTIFIER)
                    expr = FieldAccess(base=expr, field=field_tok.value, line=field_tok.line, column=field_tok.column)
                    continue
                if self.match(TokenType.LBRACKET):
                    self.advance()
                    # Support substring syntax: [start, end]
                    first_idx = self.parse_expression()
                    if self.match(TokenType.COMMA):
                        # substring
                        self.advance()
                        second_idx = self.parse_expression()
                        self.expect(TokenType.RBRACKET)
                        from src.parser.ast_nodes import SubstringAccess

                        expr = SubstringAccess(base=expr, start=first_idx, end=second_idx, line=token.line, column=token.column)
                    else:
                        self.expect(TokenType.RBRACKET)
                        expr = ArrayAccess(base=expr, index=first_idx, line=token.line, column=token.column)
                    continue
                break
            # Postfix CLIPPED operator: `expr CLIPPED`
            if self.match(TokenType.CLIPPED):
                self.advance()
                from src.parser.ast_nodes import UnaryOp
                expr = UnaryOp(operator='CLIPPED', operand=expr, line=self.current_token.line, column=self.current_token.column)

            return expr

        # Parenthesized expression
        if self.match(TokenType.LPAREN):
            self.advance()
            expr = self.parse_expression()
            self.expect(TokenType.RPAREN)
            return expr

        raise self.error(
            ("Unexpected token in expression: " f"{self.current_token.type.name}")
        )
