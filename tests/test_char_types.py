import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.types.primitives import CharType, VarCharType, TextType


def parse_and_get_symbol(src_code: str, name: str):
    lexer = Lexer(src_code)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    prog = parser.parse()
    analyzer = SemanticAnalyzer()
    res = analyzer.analyze(prog)
    sym = analyzer._symbols.lookup(name)
    return sym, analyzer, res


def test_char_and_varchar_and_text_parsing():
    src = """
    DEFINE a CHAR(10)
    DEFINE b VARCHAR(25)
    DEFINE c TEXT
    DEFINE d NCHAR(5)
    DEFINE e NVARCHAR(20)
    """
    a_sym, analyzer, res = parse_and_get_symbol(src, 'a')
    b_sym, _, _ = parse_and_get_symbol(src, 'b')
    c_sym, _, _ = parse_and_get_symbol(src, 'c')
    d_sym, _, _ = parse_and_get_symbol(src, 'd')
    e_sym, _, _ = parse_and_get_symbol(src, 'e')

    assert a_sym is not None
    assert b_sym is not None
    assert c_sym is not None
    assert d_sym is not None
    assert e_sym is not None

    assert isinstance(a_sym.declared_type, CharType)
    assert a_sym.declared_type.char_length == 10

    assert isinstance(b_sym.declared_type, VarCharType)
    assert b_sym.declared_type.max_length == 25

    assert isinstance(c_sym.declared_type, TextType)

    assert isinstance(d_sym.declared_type, CharType)
    assert d_sym.declared_type.char_length == 5

    assert isinstance(e_sym.declared_type, VarCharType)
    assert e_sym.declared_type.max_length == 20
