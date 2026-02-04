import os
import sys
import re
import pytest

# Ensure project root is on sys.path so `src` is importable when running pytest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.main import Compiler


def test_type_first_and_name_first_params_ast():
    src = '''FUNCTION f(INTEGER a, CHAR(3) b, FLOAT c, DATE d, SMALLINT s)
RETURN c
END FUNCTION
'''
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is True
    program = res['ast']
    funcs = [d for d in program.definitions if getattr(d, 'name', '') == 'f']
    assert len(funcs) == 1
    f = funcs[0]

    # map names to decls
    by_name = {p.name: p for p in f.params}
    assert by_name['a'].type_name == 'INTEGER'
    assert by_name['b'].type_name == 'CHAR' and int(by_name['b'].size) == 3
    assert by_name['c'].type_name == 'FLOAT'
    assert by_name['d'].type_name == 'DATE'
    assert by_name['s'].type_name == 'SMALLINT'


def test_name_first_with_inline_type_and_ir():
    src = '''FUNCTION k(a INTEGER, b CHAR(2))
RETURN b
END FUNCTION
'''
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is True
    program = res['ast']
    funcs = [d for d in program.definitions if getattr(d, 'name', '') == 'k']
    assert len(funcs) == 1
    f = funcs[0]
    by_name = {p.name: p for p in f.params}
    assert by_name['a'].type_name == 'INTEGER'
    assert by_name['b'].type_name == 'CHAR' and int(by_name['b'].size) == 2


def test_float_and_smallint_in_ir():
    src = '''FUNCTION h(a FLOAT, b SMALLINT)
RETURN a
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)

    # Check function signature contains double for FLOAT and i16 for SMALLINT
    m = re.search(r'define\s+([^\n]+)@"h"\(([^)]*)\)', ir)
    assert m, "function signature not found"
    header = m.group(2)
    assert 'double' in header, f"FLOAT expected as double in header: {header}"
    assert 'i16' in header, f"SMALLINT expected as i16 in header: {header}"
