import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler
import llvmlite.binding as llvm


def _verify_ir(ir: str):
    m = llvm.parse_assembly(ir)
    m.verify()


def test_if_else_returns_do_not_create_duplicate_terminators():
    src = '''FUNCTION test1(a)
IF a > 0 THEN
  RETURN 1
ELSE
  RETURN 0
END IF
END FUNCTION
'''
    ir = Compiler().compile_to_ir(src, standalone=True)
    _verify_ir(ir)


def test_if_then_return_and_fallthrough_default_return():
    src = '''FUNCTION test2(a)
IF a > 0 THEN
  RETURN 1
END IF
END FUNCTION
'''
    ir = Compiler().compile_to_ir(src, standalone=True)
    _verify_ir(ir)


def test_nested_returns_in_blocks():
    src = '''FUNCTION test3(a)
IF a > 0 THEN
  IF a > 10 THEN
    RETURN 2
  END IF
  RETURN 1
ELSE
  RETURN 0
END IF
END FUNCTION
'''
    ir = Compiler().compile_to_ir(src, standalone=True)
    _verify_ir(ir)
