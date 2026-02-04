import os
import sys
import re
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.main import Compiler


def _ir_for(src: str):
    compiler = Compiler()
    return compiler.compile_to_ir(src, standalone=True)


def test_local_variable_types_and_initialization():
    src = '''FUNCTION vtest()
DEFINE xi INTEGER, xs SMALLINT, xf FLOAT, c CHAR(4)
RETURN xi
END FUNCTION
'''
    ir = _ir_for(src)

    # Check allocas for locals: xi -> i32, xs -> i16, xf -> double, c -> [4 x i8]
    assert re.search(r'%"xi" = alloca i32', ir)
    assert re.search(r'%"xs" = alloca i16', ir)
    assert re.search(r'%"xf" = alloca double', ir)
    assert re.search(r'%"c" = alloca \[4 x i8\]', ir)

    # Check initialization stores: xi initialized to 0, c initialized with null bytes
    assert re.search(r'store i32 0, i32\* %"xi"', ir)
    assert re.search(r'store \[4 x i8\] c"\\00\\00\\00\\00", \[4 x i8\]\* %"c"', ir)


def test_parameter_allocation_and_char_return_heap_copy():
    src = '''FUNCTION paramtest(p CHAR(3), n INTEGER)
RETURN p
END FUNCTION
'''
    ir = _ir_for(src)

    # Function signature should include i8* for CHAR parameter
    m = re.search(r'define\s+([^\n]+)@"paramtest"\(([^)]*)\)', ir)
    assert m, 'function signature not found'
    header = m.group(2)
    assert 'i8*' in header and 'i32' in header

    # Entry should allocate a local i8* for the parameter and store the incoming pointer
    assert re.search(r'%"p" = alloca i8\*', ir)
    assert re.search(r'store i8\* %"?\.', ir) or re.search(r'store i8\* %"\..+", i8\*\* %"p"', ir)

    # Returning p should either trigger a heap copy (malloc+strcpy) and ret i8*,
    # or return an aggregate array value directly (ret [N x i8]). Accept either.
    # accept optional quoting of runtime names (e.g. @"malloc")
    has_malloc = re.search(r'call i8\* @"?malloc"?', ir) is not None
    has_strcpy = re.search(r'call i8\* @"?strcpy"?', ir) is not None
    assert (has_malloc and has_strcpy and re.search(r'ret i8\*', ir)) or re.search(r'ret \[3 x i8\]', ir)


def test_global_variable_is_emitted_and_initialized():
    src = '''DEFINE g1 INTEGER
FUNCTION useg()
LET g1 = 7
RETURN g1
END FUNCTION
'''
    ir = _ir_for(src)

    # Global named g1 should be present and initialized to 0 (module level)
    # allow optional quoting
    assert re.search(r'@"?g1"?\s*=\s*.*global\s+i32\s+0', ir)

    # Assignment to global should produce a store to @g1 or to a load/store sequence
    assert re.search(r'store i32 \d+, i32\* %"g1"|store i32 \d+, i32\* @"?g1"?', ir)


def test_heap_heap_lifetime_for_returned_local_char():
    src = '''FUNCTION retlocal()
DEFINE s CHAR(2)
LET s = 65
RETURN s
END FUNCTION
'''
    ir = _ir_for(src)

    # Returning a local CHAR array should either heap-copy and return i8* or return an aggregate
    has_malloc = re.search(r'call i8\* @"?malloc"?', ir) is not None
    has_strcpy = re.search(r'call i8\* @"?strcpy"?', ir) is not None
    assert (has_malloc and has_strcpy and re.search(r'ret i8\*', ir)) or re.search(r'ret \[2 x i8\]', ir)


def test_param_and_local_lifespans_distinct():
    src = '''FUNCTION life(p CHAR(2))
DEFINE l CHAR(2)
LET l = 66
LET p = l
RETURN p
END FUNCTION
'''
    ir = _ir_for(src)

    # There should be distinct allocas for p and l
    assert re.search(r'%"p" = alloca i8\*', ir)
    assert re.search(r'%"l" = alloca \[2 x i8\]', ir)

    # Copying l into p should use strcpy or appropriate stores
    assert 'strcpy' in ir or re.search(r'store i8', ir)

    # Return may either heap-copy+strcpy and return i8*, or return an aggregate
    has_malloc = re.search(r'call i8\* @"?malloc"?', ir) is not None
    has_strcpy = re.search(r'call i8\* @"?strcpy"?', ir) is not None
    assert (has_malloc and has_strcpy) or re.search(r'ret \[2 x i8\]', ir)

