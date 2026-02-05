import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.types.primitives import DecimalType, MoneyType


def parse_and_analyze(src_code: str) -> tuple:
    lexer = Lexer(src_code)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    prog = parser.parse()
    analyzer = SemanticAnalyzer()
    result = analyzer.analyze(prog)
    return analyzer, prog, result


def test_decimal_and_money_parsing():
    src = """
    DEFINE d DECIMAL(10,2)
    DEFINE m MONEY
    """
    analyzer, prog, res = parse_and_analyze(src)
    # lookup globals
    d_sym = analyzer._symbols.lookup('d')
    m_sym = analyzer._symbols.lookup('m')
    assert d_sym is not None
    assert m_sym is not None
    assert isinstance(d_sym.declared_type, DecimalType)
    assert d_sym.declared_type.precision == 10
    assert d_sym.declared_type.scale == 2
    assert isinstance(m_sym.declared_type, MoneyType)
    # MONEY default precision/scale
    assert m_sym.declared_type.precision == 16
    assert m_sym.declared_type.scale == 2


def test_coercion_decimal_and_integer():
    src = """
    DEFINE a DECIMAL(12,3)
    MAIN
    LET a = 5 + 2
    END MAIN
    """
    analyzer, prog, res = parse_and_analyze(src)
    # Find the LET expression
    main = prog.main
    assert main is not None
    stmt = main.body[0]
    expr = stmt.expression
    inferred = analyzer._infer_type(expr)
    # arithmetic of ints should be compatible with decimal assigned
    a_sym = analyzer._symbols.lookup('a')
    assert a_sym is not None
    assert analyzer._types_compatible(inferred, a_sym.declared_type)


def test_coercion_decimal_with_float_literal():
    src = """
    DEFINE a DECIMAL(8,2)
    MAIN
    LET a = 1.5 + 2
    END MAIN
    """
    analyzer, prog, res = parse_and_analyze(src)
    main = prog.main
    stmt = main.body[0]
    expr = stmt.expression
    inferred = analyzer._infer_type(expr)
    # decimal plus float-literal should prefer decimal (or at least be numeric)
    assert inferred is not None
    assert inferred.is_numeric()
