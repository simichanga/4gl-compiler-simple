import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_top_level_define_and_multiple_define_lines():
    src = '''
DEFINE g1 INTEGER, g2 CHAR(4)
FUNCTION f(x, y)
DEFINE x INTEGER
DEFINE y CHAR(4)
RETURN y
END FUNCTION
'''
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is True
    program = res['ast']

    # Top-level DEFINEs should appear in program.definitions
    tops = [d for d in program.definitions if getattr(d, 'name', '') == '']
    # There should be at least two VariableDecl present from top-level DEFINE
    decls = [d for d in program.definitions if d.__class__.__name__ == 'VariableDecl']
    assert any(d.name == 'g1' and d.type_name == 'INTEGER' for d in decls)
    assert any(d.name == 'g2' and d.type_name == 'CHAR' for d in decls)

    # Function parameter types should be updated by local DEFINEs
    funcs = [d for d in program.definitions if getattr(d, 'name', '') == 'f']
    assert len(funcs) == 1
    f = funcs[0]
    by_name = {p.name: p for p in f.params}
    assert by_name['x'].type_name == 'INTEGER'
    assert by_name['y'].type_name == 'CHAR'
    assert int(by_name['y'].size) == 4


def test_define_comma_separated_multiple_vars():
    src = '''FUNCTION g(a)
DEFINE b INTEGER, c FLOAT, d CHAR(2)
RETURN d
END FUNCTION
'''
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is True
    program = res['ast']
    funcs = [d for d in program.definitions if getattr(d, 'name', '') == 'g']
    assert len(funcs) == 1
    f = funcs[0]
    locals_names = [l.name for l in f.locals]
    assert set(['b','c','d']).issubset(set(locals_names))
