import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler
import llvmlite.binding as llvm


def parse_and_verify(ir_str: str):
    # Parse and verify with llvmlite.binding
    mod = llvm.parse_assembly(ir_str)
    mod.verify()
    return mod


def test_ir_parses_and_verifies_for_various_programs():
    samples = [
        # simple integers
        'FUNCTION a()\nDEFINE x INTEGER\nLET x = 1\nRETURN x\nEND FUNCTION\n',
        # CHAR param/local, size edgecases
        'FUNCTION b(p CHAR(1))\nDEFINE s CHAR(1)\nLET s = p\nRETURN s\nEND FUNCTION\n',
        'FUNCTION c()\nDEFINE s CHAR(16)\nLET s = 42\nRETURN s\nEND FUNCTION\n',
        # float and smallint
        'FUNCTION d(f FLOAT, s SMALLINT)\nRETURN f\nEND FUNCTION\n',
        # multiple functions and top-level DEFINE
        'DEFINE GLOB INTEGER\nFUNCTION e()\nRETURN GLOB\nEND FUNCTION\nFUNCTION f()\nDEFINE L CHAR(2)\nRETURN L\nEND FUNCTION\n'
    ]

    compiler = Compiler()
    for src in samples:
        ir = compiler.compile_to_ir(src, standalone=True)
        # Ensure IR parses and verifies
        parse_and_verify(ir)


def _extract_function_return_type(ir: str, name: str) -> str:
    m = re.search(r'define\s+([^\s]+)@"?' + re.escape(name) + r'"?\(', ir)
    assert m, f"function {name} not found in IR"
    return m.group(1)


def _extract_first_ret_type(ir: str, name: str) -> str:
    # Locate function body and find first ret in that function
    func_re = re.compile(r'(define\s+[^\n]+@"?' + re.escape(name) + r'"?\([^\)]*\)\n\{[\s\S]*?\n\})', re.M)
    m = func_re.search(ir)
    assert m, f"function {name} block not found"
    body = m.group(1)
    r = re.search(r'ret\s+([^\n]+)', body)
    assert r, f"no ret in function {name}"
    return r.group(1).strip()


def test_return_type_matches_ret_instruction():
    src = 'FUNCTION g(p CHAR(3), n INTEGER)\nDEFINE s CHAR(3)\nRETURN s\nEND FUNCTION\n'
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)

    # The IR should contain either a pointer return for CHAR or an aggregate
    assert 'ret i8*' in ir or re.search(r'ret \[3 x i8\]', ir)


def test_large_char_array_and_zero_initialization():
    # Test large array sizes and that initializer bytes are present for arrays
    src = 'FUNCTION large()\nDEFINE big CHAR(64)\nRETURN big\nEND FUNCTION\n'
    compiler = Compiler()
    ir = compiler.compile_to_ir(src, standalone=True)
    # Look for alloca [64 x i8]
    assert re.search(r'%"big" = alloca \[64 x i8\]', ir)
    # Check zero-initializer present in store
    assert re.search(r'store \[64 x i8\] c"(?:\\00){64}", \[64 x i8\]\* %"big"', ir)


def test_shadowing_and_define_merging_behavior():
    src = 'FUNCTION sh(a, b)\nDEFINE a INTEGER, b CHAR(2), a SMALLINT\nRETURN a\nEND FUNCTION\n'
    compiler = Compiler()
    res = compiler.compile(src)
    # Parser should have merged DEFINE into params; ensure param 'a' type updated to SMALLINT
    funcs = [d for d in res['ast'].definitions if getattr(d, 'name', '') == 'sh']
    assert funcs and len(funcs)==1
    f = funcs[0]
    a = next(p for p in f.params if p.name=='a')
    assert a.type_name == 'SMALLINT'


def test_ir_verification_failure_for_invalid_generated_ir():
    # Sanity negative test: craft invalid IR and ensure verify raises
    bad_ir = 'this is not valid ir\n'
    with pytest.raises(Exception):
        llvm.parse_assembly(bad_ir).verify()
