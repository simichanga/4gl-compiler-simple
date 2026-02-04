import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_syntax_error_in_param_list():
    src = 'FUNCTION f(,)\nEND FUNCTION\n'
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is False
    assert res['errors'], 'Expected parser errors for malformed parameter list'


def test_unknown_type_in_define():
    src = 'DEFINE x WEIRD\n'
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is False
    assert any('Expected type' in e or 'Compilation error' in e for e in res['errors'])


def test_return_outside_function():
    src = 'RETURN 1\n'
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is False
    assert res['errors']


def test_invalid_let_target():
    src = 'FUNCTION f()\nLET 5 = x\nEND FUNCTION\n'
    compiler = Compiler()
    res = compiler.compile(src)
    assert res['success'] is False
    assert res['errors']


def test_compile_to_ir_raises_on_invalid_code():
    src = 'FUNCTION bad()\nLET = 1\nEND FUNCTION\n'
    compiler = Compiler()
    with pytest.raises(Exception):
        compiler.compile_to_ir(src, standalone=True)
