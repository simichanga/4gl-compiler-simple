import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_if_else_and_return():
    src = '''FUNCTION sel(a, b)
DEFINE a INTEGER, b INTEGER, r INTEGER
IF a > b THEN
  LET r = a
ELSE
  LET r = b
END IF
RETURN r
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    # Expect conditional branch labels and icmp in IR
    assert 'icmp' in ir
    assert 'br i1' in ir


def test_for_loop_compile():
    src = '''FUNCTION looptest()
DEFINE i INTEGER
FOR i = 1 TO 3
  LET i = i
END FOR
RETURN i
END FUNCTION
'''
    compiler = Compiler()
    # Ensure compilation to IR succeeds (presence of br labels expected)
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'br label' in ir


def test_while_loop_compile():
    src = '''FUNCTION whiletest()
DEFINE x INTEGER
LET x = 0
WHILE x < 2
  LET x = x + 1
END WHILE
RETURN x
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    assert 'icmp' in ir
    assert 'br i1' in ir
