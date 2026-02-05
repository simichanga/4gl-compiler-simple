import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_substring_assign_char_generates_memcpy_and_memset():
    src = (
        'FUNCTION f()\n'
        'DEFINE s CHAR(10)\n'
        'LET s[2,4] = "ab"\n'
        'RETURN s\n'
        'END FUNCTION\n'
    )
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'memcpy' in ir
    assert 'memset' in ir


def test_substring_assign_varchar_terminator_store():
    src = (
        'FUNCTION f()\n'
        'DEFINE s VARCHAR(10)\n'
        'LET s[1,3] = "xy"\n'
        'RETURN s\n'
        'END FUNCTION\n'
    )
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'memcpy' in ir
    # Ensure terminator store for VARCHAR was emitted
    assert 'store i8 0' in ir


def test_substring_out_of_bounds_message_present():
    src = (
        'FUNCTION f()\n'
        'DEFINE s CHAR(3)\n'
        'LET s[0,2] = "a"\n'
        'END FUNCTION\n'
    )
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'Substring index out of bounds' in ir
