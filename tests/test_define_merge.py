import os
import sys
import re
import pytest

# Ensure project root is on sys.path so `src` is importable when running pytest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.main import Compiler


def test_define_merging_param_types():
    src = '''FUNCTION maxi(a,b)
DEFINE a SMALLINT, b CHAR(2), m CHAR(2)
RETURN m
END FUNCTION
'''
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is True
    program = res['ast']
    funcs = [d for d in program.definitions if getattr(d, 'name', '') == 'maxi']
    assert len(funcs) == 1
    f = funcs[0]

    names = [p.name for p in f.params]
    assert 'a' in names and 'b' in names
    a = next(p for p in f.params if p.name == 'a')
    b = next(p for p in f.params if p.name == 'b')
    assert a.type_name == 'SMALLINT'
    assert b.type_name == 'CHAR'
    assert int(b.size) == 2

    ms = [l for l in f.locals if l.name == 'm']
    assert len(ms) == 1
    assert ms[0].type_name == 'CHAR'
    assert int(ms[0].size) == 2


def test_codegen_ir_signature_and_char_array():
    src = '''FUNCTION maxi(a,b)
DEFINE a SMALLINT, b CHAR(2), m CHAR(2)
IF a > b THEN
  LET m = a
ELSE
  LET m = b
END IF
RETURN m
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)

    m = re.search(r'define\s+([^\n]+)@"maxi"\(([^)]*)\)', ir)
    assert m, "function signature not found"
    header = m.group(2)
    assert 'i16' in header, f"SMALLINT expected in header: {header}"
    assert 'i8*' in header, f"CHAR param expected as i8* in header: {header}"

    assert '[2 x i8]' in ir
