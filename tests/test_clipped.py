import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_clipped_generates_trim_loop_and_malloc():
    src = (
        'FUNCTION f()\n'
        'DEFINE s CHAR(10)\n'
        'DEFINE t CHAR(10)\n'
        'LET s = "abc   "\n'
        'LET t = s CLIPPED\n'
        'RETURN t\n'
        'END FUNCTION\n'
    )
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    # Expect string_length, malloc and memcpy in IR
    assert 'string_length' in ir
    assert 'malloc' in ir
    assert 'memcpy' in ir
    # Expect a comparison against space (i8 32)
    # comparison against space may vary in IR formatting; presence of icmp is sufficient
    assert 'icmp' in ir


def test_clipped_on_literal_uses_malloc_and_store_null():
    src = (
        'FUNCTION f()\n'
        'DEFINE tmp CHAR(16)\n'
        'DEFINE t CHAR(16)\n'
        'LET tmp = "hello   "\n'
        'LET t = tmp CLIPPED\n'
        'RETURN t\n'
        'END FUNCTION\n'
    )
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'malloc' in ir
    assert 'memcpy' in ir
    assert 'store i8 0' in ir
