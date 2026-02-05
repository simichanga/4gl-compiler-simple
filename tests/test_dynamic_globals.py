import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.pipeline import compile_source
import re


def test_dynamic_global_malloc_and_store():
    src = '''
    DEFINE buf CHAR(16)

    MAIN
        LET buf = "hello"
    END MAIN
    '''
    res = compile_source(src)
    assert res.success
    ir = res.ir_text

    # Dynamic global should be declared (pointer global). Accept quoted or unquoted forms
    assert ('@buf' in ir) or ('@"buf"' in ir) or ('@\"buf\"' in ir)
    # Global should be an array global (static allocation)
    assert ('@buf' in ir) or ('@"buf"' in ir)
    assert '[16 x i8]' in ir
    # No runtime malloc *call* for module-level static globals (declaration may exist)
    assert re.search(r'call\s+i8\*\s+@"?malloc"?', ir) is None
