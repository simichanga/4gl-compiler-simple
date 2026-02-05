import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.pipeline import compile_source


def test_dynamic_global_malloc_and_store():
    src = '''
    DEFINE DYNAMIC buf CHAR(16)

    MAIN
        LET buf = "hello"
    END MAIN
    '''
    res = compile_source(src)
    assert res.success
    ir = res.ir_text

    # Dynamic global should be declared (pointer global). Accept quoted or unquoted forms
    assert ('@buf' in ir) or ('@"buf"' in ir) or ('@\"buf\"' in ir)
    # Global should be a pointer type (accept quoted/unquoted forms)
    assert '[16 x i8]* @buf' in ir or '[16 x i8]* @"buf"' in ir or '[16 x i8]** @"buf"' in ir

    # main should call malloc and store into @buf (accept quoted/unquoted forms)
    assert 'malloc' in ir
    assert 'store' in ir and (('@buf' in ir) or ('@"buf"' in ir) or ('@"buf"' in ir) or ('@"buf"' in ir))
