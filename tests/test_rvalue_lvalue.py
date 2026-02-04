import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def test_integer_assignment_and_return_ir():
    src = '''FUNCTION t()
DEFINE x INTEGER
LET x = 5
RETURN x
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    # Expect function signature for t to contain i32 (INTEGER)
    assert '"t"' in ir
    assert 'i32' in ir
    # Expect a store of an integer constant somewhere
    assert re.search(r'store\s+i32\s+\d+', ir)


def test_char_assignment_and_copy_ir():
    src = '''FUNCTION u()
DEFINE c CHAR(3), s CHAR(3)
LET c = 65
LET s = c
RETURN s
END FUNCTION
'''
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    # Expect a strcpy call for copying CHAR arrays or stores into array
    assert 'strcpy' in ir or 'store i8' in ir
