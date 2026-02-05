import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.types.primitives import CharType, VarCharType


def parse_and_analyze(src_code: str):
    lexer = Lexer(src_code)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    prog = parser.parse()
    analyzer = SemanticAnalyzer()
    res = analyzer.analyze(prog)
    return analyzer, prog, res


def test_clipped_and_length_and_ascii():
    src = '''
    DEFINE s CHAR(10)
    MAIN
    LET s = "hello"\n
    LET x = LENGTH(s CLIPPED)
    LET c = ASCII(65)
    END MAIN
    '''
    analyzer, prog, res = parse_and_analyze(src)
    # LENGTH(s CLIPPED) should infer integer
    main = prog.main
    assert main is not None
    stmt = main.body[1]
    expr = stmt.expression
    inferred = analyzer._infer_type(expr)
    assert inferred is not None
    assert inferred.kind.name == 'INTEGER'

    # ASCII(65)
    stmt2 = main.body[2]
    expr2 = stmt2.expression
    inferred2 = analyzer._infer_type(expr2)
    assert isinstance(inferred2, CharType) or inferred2.kind.name == 'CHAR'


def test_substring_type():
    src = '''
    DEFINE s CHAR(20)
    DEFINE v VARCHAR(30)
    MAIN
    LET a = s[2,5]
    LET b = v[1,3]
    END MAIN
    '''
    analyzer, prog, res = parse_and_analyze(src)
    # a should be CHAR(4)
    main = prog.main
    a_stmt = main.body[0]
    a_expr = a_stmt.expression
    inferred_a = analyzer._infer_type(a_expr)
    assert inferred_a is not None
    assert isinstance(inferred_a, CharType)
    # b should be VARCHAR(3)
    b_stmt = main.body[1]
    b_expr = b_stmt.expression
    inferred_b = analyzer._infer_type(b_expr)
    assert inferred_b is not None
    assert isinstance(inferred_b, VarCharType)


def test_substring_lhs_assignment_and_range_check():
    # valid assignment to substring
    src_valid = '''
    DEFINE s CHAR(10)
    MAIN
    LET s[2,4] = "abc"
    END MAIN
    '''
    analyzer, prog, res = parse_and_analyze(src_valid)
    # should have no errors
    assert len(res.errors) == 0

    # out-of-range assignment should produce semantic error
    src_bad = '''
    DEFINE s CHAR(5)
    MAIN
    LET s[3,7] = "x"
    END MAIN
    '''
    analyzer2, prog2, res2 = parse_and_analyze(src_bad)
    assert len(res2.errors) > 0
